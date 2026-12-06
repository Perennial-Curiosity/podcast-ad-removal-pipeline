"""Learned edge picker (PAD_EDGE_RANKER, OFF by default).

For every final block edge, gather candidate edge times within
WINDOW_S seconds (the current edge itself = "keep", sentence breaks,
inter-word pauses, energy silences, Silero VAD speech on/offsets, log-mel
change points, MP3 encoder-restart frames, and dynamic-slot edges when a
second download was diffed), compute one feature row per candidate, score
the rows with a small model (logistic regression or gradient-boosted
trees, stored as plain JSON, numpy-only inference), and move the edge to
the best candidate only when it beats "keep" by the model's margin.

This module is shared by the pipeline hook (run_pipeline._edge_ranker_blocks)
and the offline harness (eval/edge_ranker), so offline evaluation and the
online stage compute identical features. It never imports run_pipeline.

Inputs needed at run time: the timed words, the audio file (decoded once,
streamed, only the windows around edges are kept), optionally the
model2vec sentence-embedding model (when the model uses the semantic
features) and Silero VAD (bundled with faster-whisper; when the model uses
the VAD features). A model whose inputs are unavailable is a no-op.
"""
import bisect
import hashlib
import json
import math
import os
import re
import subprocess

import numpy as np

VERSION = "edge-ranker-1"
SR = 16000
WINDOW_S = 15.0          # candidates within +/- this of the current edge
CTX_S = 3.0              # audio context each side for step features
PAD_S = 1.0
MERGE_S = 0.15           # candidates closer than this are one candidate
GAP_MIN_S = 0.3          # inter-word pause counted as a "gap" candidate
EDGE_GUARD_S = 0.5       # edges this close to the episode start/end stay put
CAND_TYPES = ("keep", "sent", "gap", "sil", "vad", "cp", "mp3", "slot")

FEATURES = [
    # candidate type indicators (a merged candidate can carry several)
    "is_keep", "t_sent", "t_gap", "t_sil", "t_vad", "t_cp", "t_mp3", "t_slot", "n_types",
    # geometry; "out" = the direction that makes the block longer
    "off_out", "abs_off", "side_end",
    # pause / sentence context at the candidate
    "pause_len", "pause_log",
    # semantic ad-score (Exp 24 potion head): in = ad side of the candidate
    "sem_in", "sem_out", "sem_delta", "sem_avail",
    # Silero VAD speech probability 1 s on each side
    "vad_in", "vad_out", "vad_delta", "vad_avail",
    # log-mel change-point strength (z within the edge window) and its rank
    "cp_z", "cp_rank",
    # loudness step (log-mel energy, dB, in minus out over CTX_S) and
    # speaker-change proxy (cosine distance of mean MFCC 1-12 over CTX_S)
    "loud_step_db", "spk_dist",
    # MP3 restart frames: distance to nearest, density, regularity
    "rst_dist", "rst_per_h", "rst_cv", "rst_avail",
    # block context
    "blk_len_log", "blk_pos", "blk_nmeth", "blk_ep_edge", "nbr_gap_log",
    "n_cands",
]
FI = {f: i for i, f in enumerate(FEATURES)}
SEM_FEATURES = ("sem_in", "sem_out", "sem_delta", "sem_avail")
VAD_FEATURES = ("vad_in", "vad_out", "vad_delta", "vad_avail")


# --------------------------------------------------------------------------
# MP3 encoder-restart frames (same algorithm as PR #17 _mp3_restart_times;
# kept here so this module stands alone until #17 is merged).
_MP3_BR = {1: (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320),
           2: (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160)}
_MP3_SR = {3: (44100, 48000, 32000), 2: (22050, 24000, 16000), 0: (11025, 12000, 8000)}


def _mp3_frame_header(b, o):
    if o + 4 > len(b) or b[o] != 0xFF or (b[o + 1] & 0xE0) != 0xE0:
        return None
    ver = (b[o + 1] >> 3) & 3
    layer = (b[o + 1] >> 1) & 3
    bri = (b[o + 2] >> 4) & 15
    sri = (b[o + 2] >> 2) & 3
    if ver == 1 or layer != 1 or bri in (0, 15) or sri == 3:
        return None
    mpeg1 = ver == 3
    br = _MP3_BR[1 if mpeg1 else 2][bri] * 1000
    sr = _MP3_SR[ver][sri]
    pad = (b[o + 2] >> 1) & 1
    flen = (144 if mpeg1 else 72) * br // sr + pad
    return flen, (1152 if mpeg1 else 576), sr, mpeg1, not (b[o + 1] & 1)


