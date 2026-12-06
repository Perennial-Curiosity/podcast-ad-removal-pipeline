"""Exp 25 design sim on SB all-24 ONLY. bracket rule + single-edge rule."""
import sys, json, numpy as np, bisect, itertools
sys.path.insert(0, '/workspace/sb25'); import sb_score as S
C = '/workspace/podcast-ad-removal-pipeline/eval_work/exp24/cache/'
_, det = S.run('pr14_main')
E = {}
for i, d in det.items():
    c = json.load(open(C + f'sb_{i}.json')); R = [a for a, b in c['mp3']]
    E[i] = (R, len(R) / c['dur'] * 3600, d['blocks'], d['matched'])
def snap(blocks, R, dens, P):
    out = [list(b[:2]) for b in blocks]
    for k, b in enumerate(out):
        s, e = b; lo = out[k-1][1] + 0.5 if k else 0.0; hi = blocks[k+1][0] - 0.5 if k + 1 < len(blocks) else 9e9
        done = [False, False]
        loc = sum(1 for r in R if s - P['LW'] <= r <= e + P['LW']) / max(1.0, (e - s + 2 * P['LW'])) * 3600
        if P['bracket'] and dens <= P['BG'] and loc <= P['LG']:
            best = None
            for ra, rb in zip(R, R[1:]):
                if not (P['minseg'] <= rb - ra <= P['maxseg']): continue
                inter = max(0, min(e, rb) - max(s, ra)); uni = max(e, rb) - min(s, ra)
                if inter / uni >= P['iou'] and (best is None or inter / uni > best[0]): best = (inter / uni, ra, rb)
            if best:
                _, ra, rb = best
                if P['bmin'] <= abs(ra - s) <= P['bmax'] and ra >= lo: b[0] = ra
                if P['bmin'] <= abs(rb - e) <= P['bmax'] and rb <= hi: b[1] = rb
                done = [True, True]
        if P['W'] and dens <= P['G']:
            for side in (0, 1):
                if done[side]: continue
                t = b[side]; j = bisect.bisect(R, t); c = [R[x] for x in (j-1, j) if 0 <= x < len(R) and abs(R[x]-t) <= P['W']]
                if not c: continue
                r = min(c, key=lambda r: abs(r - t))
                if abs(r - t) < P['minmove']: continue
                if side == 0 and (r < lo or r >= b[1] - 5): continue
                if side == 1 and (r > hi or r <= b[0] + 5): continue
                b[side] = r
    return out
def sim(P, only=None):
    errs = []; st = dict(mv=0, cl=0, fa=0, lost=0, gain=0); per = {}
    for i, (R, dens, blocks, matched) in E.items():
        nb = snap(blocks, R, dens, P); sh = i.split('-')[0]
        for li, bi, se, ee in matched:
            for side, err in ((0, se), (1, ee)):
                edge = blocks[bi][side]; truth = edge - err; ne = nb[bi][side] - truth; errs.append(ne)
                per.setdefault(sh, [0, 0, 0])
                if abs(nb[bi][side] - edge) > 0.05:
                    st['mv'] += 1; c = abs(ne) < abs(err); st['cl'] += c; st['fa'] += not c
                    st['lost'] += abs(err) <= 1 < abs(ne); st['gain'] += abs(ne) <= 1 < abs(err)
                    per[sh][0] += 1; per[sh][1] += c; per[sh][2] += not c
    a = np.abs(errs)
    return round(float(np.median(a)), 2), round(float(np.mean(a <= 1) * 100), 1), round(float(np.mean(a <= 2) * 100), 1), st, {k: v for k, v in per.items() if v[0]}
D = dict(LW=150, LG=1e9, bmin=0.0, BG=1e9, bracket=True, minseg=10, maxseg=300, iou=0.5, bmax=120, W=0, G=15, minmove=2.0)

D.update(bmin=1.0, W=0, G=15)
print('base', sim(dict(D, bracket=False))[:4])
print('episode gate 15 (planned)', sim(dict(D, BG=15))[:4])
for bmax in (120, 30, 10):
    print('no gate maxmove', bmax, sim(dict(D, BG=1e9, bmax=bmax))[:4])
for LG in (15, 30, 60, 120):
    print('local gate only (LW150) LG', LG, sim(dict(D, BG=1e9, LG=LG))[:4])
