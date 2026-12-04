#!/usr/bin/env python3
"""Within-episode repeated-audio finder (bumper/sting candidates).
Log-mel 32 bands @ 5 Hz; 2 s windows z-normalised; query hop 0.4 s vs
column hop 0.2 s; score r(t) = max corr with any window >= MIN_LAG away.
"""
import os, sys, subprocess, time, json
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from _paths import *  # noqa
import numpy as np

SR = 8000
HOP = 0.2          # feature frame (s)
WIN = int(os.environ.get('REP_WIN', 15))
QSTEP = 2          # query every 0.4 s
MIN_LAG = 8.0      # s; exclude near-diagonal (loops/sustained tones)

def decode(path):
    p = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(SR),
                        "-f", "s16le", "-"], capture_output=True, check=True)
    return np.frombuffer(p.stdout, np.int16).astype(np.float32) / 32768.0

def melfb(n_fft, n_mels=int(os.environ.get('REP_MELS', 48)), fmin=100, fmax=3800):
    mel = lambda f: 2595 * np.log10(1 + f / 700)
    imel = lambda m: 700 * (10 ** (m / 2595) - 1)
    pts = imel(np.linspace(mel(fmin), mel(fmax), n_mels + 2))
    bins = np.fft.rfftfreq(n_fft, 1 / SR)
    fb = np.zeros((n_mels, len(bins)), np.float32)
    for i in range(n_mels):
        l, c, r = pts[i:i + 3]
        fb[i] = np.clip(np.minimum((bins - l) / (c - l), (r - bins) / (r - c)), 0, None)
    return fb