def _mp3_skip_id3(b, o):
    if b[o:o + 3] == b"ID3" and o + 10 <= len(b):
        sz = ((b[o + 6] & 127) << 21) | ((b[o + 7] & 127) << 14) | \
             ((b[o + 8] & 127) << 7) | (b[o + 9] & 127)
        return o + 10 + sz + (10 if b[o + 5] & 0x10 else 0)
    return o


def episode_restarts(path):
    """Restart times, or None when the file is not a parsable MP3."""
    if not path:
        return None
    t, d = mp3_restart_times(path)
    return t if d > 0 else None


def mp3_restart_times(path, mdb_min=100, cluster_s=1.0):
    """Times (s) of MP3 encoder-restart frames (main_data_begin == 0 right
    after a frame with main_data_begin >= mdb_min, clustered). Returns
    (times, duration_s) or ([], 0.0) when the file is not a clean Layer III
    stream."""
    try:
        with open(path, "rb") as f:
            b = f.read()
    except (OSError, TypeError):
        return [], 0.0
    n = len(b)
    o = _mp3_skip_id3(b, 0)
    t = 0.0
    junk = frames = 0
    prev_mdb = None
    out = []
    while o + 4 <= n:
        h = _mp3_frame_header(b, o)
        if h is not None and o + h[0] + 4 <= n and _mp3_frame_header(b, o + h[0]) is None \
                and b[o + h[0]:o + h[0] + 3] not in (b"TAG", b"ID3"):
            h = None
        if h is None:
            if b[o:o + 3] == b"ID3":
                o2 = _mp3_skip_id3(b, o)
                if o2 > o:
                    o = o2
                    continue
            if b[o:o + 3] == b"TAG" and n - o == 128:
                break
            o += 1
            junk += 1
            continue
        flen, spf, sr, mpeg1, crc = h
        p = o + 4 + (2 if crc else 0)
        if p + 2 > n or flen <= 0:
            break
        mdb = ((b[p] << 1) | (b[p + 1] >> 7)) if mpeg1 else b[p]
        if mdb == 0 and prev_mdb is not None and prev_mdb >= mdb_min:
            if not out or t - out[-1] > cluster_s:
                out.append(round(t, 3))
        prev_mdb = mdb
        frames += 1
        t += spf / sr
        o += flen
    if frames < 100 or junk > 0.05 * n:
        return [], 0.0
    return out, t


# --------------------------------------------------------------------------
# Semantic sentence scores (same sentence split / embedding / head form as
# Exp 24, PR #16).
_SEM = {}


def sem_model(model_dir):
    if model_dir in _SEM:
        return _SEM[model_dir]
    from tokenizers import Tokenizer
    tok = Tokenizer.from_file(os.path.join(model_dir, "tokenizer.json"))
    raw = open(os.path.join(model_dir, "model.safetensors"), "rb").read()
    n = int.from_bytes(raw[:8], "little")
    hdr = json.loads(raw[8:8 + n])
    name = [k for k in hdr if k != "__metadata__"][0]
    meta = hdr[name]
    dt = {"F32": np.float32, "F16": np.float16}[meta["dtype"]]
    a, b = meta["data_offsets"]
    emb = np.frombuffer(raw[8 + n + a:8 + n + b], dtype=dt).reshape(meta["shape"]).astype(np.float32)
    special = {i for i in (tok.token_to_id(t) for t in ("[CLS]", "[SEP]", "[PAD]")) if i is not None}
    _SEM[model_dir] = (tok, emb, special)
    return _SEM[model_dir]


