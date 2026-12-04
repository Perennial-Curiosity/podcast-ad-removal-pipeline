#!/usr/bin/env python3
"""Repo-standard numbers (TESTS.md rule) on gt_slots_A.json: recall, FP,
median |edge err|, % within 1 s / 2 s, p90, signed start/end; match =
coverage >= 50% of the label.  python3 score_owner.py pred_A.json [pred_B.json ...]"""
import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
import score_segments as S  # noqa: E402

def p90(xs):
    xs = sorted(xs)
    if not xs:
        return None
    k = 0.9 * (len(xs) - 1); f = int(k); c = min(f + 1, len(xs) - 1)
    return xs[f] + (xs[c] - xs[f]) * (k - f)

def score(pairs):
    matched = fp = ngt = 0; se = []; ee = []
    for preds, gt in pairs:
        m = S.match_segments_coverage(preds, gt, 0.5)
        ngt += len(gt); matched += len(m)
        used = {tuple(x[0]) for x in m}
        fp += sum(1 for p in preds if tuple(p) not in used and not any(S._overlap(p, g) > 0 for g in gt))
        for x in m:
            se.append(x[0][0] - x[1][0]); ee.append(x[0][1] - x[1][1])
    ab = [abs(v) for v in se + ee]
    r = lambda v: None if v is None else round(v, 2)
    return dict(recall=r(matched / ngt if ngt else 0), matched=matched, n_gt=ngt, fp=fp,
                median=r(S._median(ab)), within1=r(100 * sum(x <= 1 for x in ab) / len(ab)) if ab else None,
                within2=r(100 * sum(x <= 2 for x in ab) / len(ab)) if ab else None, p90=r(p90(ab)),
                signed_start=r(sum(se) / len(se)) if se else None, signed_end=r(sum(ee) / len(ee)) if ee else None)

gt = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "gt_slots_A.json")))
sub = gt["meta"]["owner_subset"]
for pf in sys.argv[1:]:
    pr = json.load(open(pf))
    eps = [e for e in ("286", "287") if e in pr]
    sp = lambda e: [(b[0], b[1]) for b in pr[e]]
    print(pf, "all slots", score([(sp(e), [tuple(x) for x in gt[e]["ads"]]) for e in eps]))
    print(pf, "owner subset", score([(sp(e), [tuple(gt[e]["ads"][i]) for i in sub[e]]) for e in eps]))