def features(x):
    n_fft, hop = 256, int(SR * HOP / 4)   # 50 ms hop, pool 4 -> 0.2 s
    n = 1 + (len(x) - n_fft) // hop
    idx = np.arange(n_fft)[None, :] + hop * np.arange(n)[:, None]
    fb = melfb(n_fft)
    out = []
    w = np.hanning(n_fft).astype(np.float32)
    for s in range(0, n, 20000):
        fr = x[idx[s:s + 20000]] * w
        S = np.abs(np.fft.rfft(fr, axis=1)) ** 2
        out.append(S @ fb.T)
    M = np.concatenate(out)
    m = M[: (len(M) // 4) * 4].reshape(-1, 4, M.shape[1]).mean(1)
    L = np.log(m + 1e-7)
    L = L - np.median(L, axis=0, keepdims=True)   # per-episode CMN
    return L.astype(np.float32)

def windows(F, step):
    T = len(F) - WIN + 1
    starts = np.arange(0, T, step)
    V = np.stack([F[s:s + WIN].ravel() for s in starts])
    energy = V.mean(1)
    V = V - V.mean(1, keepdims=True)
    sd = np.linalg.norm(V, axis=1, keepdims=True)
    V = V / np.maximum(sd, 1e-6)
    return starts, V.astype(np.float32), energy, sd.ravel()

def repeat_score(F):
    cs, C, ce, csd = windows(F, 1)
    qs, Q, qe, qsd = windows(F, QSTEP)
    floor = np.percentile(ce, 5) + 1.5          # ~ silence guard (log units)
    okc = (ce > floor) & (csd > 1.0)
    C = C * okc[:, None]
    lag = int(MIN_LAG / HOP)
    r = np.zeros(len(qs), np.float32); arg = np.full(len(qs), -1)
    for b in range(0, len(qs), 1024):
        S = Q[b:b + 1024] @ C.T
        for j, qi in enumerate(qs[b:b + 1024]):
            lo, hi = max(0, qi - lag), qi + lag
            S[j, lo:hi] = -1
        k = S.argmax(1)
        r[b:b + 1024] = S[np.arange(len(k)), k]; arg[b:b + 1024] = cs[k]
    okq = (qe > floor) & (qsd > 1.0)
    r[~okq] = 0
    return qs * HOP, r, arg * HOP

def runs(t, r, arg, thr=float(os.environ.get('REP_THR', 0.93)), min_len=1.2, gap=0.8):
    """Group query windows with r>=thr into runs (window covers [t, t+2])."""
    out = []
    hit = np.where(r >= thr)[0]
    for i in hit:
        s, e = t[i], t[i] + WIN * HOP
        if out and s - out[-1][1] <= gap:
            out[-1][1] = e; out[-1][2] = max(out[-1][2], float(r[i])); out[-1][3].append(float(arg[i]))
        else:
            out.append([s, e, float(r[i]), [float(arg[i])]])
    return [(float(a), float(b), m, float(np.median(p))) for a, b, m, p in out if b - a >= min_len + WIN * HOP - HOP]

def analyse(path, cache):
    if os.path.exists(cache):
        d = np.load(cache); return d["t"], d["r"], d["arg"], float(d["cpu"])
    c0 = time.process_time()
    F = features(decode(path))
    t, r, arg = repeat_score(F)
    cpu = time.process_time() - c0
    np.savez(cache, t=t, r=r, arg=arg, cpu=cpu, dur=len(F) * HOP)
    return t, r, arg, cpu

if __name__ == "__main__":
    p = sys.argv[1]
    t, r, a, cpu = analyse(p, "/tmp/rep_test.npz")
    print("cpu", cpu, "dur", t[-1], "pct", np.percentile(r,[50,90,99,99.9]).round(3))
    for x in runs(t, r, a):
        print("%.1f-%.1f r=%.2f match@%.1f" % x)

def diag_runs(t, r, arg, thr=float(os.environ.get('REP_LOW', 0.8)), tol=0.45, min_q=3):
    """Runs of consecutive queries whose best match keeps a constant lag
    (a diagonal stripe in the self-similarity matrix) -> exact repeats."""
    lag = arg - t
    out, cur = [], []
    for i in range(len(t)):
        ok = r[i] >= thr
        if ok and cur and abs(lag[i] - lag[cur[-1]]) <= tol and i - cur[-1] <= 2:
            cur.append(i); continue
        if len(cur) >= min_q: out.append(cur)
        cur = [i] if ok else []
    if len(cur) >= min_q: out.append(cur)
    res = []
    for c in out:
        res.append(dict(s=float(t[c[0]]), e=float(t[c[-1]] + WIN * HOP), r=float(np.mean(r[c])),
                        lag=float(np.median(lag[c])), n=len(c)))
    return res

def feat_cached(path, cache):
    if os.path.exists(cache):
        return np.load(cache)["F"]
    F = features(decode(path)); np.savez(cache, F=F); return F

def cross_score(Fq, Fc):
    """Best match of each query window of Fq anywhere in Fc (other episode)."""
    cs, C, ce, csd = windows(Fc, 1)
    qs, Q, qe, qsd = windows(Fq, QSTEP)
    fl_c = np.percentile(ce, 5) + 1.5; fl_q = np.percentile(qe, 5) + 1.5
    C = C * ((ce > fl_c) & (csd > 1.0))[:, None]
    r = np.zeros(len(qs), np.float32); arg = np.zeros(len(qs))
    for b in range(0, len(qs), 1024):
        S = Q[b:b + 1024] @ C.T
        k = S.argmax(1); r[b:b + 1024] = S[np.arange(len(k)), k]; arg[b:b + 1024] = cs[k] * HOP
    r[~((qe > fl_q) & (qsd > 1.0))] = 0
    return qs * HOP, r, arg

def _fz(F):
    G = F - F.mean(1, keepdims=True)
    return G / np.maximum(np.linalg.norm(G, axis=1, keepdims=True), 1e-6)

def refine_runs(Fq, Fc, rs, same=False, thr=float(os.environ.get('REF_THR', 0.45)), merge_gap=6.0, lag_tol=0.6):
    """Merge same-lag runs and re-find their edges at frame (0.2 s) level."""
    rs = sorted(rs, key=lambda x: (round(x['lag'] / lag_tol), x['s']))
    merged = []
    for x in sorted(rs, key=lambda x: x['s']):
        for m in merged:
            if abs(m['lag'] - x['lag']) <= lag_tol and x['s'] - m['e'] <= merge_gap and x['e'] >= m['s'] - merge_gap:
                m['s'] = min(m['s'], x['s']); m['e'] = max(m['e'], x['e']); m['n'] += x['n']; m['r'] = max(m['r'], x['r']); break
        else:
            merged.append(dict(x))
    Zq, Zc = _fz(Fq), _fz(Fc)
    out = []
    for m in merged:
        L0 = int(round(m['lag'] / HOP))
        best = None
        for L in range(L0 - 2, L0 + 3):
            i0, i1 = int(m['s'] / HOP), int(m['e'] / HOP)
            j0, j1 = i0 + L, i1 + L
            if j0 < 0 or j1 > len(Zc) or i1 > len(Zq): continue
            c = (Zq[i0:i1] * Zc[j0:j1]).sum(1).mean()
            if best is None or c > best[0]: best = (c, L)
        if best is None: continue
        L = best[1]
        lo, hi = max(0, -L), min(len(Zq), len(Zc) - L)
        c = np.full(len(Zq), -1.0, np.float32)
        c[lo:hi] = (Zq[lo:hi] * Zc[lo + L:hi + L]).sum(1)
        k = 5; cs = np.convolve(c, np.ones(k) / k, mode='same')
        i0, i1 = int(m['s'] / HOP), min(len(cs) - 1, int(m['e'] / HOP))
        core = i0 + int(np.argmax(cs[i0:i1 + 1]))
        if cs[core] < thr: continue
        def ext(i, d):
            miss, j = 0, i
            while 0 <= j + d < len(cs) and miss <= 3:
                j += d
                if cs[j] >= thr: i, miss = j, 0
                else: miss += 1
            return i
        a, b = ext(core, -1), ext(core, +1)
        if same and abs(L) * HOP < MIN_LAG: continue
        out.append(dict(src=m['src'], s=a * HOP, e=(b + 1) * HOP, lag=L * HOP, r=m['r'], n=m['n'],
                        c=float(cs[a:b + 1].mean())))
    # dedupe identical spans
    uniq = []
    for x in sorted(out, key=lambda x: (x['s'], -x['e'])):
        if uniq and abs(uniq[-1]['s'] - x['s']) < 0.5 and abs(uniq[-1]['e'] - x['e']) < 0.5: continue
        uniq.append(x)
    return uniq