def sentences(words, max_words=40, gap_s=1.0):
    out, cur = [], []
    for w in sorted(words):
        if cur and (w[0] - cur[-1][1] >= gap_s or len(cur) >= max_words):
            out.append((cur[0][0], cur[-1][1], " ".join(x[2].strip() for x in cur)))
            cur = []
        cur.append(w)
        if w[2].strip()[-1:] in ".?!":
            out.append((cur[0][0], cur[-1][1], " ".join(x[2].strip() for x in cur)))
            cur = []
    if cur:
        out.append((cur[0][0], cur[-1][1], " ".join(x[2].strip() for x in cur)))
    return out


def sem_embed(texts, model_dir):
    tok, emb, special = sem_model(model_dir)
    out = np.zeros((len(texts), emb.shape[1]), np.float32)
    for k, enc in enumerate(tok.encode_batch(list(texts), add_special_tokens=False)):
        ids = [i for i in enc.ids if i not in special and i < len(emb)]
        if ids:
            v = emb[ids].mean(0)
            out[k] = v / (np.linalg.norm(v) + 1e-8)
    return out


def sem_probs(E, head):
    """Exp 24 head on [previous, current, next] sentence embeddings."""
    if len(E) == 0:
        return np.zeros(0)
    z = np.zeros((1, E.shape[1]), np.float32)
    X = np.hstack([np.vstack([z, E[:-1]]), E, np.vstack([E[1:], z])])
    s = X @ np.asarray(head["w"], np.float32) + float(head["b"])
    return 1.0 / (1.0 + np.exp(-s))


