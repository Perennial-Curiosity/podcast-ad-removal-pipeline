import json, sys, os, random, numpy as np
from collections import defaultdict
sys.path.insert(0, '/workspace/pad-bumper/eval')
from score_segments import score_episode, aggregate, load_generic_gt
H = os.path.dirname(os.path.abspath(__file__))
D = '/workspace/podcast-ad-removal-pipeline/eval_work/real_audio_gt/dai'
gtr = load_generic_gt(D + '/gt/gt.json'); gtj = json.load(open(D + '/gt/gt.json'))
RUNS = sys.argv[1] if len(sys.argv) > 1 else H + '/runs_dai_v2.json'
PRED = sys.argv[2] if len(sys.argv) > 2 else D + '/results/mb-v3_predictions.json'
runs = json.load(open(RUNS)); pred = json.load(open(PRED))
slugs = [s for s in runs if s in pred and s in gtr]

def good(rs, cmin=0.6, lmin=2.5, srcs=('self', 'sib')):
    return [x for x in rs if x['c'] >= cmin and x['e'] - x['s'] >= lmin and x['src'].startswith(srcs)]

def snap_blocks(blocks, rs, W, mode='typed'):
    out = []
    for s, e in blocks:
        def inside(x): return max(0, min(e, x['e']) - max(s, x['s'])) >= 0.5 * (x['e'] - x['s'])
        if mode == 'typed':
            sa = [x['s'] for x in rs if inside(x)] + [x['e'] for x in rs if not inside(x) and x['e'] <= s + W and x['s'] < s]
            ea = [x['e'] for x in rs if inside(x)] + [x['s'] for x in rs if not inside(x) and x['s'] >= e - W and x['e'] > e]
        else:
            sa = ea = [z for x in rs for z in (x['s'], x['e'])]
        ns = min([z for z in sa if abs(z - s) <= W], key=lambda z: abs(z - s), default=s)
        ne = min([z for z in ea if abs(z - e) <= W], key=lambda z: abs(z - e), default=e)
        if ne - ns < 10: ns, ne = s, e
        out.append((ns, ne))
    return out

def oracle_blocks(blocks, rs, W, gts):
    out = []
    A = [z for x in rs for z in (x['s'], x['e'])]
    for s, e in blocks:
        g = max(gts, key=lambda g: max(0, min(e, g[1]) - max(s, g[0])), default=None)
        if not g or min(e, g[1]) - max(s, g[0]) <= 0: out.append((s, e)); continue
        cs = [z for z in A if abs(z - s) <= W] + [s]; ce = [z for z in A if abs(z - e) <= W] + [e]
        out.append((min(cs, key=lambda z: abs(z - g[0])), min(ce, key=lambda z: abs(z - g[1]))))
    return out

def score(pb, tag):
    rows, byg = [], defaultdict(list)
    for sl in slugs:
        r = score_episode(pb[sl], gtr[sl]); r['genre'] = gtj[sl]['genre']; rows.append(r); byg[r['genre']].append(r)
    a = aggregate(rows)
    cov = a.get('coverage', a)
    def g(d, *ks):
        for k in ks:
            if isinstance(d, dict) and k in d: d = d[k]
            else: return None
        return d
    return a, {k: aggregate(v) for k, v in byg.items()}

def summary(a):
    e = a['edges'] if 'edges' in a else a
    return e

if __name__ == '__main__':
    base = {sl: [(b[0], b[1]) for b in pred[sl]['blocks']] for sl in slugs}
    a, _ = score(base, 'base')
    print(json.dumps({k: v for k, v in a.items() if not isinstance(v, list)}, default=str)[:3000])

def line(tag, a):
    e = a['edges']; c = a['coverage']
    return (f"{tag:34s} covF1 {100*c['f1']:.1f} R {100*c['recall']:.0f}  start {e['signed_mean_start']:+.2f} end {e['signed_mean_end']:+.2f}  "
            f"|s| {e['mean_abs_start']:.2f} |e| {e['mean_abs_end']:.2f} med {e['median_abs']:.2f} <=2 {100*e['within_2s']:.0f}% <=5 {100*e['within_5s']:.0f}%")

def run_all():
    base = {sl: [(b[0], b[1]) for b in pred[sl]['blocks']] for sl in slugs}
    print(line('baseline mb-v3', score(base, '')[0]))
    for cmin, lmin in [(0.6, 2.5), (0.7, 2.5), (0.7, 4.0)]:
        G = {sl: good(runs[sl]['runs'], cmin, lmin) for sl in slugs}
        for W in (3, 5, 10, 20, 40, 90):
            ob = {sl: oracle_blocks(base[sl], G[sl], W, gtr[sl]) for sl in slugs}
            print(line(f'ORACLE c>={cmin} len>={lmin} W={W}', score(ob, '')[0]))
        for mode in ('typed', 'nearest'):
            for W in (3, 5, 10, 20):
                sb = {sl: snap_blocks(base[sl], G[sl], W, mode) for sl in slugs}
                print(line(f'{mode} c>={cmin} len>={lmin} W={W}', score(sb, '')[0]))
    # chance: prevalence of anchors within 5 s of interior GT edges, real vs shifted
    for cmin in (0.6, 0.7):
        def prev(shift):
            hit = n = 0
            for sl in slugs:
                d = runs[sl]['dur']; A = [((z + shift(d)) % d) for x in good(runs[sl]['runs'], cmin) for z in (x['s'], x['e'])]
                for a, b in gtr[sl]:
                    for g in (a, b):
                        if g < 1 or g > d - 1: continue
                        n += 1; hit += any(abs(g - z) <= 5 for z in A)
            return hit, n
        h, n = prev(lambda d: 0)
        rnd = [prev(lambda d: random.uniform(30, d - 30))[0] for _ in range(200)]
        print(f'prevalence c>={cmin}: {h}/{n} interior GT edges have anchor within 5 s; chance {np.mean(rnd):.1f}/{n}')
run_all()
