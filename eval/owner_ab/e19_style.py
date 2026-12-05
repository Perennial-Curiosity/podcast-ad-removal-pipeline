"""Entry-19-style spectral-step events (RMS, centroid, flatness at 8 kHz;
step = |mean 1 s after - mean 1 s before|, z-scored, summed; top events at
~73/hour) vs our log-mel PCA change points, on the same true edges."""
import sys, json, subprocess, numpy as np
sys.path.insert(0, "/workspace/pad-novelty/pipeline"); import run_pipeline as rp
rp.log = lambda m: None
from edge_hit import hits
def load(path, sr):
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-ac", "1", "-ar", str(sr), "-f", "f32le", "-"], capture_output=True).stdout
    return np.frombuffer(raw, np.float32)
def e19_curve(path):
    sr = 8000; x = load(path, sr); hop = 800; n = len(x) // hop
    fr = x[:n * hop].reshape(n, hop) * np.hanning(hop)
    S = np.abs(np.fft.rfft(fr, axis=1)) + 1e-9; f = np.fft.rfftfreq(hop, 1 / sr)
    rms = np.log(np.sqrt((fr ** 2).mean(1)) + 1e-6); cen = (S * f).sum(1) / S.sum(1)
    flat = np.exp(np.log(S).mean(1)) / S.mean(1)
    F = np.stack([rms, cen, flat], 1); F = (F - F.mean(0)) / (F.std(0) + 1e-9)
    k = 10  # 1 s of 0.1 s frames
    cs = np.vstack([np.zeros((1, 3)), np.cumsum(F, 0)])
    step = np.zeros(n)
    for i in range(k, n - k):
        step[i] = np.abs((cs[i + k] - cs[i]) / k - (cs[i] - cs[i - k]) / k).sum()
    # per-second max so it is on the same 1 s grid as our curve
    m = n // 10
    return step[:m * 10].reshape(m, 10).max(1)
def ours(path):
    return rp._soundchange_curve(rp._spec_per_second(rp._load_wav_f32(path)))
if __name__ == "__main__":
    # args: json list of {"audio":..., "edges":[...]} ; prints both
    items = json.load(open(sys.argv[1])); label = sys.argv[2]
    pct19 = None
    res = {"ours": [[], [], [], []], "e19": [[], [], [], []]}
    for it in items:
        for name, fn in (("ours", ours), ("e19", e19_curve)):
            c = np.asarray(fn(it["audio"]), float)
            dur_h = len(c) / 3600.0
            # e19: threshold so events ~73/hour, like entry 19
            if name == "e19":
                order = np.sort(c)[::-1]; pct = 100.0 * (1 - min(1.0, 73 * dur_h * 3 / len(c)))
            else:
                pct = 95.0
            edges = [t for t in it["edges"] if 3 < t < len(c) - 3]
            d, rate, c1, c2 = hits(c, edges, pct)
            for L, v in zip(res[name], (d, rate, c1, c2)): L.append(v)
            print(it["audio"].split("/")[-1][:40], name, "d=", np.round(d, 1).tolist(), f"peaks/h={rate:.0f}", flush=True)
    from edge_hit import summarize
    for name in res: summarize(f"{label} {name}", *res[name])
