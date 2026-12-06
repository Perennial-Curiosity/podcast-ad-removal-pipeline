"""Exp 25 design sim on SB all-24 ONLY (owner never used): snap main block edges to nearest MP3 restart within W s,
only in episodes with restart density <= G per hour. Reports matched-edge median/w1 and moved counts."""
import sys, json, numpy as np, bisect
sys.path.insert(0, '/workspace/sb25'); import sb_score as S
C = '/workspace/podcast-ad-removal-pipeline/eval_work/exp24/cache/'
_, det = S.run('pr14_main')
E = {}
for i, d in det.items():
    c = json.load(open(C + f'sb_{i}.json')); R = [a for a, b in c['mp3']]; dens = len(R) / c['dur'] * 3600
    blocks = json.load(open(f'/workspace/sb25/out/pr14_main/{i}.json'))['blocks']
    E[i] = (R, dens, blocks, d['matched'])
def nearest(R, t, W):
    k = bisect.bisect(R, t); best = None
    for j in (k - 1, k):
        if 0 <= j < len(R) and abs(R[j] - t) <= W and (best is None or abs(R[j] - t) < abs(best - t)): best = R[j]
    return best
def sim(W, G, minmove=0.3, show=None):
    errs = []; mv = cl = fa = lost = gain = 0
    for i, (R, dens, blocks, matched) in E.items():
        if show and not i.startswith(show): continue
        on = dens <= G
        for li, bi, se, ee in matched:
            for side, err in (('s', se), ('e', ee)):
                edge = blocks[bi][0 if side == 's' else 1]; truth = edge - err; new = edge
                if on:
                    r = nearest(R, edge, W)
                    if r is not None and abs(r - edge) >= minmove: new = r
                ne = new - truth; errs.append(ne)
                if new != edge:
                    mv += 1; cl += abs(ne) < abs(err); fa += abs(ne) >= abs(err)
                    lost += abs(err) <= 1 < abs(ne); gain += abs(ne) <= 1 < abs(err)
    a = np.abs(errs)
    return round(float(np.median(a)), 2), round(float(np.mean(a <= 1) * 100), 1), mv, cl, fa, lost, gain
print('dens/h per ep:'); [print(' ', i[:40], round(v[1], 1), len(v[0])) for i, v in sorted(E.items())]
print('base', sim(0, 0))
for G in (5, 10, 15, 20, 1e9):
    for W in (2, 5, 10, 15, 20, 25, 30):
        print('G', G, 'W', W, sim(W, G))
