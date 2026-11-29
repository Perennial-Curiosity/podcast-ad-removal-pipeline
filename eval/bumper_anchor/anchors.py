"""Repeat-run anchors per DAI episode: within-episode + cross-episode (siblings)."""
import json, os, sys, numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import repeats as R
H = os.path.dirname(os.path.abspath(__file__))
D = '/workspace/podcast-ad-removal-pipeline/eval_work/real_audio_gt/dai'
gt = json.load(open(D + '/gt/gt.json'))
sibs = json.load(open(H + '/sibs/sibs.json'))
os.makedirs(H + '/cache', exist_ok=True)

def episode_runs(slug, use_within=True, use_cross=True, nsib=2):
    import time
    c0 = time.process_time()
    Fq = R.feat_cached(gt[slug]['audio'], f'{H}/cache/{slug}_A_F.npz')
    out = []
    if use_within:
        t, r, arg = R.repeat_score(Fq)
        out += R.refine_runs(Fq, Fq, [dict(x, src='self') for x in R.diag_runs(t, r, arg)], same=True)
    if use_cross:
        for k, s in enumerate(sibs.get(slug, {}).get('sibs', [])[:nsib]):
            Fc = R.feat_cached(s['path'], f'{H}/cache/{slug}_sib{k}_F.npz')
            t, r, arg = R.cross_score(Fq, Fc)
            out += R.refine_runs(Fq, Fc, [dict(x, src=f'sib{k}') for x in R.diag_runs(t, r, arg)])
    return out, time.process_time() - c0, len(Fq) * R.HOP

if __name__ == '__main__':
    allr = {}
    for slug, g in gt.items():
        if slug not in sibs or not g.get('ads'): continue
        runs, cpu, dur = episode_runs(slug)
        allr[slug] = dict(runs=runs, cpu=cpu, dur=dur)
        print(f"\n## {slug} ({g['genre']}) dur {dur:.0f}s cpu {cpu:.1f}s runs {len(runs)}", flush=True)
        for a, b, _ in g['ads']:
            print(f"  GT {a:.1f}-{b:.1f}")
            for x in sorted(runs, key=lambda x: x['s']):
                if (x['e'] > a - 30 and x['s'] < a + 30) or (x['e'] > b - 30 and x['s'] < b + 30):
                    print(f"     {x['src']:5s} {x['s']:.1f}-{x['e']:.1f} r={x['r']:.2f} lag={x['lag']:+.1f} n={x['n']} c={x['c']:.2f}")
    json.dump(allr, open(H + '/runs_dai_v2.json', 'w'))
