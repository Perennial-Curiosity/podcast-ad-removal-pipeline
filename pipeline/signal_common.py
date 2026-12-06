"""Signal code shared by the experiment branches (one implementation).

* MP3 encoder-restart frames (main_data_begin == 0 right after a frame with
  main_data_begin >= mdb_min): Exp 25 / PR #17 `_mp3_restart_times`.
* Semantic sentence scoring: Exp 24 / PR #16 `_sem_model`, `_sem_sentences`,
  `_sem_embed` (static model2vec, or an int8 ONNX sentence encoder when the
  model dir has model_quantized.onnx), `_sem_features`, `_sem_probs`.

Pure functions, numpy (+ tokenizers / onnxruntime for the semantic part), no
imports from run_pipeline. Behaviour is identical to the originals (checked on
real SB-25 MP3s and transcripts, see the PR #19 body); unit tests pin it.

Adopting from #16 / #17: delete the in-file copy and make the old name a thin
wrapper over this module, e.g. in #17
`_mp3_restart_times(path, mdb_min=None, cluster_s=None)` calls
`signal_common.mp3_restart_times(path, MP3_RESTART_MDB_MIN if mdb_min is None
else mdb_min, MP3_RESTART_CLUSTER_S if cluster_s is None else cluster_s)`; in
#16 `_sem_model/_sem_sentences/_sem_embed/_sem_features/_sem_probs` map to
`sem_model/sentences/sem_embed/sem_features/sem_probs`. Import it from the
pipeline dir with `sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))`
(as the PAD_EDGE_RANKER hook does). The marking helper (PR #18) carries its own
copy of the restart detector and could import it the same way.
"""
import json
import os

import numpy as np

# ---- MP3 encoder-restart frames (PR #17 algorithm) ----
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


MP3_RESTART_MDB_MIN = 100      # previous frame's main_data_begin (bytes)
MP3_RESTART_CLUSTER_S = 1.0    # restarts closer than this count once


def mp3_restart_times(path, mdb_min=MP3_RESTART_MDB_MIN, cluster_s=MP3_RESTART_CLUSTER_S):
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


# ---- Semantic sentence scores (PR #16 algorithm) ----
_SEM = {}


def sem_model(model_dir):
    """Load a model2vec static embedding model (tokenizer.json +
    model.safetensors) with numpy only, or a small transformer sentence
    encoder (model_quantized.onnx, e.g. all-MiniLM-L6-v2 int8). Cached per dir."""
    if model_dir in _SEM:
        return _SEM[model_dir]
    from tokenizers import Tokenizer
    tok = Tokenizer.from_file(os.path.join(model_dir, "tokenizer.json"))
    onnx_path = os.path.join(model_dir, "model_quantized.onnx")
    if os.path.exists(onnx_path):
        import onnxruntime as ort
        so = ort.SessionOptions()
        so.intra_op_num_threads = 1
        so.inter_op_num_threads = 1
        sess = ort.InferenceSession(onnx_path, so, providers=["CPUExecutionProvider"])
        tok.enable_truncation(128)
        _SEM[model_dir] = (tok, sess, None)
        return _SEM[model_dir]
    raw = open(os.path.join(model_dir, "model.safetensors"), "rb").read()
    n = int.from_bytes(raw[:8], "little")
    hdr = json.loads(raw[8:8 + n])
    name = [k for k in hdr if k != "__metadata__"][0]
    meta = hdr[name]
    dt = {"F32": np.float32, "F16": np.float16}[meta["dtype"]]
    a, b = meta["data_offsets"]
    emb = np.frombuffer(raw[8 + n + a:8 + n + b], dtype=dt).reshape(meta["shape"]).astype(np.float32)
    special = set()
    for t in ("[CLS]", "[SEP]", "[PAD]"):
        i = tok.token_to_id(t)
        if i is not None:
            special.add(i)
    _SEM[model_dir] = (tok, emb, special)
    return _SEM[model_dir]


def sentences(words, max_words=40, gap_s=1.0):
    """Split timed words into sentences: after .?! , at a gap >= gap_s, or
    every max_words words. Returns [(start, end, text)]."""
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
    """Mean of static token embeddings per text (or mean-pooled transformer
    output), L2-normalised."""
    tok, emb, special = sem_model(model_dir)
    if special is None:
        return sem_embed_onnx(texts, tok, emb)
    out = np.zeros((len(texts), emb.shape[1]), np.float32)
    for k, enc in enumerate(tok.encode_batch(list(texts), add_special_tokens=False)):
        ids = [i for i in enc.ids if i not in special and i < len(emb)]
        if ids:
            v = emb[ids].mean(0)
            out[k] = v / (np.linalg.norm(v) + 1e-8)
    return out


def sem_embed_onnx(texts, tok, sess, batch=64):
    """Mean-pooled, L2-normalised transformer sentence embeddings."""
    names = [i.name for i in sess.get_inputs()]
    outs = []
    for k in range(0, len(texts), batch):
        encs = tok.encode_batch(list(texts[k:k + batch]))
        L = max(len(e.ids) for e in encs)
        ids = np.zeros((len(encs), L), np.int64)
        am = np.zeros((len(encs), L), np.int64)
        for r, e in enumerate(encs):
            ids[r, :len(e.ids)] = e.ids
            am[r, :len(e.ids)] = 1
        feed = {"input_ids": ids, "attention_mask": am}
        if "token_type_ids" in names:
            feed["token_type_ids"] = np.zeros_like(ids)
        h = sess.run(None, {n: feed[n] for n in names})[0]
        m = am[:, :, None].astype(np.float32)
        v = (h * m).sum(1) / np.maximum(m.sum(1), 1e-9)
        outs.append(v / (np.linalg.norm(v, axis=1, keepdims=True) + 1e-8))
    return np.vstack(outs).astype(np.float32) if outs else np.zeros((0, 384), np.float32)


def sem_features(E):
    """Sentence features: [previous, current, next] embeddings."""
    z = np.zeros((1, E.shape[1]), np.float32)
    prev = np.vstack([z, E[:-1]]) if len(E) else E
    nxt = np.vstack([E[1:], z]) if len(E) else E
    return np.hstack([prev, E, nxt])


def sem_probs_from_embeddings(E, head):
    """Head probability per sentence from precomputed sentence embeddings."""
    if len(E) == 0:
        return np.zeros(0)
    z = sem_features(E) @ np.asarray(head["w"], np.float32) + float(head["b"])
    return 1.0 / (1.0 + np.exp(-z))


def sem_probs(sents, model_dir, head):
    """#16 `_sem_probs`: head probability per (start, end, text) sentence."""
    if not sents:
        return np.zeros(0)
    return sem_probs_from_embeddings(sem_embed([t for _, _, t in sents], model_dir), head)
