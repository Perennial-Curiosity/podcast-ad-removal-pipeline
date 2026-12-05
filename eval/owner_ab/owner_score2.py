"""Repo-standard scoring (TESTS.md): coverage>=50% of label, FP = block overlapping
no label, per-edge signed error, median, within 1s/2s, p90.
Truth on OUR clock: owner host-read marks mapped by transcript alignment
(owner_mapped.json); owner dynamic slots with OUR fills, edges from word gaps."""
import json, sys, numpy as np
O = "/workspace/podcast-ad-removal-pipeline/eval_work/owner/"
m = json.load(open(O + "owner_mapped.json"))
DYN = {"286": [(0.0, 20.0, "pre-roll (Dick's)"), (1379.9, 1414.8, "Priceline @Got Junk slot"),
               (2382.7, 2411.9, "Priceline @Ozempic slot"), (3551.7, 3582.0, "Priceline @Leaf Filter slot")],
       "287": [(0.0, 29.4, "pre-roll (PayPal)"), (1543.0, 1572.6, "PayPal @Leaf Filter slot"),
               (2623.2, 2652.4, "PayPal @Leaf Filter 2 slot")]}
def truth(n):
    t = [(d[0], d[1], d[2], "dynamic") for d in DYN[n]]
    t += [(a["mapped"][0], a["mapped"][1], a["label"], "host_read") for a in m[n] if a["kind"] == "host_read"]
    return sorted(t)
def p90(x): return float(np.percentile(np.abs(x), 90)) if len(x) else float("nan")
def score(lab, kinds=("dynamic", "host_read")):
    ab = json.load(open(O + f"ab_{lab}.json"))
    found = ngt = fp = 0; se, ee = [], []
    for n in ("286", "287"):
        bl = [(b[0], b[1]) for b in ab["u" + n]]; T = truth(n)
        fp += sum(1 for b in bl if not any(min(b[1], g[1]) - max(b[0], g[0]) > 0 for g in T)) if kinds == ("dynamic", "host_read") else 0
        for g in T:
            if g[3] not in kinds: continue
            ngt += 1
            c = [b for b in bl if min(b[1], g[1]) - max(b[0], g[0]) >= 0.5 * (g[1] - g[0])]
            if not c: continue
            found += 1; b = min(c, key=lambda b: abs(b[0] - g[0]) + abs(b[1] - g[1]))
            se.append(b[0] - g[0]); ee.append(b[1] - g[1])
    a = np.abs(se + ee)
    return dict(recall=f"{found}/{ngt}", fp=fp, median=round(float(np.median(a)), 2), w1=round(100 * np.mean(a <= 1), 1),
                w2=round(100 * np.mean(a <= 2), 1), p90=round(p90(a), 1), s=round(float(np.mean(se)), 2), e=round(float(np.mean(ee)), 2))
if __name__ == "__main__":
    for kinds, name in ((("dynamic", "host_read"), "all 17"), (("host_read",), "host-read 10"), (("dynamic",), "dynamic 7")):
        print(f"\n### {name}\n| config | recall | FP | median | ≤1s | ≤2s | p90 | signed start / end |\n|---|---|---|---|---|---|---|---|")
        for lab in sys.argv[1:]:
            r = score(lab, kinds)
            print(f"| {lab} | {r['recall']} | {r['fp'] if name=='all 17' else '–'} | {r['median']} | {r['w1']}% | {r['w2']}% | {r['p90']} | {r['s']:+.2f} / {r['e']:+.2f} |")
