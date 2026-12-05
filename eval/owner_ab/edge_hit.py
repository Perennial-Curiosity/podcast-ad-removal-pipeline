"""Change-point hit rate at true edges (repo-standard: within 1 s / 2 s),
with chance baseline from peak density. Peaks = local max (±2 s) >= p95,
the same definition PAD_SOUNDCHANGE_SNAP uses."""
import numpy as np
def peaks(c, pct=95.0):
    th = np.percentile(c, pct)
    return np.array([j for j in range(2, len(c) - 2) if c[j] >= th and c[j] == c[j - 2:j + 3].max()])
def hits(c, edges, pct=95.0):
    p = peaks(c, pct)
    d = np.array([np.min(np.abs(p - t)) if len(p) else 1e9 for t in edges])
    rate = len(p) / (len(c) / 3600.0)
    # chance that a random time lies within w s of some peak
    ch = lambda w: min(1.0, len(p) * (2 * w + 1) / len(c))
    return d, rate, ch(1), ch(2)
def summarize(name, ds, rates, chs1, chs2):
    d = np.concatenate(ds) if ds else np.array([])
    print(f"{name}: edges={len(d)} within1s={np.mean(d<=1)*100:.0f}% ({int(np.sum(d<=1))}/{len(d)}) within2s={np.mean(d<=2)*100:.0f}% "
          f"median={np.median(d):.1f}s p90={np.percentile(d,90):.1f}s | peaks/h={np.mean(rates):.0f} chance1s={np.mean(chs1)*100:.0f}% chance2s={np.mean(chs2)*100:.0f}%")
    return d
if __name__ == "__main__":
    import pickle
    rows = pickle.load(open("trim_data_sc-v3.pkl", "rb"))
    for subset in ("dai",):
        ds, r, c1, c2 = [], [], [], []
        for st, e, bl, ads, w, desc, cp in rows:
            if st != subset: continue
            edges = [x for a in ads for x in (a[0], a[1]) if 3 < x < len(cp) - 3]
            d, rate, ch1, ch2 = hits(np.asarray(cp), edges); ds.append(d); r.append(rate); c1.append(ch1); c2.append(ch2)
        summarize(subset + " (diff GT edges)", ds, r, c1, c2)
