exec(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'snap_sim.py')).read().replace("\nrun_all()\n", "\n"))
import itertools
def straddle_snap(blocks, rs, W, ext=True, trim=True, min_in=0.5):
    out = []
    for s, e in blocks:
        ns, ne = s, e
        for x in rs:
            L = x['e'] - x['s']
            for edge in ('s', 'e'):
                p = s if edge == 's' else e
                if not (x['s'] < p < x['e']): continue
                fin = (x['e'] - p) / L if edge == 's' else (p - x['s']) / L
                if fin >= min_in and ext:      # mostly inside -> ad copy -> cover it
                    if edge == 's' and p - x['s'] <= W: ns = min(ns, x['s'])
                    if edge == 'e' and x['e'] - p <= W: ne = max(ne, x['e'])
                elif fin < min_in and trim:    # mostly outside -> show bumper -> exclude
                    if edge == 's' and x['e'] - p <= W: ns = max(ns, x['e'])
                    if edge == 'e' and p - x['s'] <= W: ne = min(ne, x['s'])
        if ne - ns < 10: ns, ne = s, e
        out.append((ns, ne))
    return out
base = {sl: [(b[0], b[1]) for b in pred[sl]['blocks']] for sl in slugs}
print(line('baseline', score(base, '')[0]))
for cmin, lmin, W, ext, trim in itertools.product((0.6, 0.7), (2.5,), (5, 10, 20, 40), (True, False), (True, False)):
    if not (ext or trim): continue
    G = {sl: good(runs[sl]['runs'], cmin, lmin) for sl in slugs}
    sb = {sl: straddle_snap(base[sl], G[sl], W, ext, trim) for sl in slugs}
    nch = sum(a != b for sl in slugs for a, b in zip(base[sl], sb[sl]))
    print(line(f'c{cmin} W{W} ext{int(ext)} trim{int(trim)} ch{nch}', score(sb, '')[0]))