# --------------------------------------------------------------------------
# Audio: one streamed decode, keep only the windows around edges.
def decode_windows(path, spans, sr=SR):
    """spans: sorted, non-overlapping (t0, t1). Returns [(t0, float32 array)]
    with exact sample alignment (single sequential decode, no seeking)."""
    want = [(max(0, int(a * sr)), max(0, int(b * sr))) for a, b in spans]
    bufs = [[] for _ in want]
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-threads", "1", "-i", path, "-ac", "1",
                          "-ar", str(sr), "-f", "f32le", "-acodec", "pcm_f32le", "-"],
                         stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    pos = 0
    chunk = 1 << 20
    try:
        while True:
            raw = p.stdout.read(chunk * 4)
            if not raw:
                break
            x = np.frombuffer(raw[:len(raw) // 4 * 4], np.float32)
            a0, a1 = pos, pos + len(x)
            for k, (s, e) in enumerate(want):
                if e > a0 and s < a1:
                    bufs[k].append(x[max(s, a0) - a0:min(e, a1) - a0].copy())
            pos = a1
            if want and pos >= want[-1][1]:
                break
    finally:
        p.stdout.close()
        p.kill()
        p.wait()
    return [(s / sr, np.concatenate(b) if b else np.zeros(0, np.float32))
            for (s, _), b in zip(want, bufs)]


_FB = {}


def _melfb(nfft=512, sr=SR, nb=40):
    if "fb" not in _FB:
        mel = lambda f: 2595 * np.log10(1 + f / 700)
        imel = lambda m: 700 * (10 ** (m / 2595) - 1)
        pts = imel(np.linspace(mel(60), mel(7600), nb + 2))
        bins = np.floor((nfft + 1) * pts / sr).astype(int)
        fb = np.zeros((nb, nfft // 2 + 1), np.float32)
        for i in range(nb):
            a, b, c = bins[i], bins[i + 1], bins[i + 2]
            fb[i, a:b] = (np.arange(a, b) - a) / max(b - a, 1)
            fb[i, b:c] = (c - np.arange(b, c)) / max(c - b, 1)
        _FB["fb"] = fb
        _FB["win"] = np.hanning(400).astype(np.float32)
        k = np.arange(nb)
        _FB["dct"] = np.cos(np.pi / nb * (k[None, :] + 0.5) * np.arange(13)[:, None]).astype(np.float32)
    return _FB["fb"], _FB["win"], _FB["dct"]


def frame_feats(x):
    """10 ms frames: log-mel (40), energy dB, MFCC 1-12."""
    fb, win, dct = _melfb()
    if len(x) < 400:
        return np.zeros((0, 40), np.float32), np.zeros(0, np.float32), np.zeros((0, 12), np.float32)
    nf = (len(x) - 400) // 160 + 1
    x = np.ascontiguousarray(x, np.float32)
    fr = np.lib.stride_tricks.as_strided(x, (nf, 400), (x.strides[0] * 160, x.strides[0])) * win
    pw = np.abs(np.fft.rfft(fr, 512)) ** 2 + 1e-10
    lm = np.log(pw @ fb.T + 1e-8).astype(np.float32)
    edb = (10 * np.log10(np.mean(fr ** 2, 1) + 1e-10)).astype(np.float32)
    mfcc = (lm @ dct.T)[:, 1:13]
    return lm, edb, mfcc


_VAD = {}


def vad_probs(x):
    """Silero VAD (faster-whisper's bundled ONNX) speech probability per
    32 ms; None when unavailable."""
    if "m" not in _VAD:
        try:
            from faster_whisper.vad import get_vad_model
            _VAD["m"] = get_vad_model()
        except Exception:
            _VAD["m"] = None
    m = _VAD["m"]
    if m is None or len(x) < 512:
        return None
    n = len(x) // 512 * 512
    out = m(np.ascontiguousarray(x[:n], np.float32))
    return np.asarray(out, np.float32).reshape(-1)


def vad_available():
    return vad_probs(np.zeros(1024, np.float32)) is not None


# --------------------------------------------------------------------------
class EdgeWindow:
    """Audio analysis of one edge window [t0, t0 + len)."""

    def __init__(self, t0, x, use_vad=True):
        self.t0 = t0
        self.lm, self.edb, self.mfcc = frame_feats(x)
        self.n = len(self.edb)
        self.vad = vad_probs(x) if use_vad else None
        # change curve at 0.1 s: distance between mean standardized log-mel
        # of CTX_S before and after, normalised by sqrt(bands)
        P = self.lm[: self.n // 10 * 10].reshape(-1, 10, 40).mean(1) if self.n >= 10 else np.zeros((0, 40))
        self.cp = np.zeros(len(P))
        W = int(CTX_S * 10)
        if len(P) > 2 * W + 2:
            Z = (P - P.mean(0)) / (P.std(0) + 1e-6)
            cs = np.vstack([np.zeros((1, 40)), np.cumsum(Z, 0)])
            t = np.arange(W, len(P) - W)
            self.cp[W:len(P) - W] = np.linalg.norm((cs[t] - cs[t - W]) - (cs[t + W] - cs[t]), axis=1) / W / math.sqrt(40)
        v = self.cp[self.cp > 0]
        self.cp_mu = float(v.mean()) if len(v) else 0.0
        self.cp_sd = float(v.std()) + 1e-6 if len(v) else 1.0

    def fi(self, t):  # 10 ms frame index
        return int(round((t - self.t0) * 100))

    def mean_db(self, a, b):
        i, j = max(0, self.fi(a)), min(self.n, self.fi(b))
        return float(self.edb[i:j].mean()) if j > i else 0.0

    def mean_mfcc(self, a, b):
        i, j = max(0, self.fi(a)), min(self.n, self.fi(b))
        return self.mfcc[i:j].mean(0) if j > i else None

    def vad_mean(self, a, b):
        if self.vad is None:
            return None
        i = max(0, int((a - self.t0) * SR / 512))
        j = min(len(self.vad), int((b - self.t0) * SR / 512))
        return float(self.vad[i:j].mean()) if j > i else None

    def cp_at(self, t):
        k = int(round((t - self.t0) * 10))
        lo, hi = max(0, k - 2), min(len(self.cp), k + 3)
        return float(self.cp[lo:hi].max()) if hi > lo else 0.0

    def cp_peaks(self, lo, hi, top=6, pct=70):
        v = self.cp
        if not len(v) or not (v > 0).any():
            return []
        thr = np.percentile(v[v > 0], pct)
        out = []
        for k in range(1, len(v) - 1):
            t = self.t0 + k / 10.0 + 0.05
            if lo <= t <= hi and v[k] >= thr and v[k] == v[max(0, k - 10):k + 11].max():
                out.append((float(v[k]), t))
        return [t for _, t in sorted(out, reverse=True)[:top]]

    def silences(self, lo, hi, min_s=0.25):
        if not self.n:
            return []
        thr = float(np.percentile(self.edb, 10)) + 3.0
        low = self.edb < thr
        out, i = [], 0
        while i < self.n:
            if low[i]:
                j = i
                while j < self.n and low[j]:
                    j += 1
                a, b = self.t0 + i / 100.0, self.t0 + j / 100.0
                if j - i >= min_s * 100 and b >= lo and a <= hi:
                    out.append((a, b))
                i = j
            else:
                i += 1
        return out

    def vad_edges(self, lo, hi, min_s=0.2):
        """(start-of-nonspeech, end-of-nonspeech) runs, prob < 0.5 after a
        5-step median filter."""
        if self.vad is None or len(self.vad) < 5:
            return []
        p = self.vad
        pm = np.array([np.median(p[max(0, k - 2):k + 3]) for k in range(len(p))])
        low = pm < 0.5
        out, i, step = [], 0, 512 / SR
        while i < len(low):
            if low[i]:
                j = i
                while j < len(low) and low[j]:
                    j += 1
                a, b = self.t0 + i * step, self.t0 + j * step
                if (j - i) * step >= min_s and b >= lo and a <= hi:
                    out.append((a, b))
                i = j
            else:
                i += 1
        return out


class Episode:
    """Everything the ranker needs about one episode (built once)."""

    def __init__(self, words, duration, restarts=None, slots=None):
        self.words = sorted(tuple(w[:3]) for w in words)
        self.duration = float(duration)
        self.ws = [w[0] for w in self.words]
        self.gaps = []  # (a, b, sentence_end)
        for a, b in zip(self.words, self.words[1:]):
            sent = a[2].strip()[-1:] in ".?!"
            if sent or b[0] - a[1] >= GAP_MIN_S:
                self.gaps.append((a[1], max(a[1], b[0]), sent))
        self.gap_lo = [g[0] for g in self.gaps]
        self.restarts = sorted(restarts) if restarts is not None else None
        self.slots = slots or []
        self.sents = []
        self.sent_emb = None
        self.sent_p = None
        r = self.restarts
        if r is not None and self.duration > 0:
            self.rst_per_h = len(r) / (self.duration / 3600.0)
            iv = np.diff(r) if len(r) > 2 else np.array([])
            self.rst_cv = float(iv.std() / (iv.mean() + 1e-6)) if len(iv) else 0.0
        else:
            self.rst_per_h, self.rst_cv = 0.0, 0.0

    def gap_at(self, t, tol=0.05):
        k = bisect.bisect_right(self.gap_lo, t + tol)
        for j in range(max(0, k - 3), k):
            a, b, s = self.gaps[j]
            if a - tol <= t <= b + tol:
                return b - a, s
        return 0.0, False

    def set_sentences(self, sents, emb):
        self.sents = list(sents)
        self.sent_emb = emb
        self.sent_s = [s[0] for s in self.sents]
        self.sent_e = [s[1] for s in self.sents]

    def set_head(self, head):
        self.sent_p = sem_probs(self.sent_emb, head) if (head is not None and self.sent_emb is not None) else None

    def sem_around(self, t, k=2, horizon=30.0):
        """Mean head prob of up to k whole sentences after / before t."""
        if self.sent_p is None or not len(self.sents):
            return None, None
        i = bisect.bisect_left(self.sent_s, t - 0.05)
        aft = [self.sent_p[j] for j in range(i, min(len(self.sents), i + k)) if self.sents[j][0] <= t + horizon]
        j = bisect.bisect_right(self.sent_e, t + 0.05)
        bef = [self.sent_p[m] for m in range(max(0, j - k), j) if self.sents[m][1] >= t - horizon]
        return (float(np.mean(aft)) if aft else None), (float(np.mean(bef)) if bef else None)


def _n_methods(label):
    head = str(label or "").split(":")[0]
    return len([m for m in head.split("/") if m])


def edge_list(blocks, duration):
    """[(block_index, side, t)] for edges that may move."""
    out = []
    for i, b in enumerate(blocks):
        s, e = float(b[0]), float(b[1])
        if s > EDGE_GUARD_S:
            out.append((i, "start", s))
        if e < duration - EDGE_GUARD_S:
            out.append((i, "end", e))
    return out


def window_spans(edges, duration):
    sp = sorted((max(0.0, t - WINDOW_S - CTX_S - PAD_S), min(duration + 1, t + WINDOW_S + CTX_S + PAD_S))
                for _, _, t in edges)
    out = []
    for a, b in sp:
        if out and a <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def candidates(ep, win, side, t):
    """[(time, set(types))] within WINDOW_S of t, merged within MERGE_S;
    index 0 is always the current edge ("keep")."""
    lo, hi = t - WINDOW_S, t + WINDOW_S
    raw = []
    k0 = bisect.bisect_left(ep.gap_lo, lo - 5)
    for a, b, sent in ep.gaps[k0:]:
        if a > hi:
            break
        L = b - a
        typ = "sent" if sent else "gap"
        if L < 0.08:
            raw.append(((a + b) / 2, typ))
        else:
            raw.append((b - 0.05 if side == "start" else a + 0.05, typ))
            if sent and L >= GAP_MIN_S:
                raw.append((b - 0.05 if side == "start" else a + 0.05, "gap"))
            if L >= 1.0:
                raw.append(((a + b) / 2, typ))
    if win is not None:
        for a, b in win.silences(lo, hi):
            raw.append((b - 0.05 if side == "start" else a + 0.05, "sil"))
        for a, b in win.vad_edges(lo, hi):
            raw.append((b if side == "start" else a, "vad"))
        for c in win.cp_peaks(lo, hi):
            raw.append((c, "cp"))
    if ep.restarts:
        k = bisect.bisect_left(ep.restarts, lo)
        while k < len(ep.restarts) and ep.restarts[k] <= hi:
            raw.append((ep.restarts[k], "mp3"))
            k += 1
    for s, e in ep.slots:
        x = s if side == "start" else e
        if lo <= x <= hi:
            raw.append((float(x), "slot"))
    raw = sorted((round(c, 3), ty) for c, ty in raw if lo <= c <= hi and abs(c - t) > MERGE_S)
    out = [(round(t, 3), {"keep"})]
    for c, ty in raw:
        if len(out) > 1 and c - out[-1][0] <= MERGE_S:
            out[-1][1].add(ty)
        else:
            out.append((c, {ty}))
    return out


def feature_rows(ep, win, blocks, bi, side, t, cands):
    """One row per candidate (np.float32, len(FEATURES) columns)."""
    s, e = float(blocks[bi][0]), float(blocks[bi][1])
    label = blocks[bi][2] if len(blocks[bi]) > 2 else ""
    if side == "start":
        nb = float(blocks[bi - 1][1]) if bi > 0 else 0.0
        nbr_gap = s - nb
    else:
        nb = float(blocks[bi + 1][0]) if bi + 1 < len(blocks) else ep.duration
        nbr_gap = nb - e
    X = np.zeros((len(cands), len(FEATURES)), np.float32)
    cpv = [win.cp_at(c) if win is not None else 0.0 for c, _ in cands]
    order = np.argsort(-np.asarray(cpv)) if cands else []
    rank = np.empty(len(cands))
    rank[order] = np.arange(len(cands))
    for r, (c, types) in enumerate(cands):
        f = X[r]
        f[FI["is_keep"]] = "keep" in types
        for ty in CAND_TYPES[1:]:
            f[FI["t_" + ty]] = ty in types
        f[FI["n_types"]] = len(types - {"keep"})
        off = (t - c) if side == "start" else (c - t)
        f[FI["off_out"]] = off
        f[FI["abs_off"]] = abs(off)
        f[FI["side_end"]] = side == "end"
        L, _ = ep.gap_at(c)
        f[FI["pause_len"]] = min(L, 10.0)
        f[FI["pause_log"]] = math.log1p(min(L, 10.0) * 10)
        aft, bef = ep.sem_around(c)
        if aft is not None or bef is not None:
            pin, pout = (aft, bef) if side == "start" else (bef, aft)
            pin = 0.5 if pin is None else pin
            pout = 0.5 if pout is None else pout
            f[FI["sem_in"]], f[FI["sem_out"]] = pin, pout
            f[FI["sem_delta"]] = pin - pout
            f[FI["sem_avail"]] = 1
        if win is not None:
            a1, b1 = win.vad_mean(c - 1.0, c), win.vad_mean(c, c + 1.0)
            if a1 is not None and b1 is not None:
                vin, vout = (b1, a1) if side == "start" else (a1, b1)
                f[FI["vad_in"]], f[FI["vad_out"]], f[FI["vad_delta"]] = vin, vout, vin - vout
                f[FI["vad_avail"]] = 1
            f[FI["cp_z"]] = (cpv[r] - win.cp_mu) / win.cp_sd
            f[FI["cp_rank"]] = rank[r] / max(1, len(cands) - 1)
            dba, dbb = win.mean_db(c - CTX_S, c), win.mean_db(c, c + CTX_S)
            f[FI["loud_step_db"]] = (dbb - dba) if side == "start" else (dba - dbb)
            ma, mb = win.mean_mfcc(c - CTX_S, c), win.mean_mfcc(c, c + CTX_S)
            if ma is not None and mb is not None:
                f[FI["spk_dist"]] = 1 - float(ma @ mb / (np.linalg.norm(ma) * np.linalg.norm(mb) + 1e-8))
        if ep.restarts is not None:
            k = bisect.bisect_left(ep.restarts, c)
            d = min([abs(ep.restarts[j] - c) for j in (k - 1, k) if 0 <= j < len(ep.restarts)] or [30.0])
            f[FI["rst_dist"]] = min(d, 30.0)
            f[FI["rst_per_h"]] = min(ep.rst_per_h, 200.0)
            f[FI["rst_cv"]] = min(ep.rst_cv, 10.0)
            f[FI["rst_avail"]] = 1
        else:
            f[FI["rst_dist"]] = 30.0
        f[FI["blk_len_log"]] = math.log(max(e - s, 1.0))
        f[FI["blk_pos"]] = s / max(ep.duration, 1.0)
        f[FI["blk_nmeth"]] = _n_methods(label)
        f[FI["blk_ep_edge"]] = (s <= 1.0) or (e >= ep.duration - 1.0)
        f[FI["nbr_gap_log"]] = math.log1p(max(nbr_gap, 0.0))
        f[FI["n_cands"]] = len(cands)
    return X


def episode_tables(ep, blocks, audio_path, use_vad=True):
    """Candidates + features for every movable edge of `blocks` (sorted).
    Semantic columns use whatever head is set on `ep` (zero when none)."""
    edges = edge_list(blocks, ep.duration)
    wins = []
    if audio_path and edges:
        for t0, x in decode_windows(audio_path, window_spans(edges, ep.duration)):
            wins.append(EdgeWindow(t0, x, use_vad=use_vad))
    out = []
    for bi, side, t in edges:
        w = next((w for w in wins if w.t0 <= t - WINDOW_S and t + WINDOW_S <= w.t0 + w.n / 100.0), None)
        if w is None:
            w = next((w for w in wins if w.t0 <= t <= w.t0 + w.n / 100.0), None)
        cands = candidates(ep, w, side, t)
        out.append(dict(block=bi, side=side, t=t, cands=[c for c, _ in cands],
                        types=[sorted(ty) for _, ty in cands],
                        X=feature_rows(ep, w, blocks, bi, side, t, cands)))
    return out


def refresh_sem(ep, tables):
    """Recompute the semantic columns in place for the head set on ep."""
    for tb in tables:
        side = tb["side"]
        for r, c in enumerate(tb["cands"]):
            f = tb["X"][r]
            aft, bef = ep.sem_around(c)
            for k in SEM_FEATURES:
                f[FI[k]] = 0
            if aft is None and bef is None:
                continue
            pin, pout = (aft, bef) if side == "start" else (bef, aft)
            pin = 0.5 if pin is None else pin
            pout = 0.5 if pout is None else pout
            f[FI["sem_in"]], f[FI["sem_out"]], f[FI["sem_delta"]], f[FI["sem_avail"]] = pin, pout, pin - pout, 1


# --------------------------------------------------------------------------
# Models: plain JSON, numpy inference.
def load_model(path):
    with open(path) as f:
        m = json.load(f)
    if m.get("version") != VERSION:
        raise ValueError(f"model version {m.get('version')!r} != {VERSION}")
    if m.get("features") != FEATURES:
        raise ValueError("model feature list does not match this code")
    return m


def predict(model, X):
    X = np.asarray(X, np.float64)
    if model["kind"] == "logreg":
        Z = (X - np.asarray(model["mean"])) / np.asarray(model["std"])
        z = Z @ np.asarray(model["coef"]) + float(model["intercept"])
    elif model["kind"] == "gbt":
        z = np.full(len(X), float(model["init"]))
        lr = float(model["lr"])
        for tr in model["trees"]:
            f, th, l, r, v = tr["f"], tr["t"], tr["l"], tr["r"], tr["v"]
            for i in range(len(X)):
                n = 0
                while l[n] != -1:
                    n = l[n] if X[i, f[n]] <= th[n] else r[n]
                z[i] += lr * v[n]
    else:
        raise ValueError(f"unknown model kind {model['kind']!r}")
    return 1.0 / (1.0 + np.exp(-z))


def model_requires(model):
    req = set(model.get("requires", []))
    return req


def decide(model, X):
    """(chosen_row, p) — row 0 is keep; move only if best beats keep by margin."""
    p = predict(model, X)
    if len(p) < 2:
        return 0, p
    j = 1 + int(np.argmax(p[1:]))
    return (j if p[j] - p[0] >= float(model.get("margin", 0.1)) else 0), p


def apply_choices(blocks, tables, choices, duration, min_len=15.0, max_len=720.0):
    """New block list from per-edge chosen times; a move that would break
    ordering / overlap / length limits is dropped (edge kept)."""
    blocks = [list(b) for b in blocks]
    moves = []
    for tb, j in zip(tables, choices):
        if j == 0:
            continue
        bi, side, c = tb["block"], tb["side"], tb["cands"][j]
        s, e = blocks[bi][0], blocks[bi][1]
        ns, ne = (c, e) if side == "start" else (s, c)
        lo = blocks[bi - 1][1] + 0.5 if bi > 0 else 0.0
        hi = blocks[bi + 1][0] - 0.5 if bi + 1 < len(blocks) else duration
        L = ne - ns
        if ns < lo or ne > hi or L < min(min_len, e - s) or L > max_len:
            continue
        blocks[bi][0], blocks[bi][1] = round(ns, 2), round(ne, 2)
        moves.append(f"block {bi} {side} {tb['t']:.2f}s -> {c:.2f}s ({'+'.join(tb['types'][j])})")
    return [tuple(b) for b in blocks], moves


def rerank_blocks(blocks, words, mp3_path=None, duration=None, model=None,
                  sem_model_dir=None, slots=None, min_len=15.0, max_len=720.0):
    """Pipeline entry point. Returns (blocks, info)."""
    info = {"moves": []}
    req = model_requires(model)
    if "sem" in req and not (sem_model_dir and os.path.isdir(sem_model_dir) and model.get("sem_head")):
        info["skipped"] = "model needs the semantic embedding model (PAD_EDGE_RANKER_SEM_MODEL)"
        return blocks, info
    if "vad" in req and not vad_available():
        info["skipped"] = "model needs Silero VAD (faster-whisper) which is unavailable"
        return blocks, info
    if "slot" in req and not slots:
        info["skipped"] = "model needs slot-diff edges, none given"
        return blocks, info
    ep = Episode(words, duration or (max(w[1] for w in words) if words else 0.0),
                 restarts=episode_restarts(mp3_path), slots=slots)
    if "sem" in req:
        sents = sentences(ep.words)
        ep.set_sentences(sents, sem_embed([t for _, _, t in sents], sem_model_dir))
        ep.set_head(model["sem_head"])
    blocks = sorted(tuple(b) for b in blocks)
    tables = episode_tables(ep, blocks, mp3_path, use_vad="vad" in req)
    choices = [decide(model, tb["X"])[0] for tb in tables]
    out, moves = apply_choices(blocks, tables, choices, ep.duration, min_len, max_len)
    info["moves"] = moves
    return out, info


def file_sha(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()[:16]
