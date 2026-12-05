"""Score A/B blocks on the 12 historical musicbed diff slots (gt_dai_unsub.json; aligner edges)."""
import json, sys, numpy as np
G = json.load(open("/workspace/musicbed-repo-eval/gt_dai_unsub.json"))
print("| config | recall | FP | median | ≤1s | ≤2s | p90 | signed start / end |\n|---|---|---|---|---|---|---|---|")
for lab in sys.argv[1:]:
    ab = json.load(open(f"ab_{lab}.json")); f = n = fp = 0; se, ee = [], []
    for ep in ("286", "287"):
        bl = ab["u" + ep]; T = G[ep]
        fp += sum(1 for b in bl if not any(min(b[1], g[1]) - max(b[0], g[0]) > 0 for g in T))
        for g in T:
            n += 1; c = [b for b in bl if min(b[1], g[1]) - max(b[0], g[0]) >= 0.5 * (g[1] - g[0])]
            if not c: continue
            f += 1; b = min(c, key=lambda b: abs(b[0] - g[0]) + abs(b[1] - g[1])); se.append(b[0] - g[0]); ee.append(b[1] - g[1])
    a = np.abs(se + ee)
    print(f"| {lab} | {f}/{n} | {fp} | {np.median(a):.2f} | {100*np.mean(a<=1):.1f}% | {100*np.mean(a<=2):.1f}% | {np.percentile(a,90):.1f} | {np.mean(se):+.2f} / {np.mean(ee):+.2f} |")
