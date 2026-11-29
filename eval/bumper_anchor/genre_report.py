import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from _paths import *  # noqa
import run_pipeline as rp
LIBMAP = sys.argv[1]; sys.argv = sys.argv[:1]
exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'snap_sim.py')).read().replace("\nrun_all()\n", "\n").replace("if __name__ == '__main__':", "if False:"))
os.environ['PAD_BUMPER_LIBRARY_MAP'] = LIBMAP
rp.log = lambda *a, **k: None
base = {sl: [(b[0], b[1]) for b in pred[sl]['blocks']] for sl in slugs}
sb = {sl: [tuple(b[:2]) for b in rp._bumper_straddle_snap(base[sl], rp._bumper_runs(gtj[sl]['audio']))] for sl in slugs}
json.dump(sb, open(BUMPER + '/snapped_' + os.path.basename(LIBMAP), 'w'))
# artifact edges (same-fill ad copy between pred and GT edge, checked by transcript): exclude for "real error" view
ART = {('today_explained-elon-takes-the-l', 's', 1665.4), ('the-athletic-football-show-josh-allen-carson-wentz-wear-down-vikings-defense-bil', 's', 1953.5),
       ('the-athletic-football-show-josh-allen-carson-wentz-wear-down-vikings-defense-bil', 's', 19.7),
       ('science-vs-protein-maxxing-is-it-actually-bad-for-us', 's', 1006.0), ('science-vs-protein-maxxing-is-it-actually-bad-for-us', 'e', 1083.0)}
def edges(pb):
    rows = []
    for sl in slugs:
        r = score_episode(pb[sl], gtr[sl])
        for m in r['edges']['edges'] if 'edges' in r and isinstance(r['edges'], dict) and 'edges' in r['edges'] else r.get('edge_list', []):
            g = m['gt']
            rows.append((sl, gtj[sl]['genre'], g, m['start_err'], m['end_err']))
    return rows
B, S = edges(base), edges(sb)
def stats(rows, excl=False):
    xs = []; xe = []
    for sl, gen, g, se, ee in rows:
        if not (excl and (sl, 's', round(g[0], 1)) in ART): xs.append(se)
        if not (excl and (sl, 'e', round(g[1], 1)) in ART): xe.append(ee)
    a = [abs(v) for v in xs + xe]
    import statistics as st
    return f"n_s {len(xs)} n_e {len(xe)} signed start {st.mean(xs):+.2f} |s| {st.mean(map(abs, xs)):.2f} |e| {st.mean(map(abs, xe)):.2f} median|all| {st.median(a):.2f} <=2s {100*sum(v<=2 for v in a)/len(a):.0f}%"
print('ALL   base :', stats(B)); print('ALL   snap :', stats(S))
print('NO-ART base:', stats(B, True)); print('NO-ART snap:', stats(S, True))
for gen in sorted({r[1] for r in B}):
    print(f'{gen:11s} base: {stats([r for r in B if r[1]==gen])}\n{"":11s} snap: {stats([r for r in S if r[1]==gen])}')
print('\nchanged edges:')
for b, s in zip(B, S):
    if (b[3], b[4]) != (s[3], s[4]): print(f'  {b[0][:30]:30s} GT {b[2][0]:.1f}-{b[2][1]:.1f} start {b[3]:+.2f}->{s[3]:+.2f} end {b[4]:+.2f}->{s[4]:+.2f}')
