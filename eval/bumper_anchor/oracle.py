import json, sys, numpy as np
H = '/workspace/podcast-ad-removal-pipeline/eval_work/bumper'
D = '/workspace/podcast-ad-removal-pipeline/eval_work/real_audio_gt/dai'
gt = json.load(open(D + '/gt/gt.json'))
runs = json.load(open(H + '/runs_dai_v2.json'))
pred = json.load(open(D + '/results/mb-v3_predictions.json'))
def P(slug):
    p = pred[slug] if slug in pred else None
    if isinstance(p, dict): p = p.get('blocks', p.get('pred', []))
    return [(float(b[0]), float(b[1])) for b in p]
def filt(rs, rmin, nmin, srcs):
    return [x for x in rs if x['r'] >= rmin and x['n'] >= nmin and x['src'][:3] in srcs]
def match(gs, ps):
    out = []
    for a, b in gs:
        best = max(ps, key=lambda p: max(0, min(b, p[1]) - max(a, p[0])), default=None)
        if best and min(b, best[1]) - max(a, best[0]) >= 0.5 * (b - a): out.append(((a, b), best))
    return out
for rmin, nmin, srcs in [(0.8, 3, ('sel', 'sib')), (0.85, 4, ('sel', 'sib')), (0.88, 4, ('sel', 'sib')), (0.85, 4, ('sib',)), (0.85, 4, ('sel',))]:
    near = {2: 0, 5: 0, 10: 0}; nE = 0
    for slug, g in gt.items():
        if slug not in runs: continue
        A = [e for x in filt(runs[slug]['runs'], rmin, nmin, srcs) for e in (x['s'], x['e'])]
        for a, b, _ in g['ads']:
            for e in (a, b):
                if e < 1 or e > runs[slug]['dur'] - 1: continue  # file edges trivial
                nE += 1
                d = min([abs(e - z) for z in A], default=1e9)
                for k in near: near[k] += d <= k
    print(f"r>={rmin} n>={nmin} {srcs}: interior GT edges {nE}; anchor within 2/5/10s: " + ' / '.join(f'{near[k]} ({100*near[k]/nE:.0f}%)' for k in near))
