"""Exp 24 scoring: SB all-24 / stable-5 (sb_score), owner (owner_score2), shared-label rescore,
moved-edge diagnostic, paired episode bootstrap CIs. usage: score24.py BASE VAR [VAR...]"""
import sys, json, os, numpy as np
sys.path.insert(0, '/workspace/sb25'); import sb_score as S
sys.path.insert(0, '/workspace/pad-novelty/eval/owner_ab'); import owner_score2 as OS
STABLE = set(json.load(open('/workspace/sb25/stable.json')))
base, vars_ = sys.argv[1], sys.argv[2:]
def edges(det):
    out = {}
    for i, d in det.items():
        for li, bi, s, e in d['matched']: out[(i, li, 's')] = s; out[(i, li, 'e')] = e
    return out
def stats(errs):
    a = np.abs(np.array(errs)) if len(errs) else np.array([np.nan])
    return float(np.median(a)), float(np.mean(a <= 1) * 100)
def boot(bdet, vdet, eps, B=2000, seed=0):
    rng = np.random.default_rng(seed); eps = sorted(eps); dm, dw = [], []
    def errs(det, ss):
        x = []
        for i in ss:
            for li, bi, s, e in det[i]['matched']: x += [s, e]
        return x
    for _ in range(B):
        ss = rng.choice(eps, len(eps), replace=True)
        mb, wb = stats(errs(bdet, ss)); mv, wv = stats(errs(vdet, ss)); dm.append(mv - mb); dw.append(wv - wb)
    q = lambda x: (round(float(np.percentile(x, 2.5)), 2), round(float(np.percentile(x, 97.5)), 2))
    return q(dm), q(dw)
def moved(bdet, vdet):
    be, ve = edges(bdet), edges(vdet); n = c = f = lost = gained = 0
    for k in set(be) & set(ve):
        if abs(be[k] - ve[k]) > 0.05:
            n += 1
            if abs(ve[k]) < abs(be[k]): c += 1
            else: f += 1
            if abs(be[k]) <= 1 < abs(ve[k]): lost += 1
            if abs(ve[k]) <= 1 < abs(be[k]): gained += 1
    return dict(moved=n, closer=c, farther=f, lost_w1=lost, gained_w1=gained)
def shared(bdet, vdet):
    be, ve = edges(bdet), edges(vdet); ks = sorted(set(be) & set(ve))
    f = lambda e: (round(float(np.median(np.abs(e))), 2), round(float(np.mean(np.abs(e) <= 1) * 100), 1))
    return len(ks) // 2, f([be[k] for k in ks]), f([ve[k] for k in ks])
rows = []
for setname, eps in (('SB all-24', None), ('stable-5', STABLE)):
    rb, bdet = S.run(base, eps)
    rows.append(f'\n### {setname}\n| config | found | FP | median | <=1s | <=2s | p90 | signed s/e |\n|---|---|---|---|---|---|---|---|')
    rows.append(f"| {base} | {rb['matched']}/{rb['labels']} | {rb['fp']} | {rb['median']} | {rb['w1']}% | {rb['w2']}% | {rb['p90']} | {rb['signed_start']:+}/{rb['signed_end']:+} |")
    extra = []
    for v in vars_:
        rv, vdet = S.run(v, eps)
        if len(vdet) != len(bdet): extra.append(f'- {v}: only {len(vdet)}/{len(bdet)} episodes done'); continue
        rows.append(f"| {v} | {rv['matched']}/{rv['labels']} | {rv['fp']} | {rv['median']} | {rv['w1']}% | {rv['w2']}% | {rv['p90']} | {rv['signed_start']:+}/{rv['signed_end']:+} |")
        cm, cw = boot(bdet, vdet, list(vdet))
        n, sb, sv = shared(bdet, vdet)
        extra.append(f"- {v}: moved-edge {moved(bdet, vdet)}; shared-label rescore ({n} labels) median/<=1s {sb} -> {sv}; "
                     f"bootstrap 95% CI (episodes) d_median {cm}, d_within1s {cw} pp")
    rows += extra
rows.append('\n### owner truth (17 ads)\n| config | found | FP | median | <=1s | <=2s | p90 | signed s/e |\n|---|---|---|---|---|---|---|---|')
for v in [base] + vars_:
    lab = 'pr14_main' if v == base else v
    if not os.path.exists(OS.O + f'ab_{lab}.json'): rows.append(f'| {lab} | (not run) |'); continue
    r = OS.score(lab)
    rows.append(f"| {lab} | {r['recall']} | {r['fp']} | {r['median']} | {r['w1']}% | {r['w2']}% | {r['p90']} | {r['s']:+.2f}/{r['e']:+.2f} |")
print('\n'.join(rows))

# ---- Exp 25 additions: per-show SB breakdown, owner by kind, owner moved-edge ----
rows = ['\n### SB all-24 per show (found/labels, FP, median, <=1s)']
_, bdet = S.run(base); shows = sorted({i.split('-')[0] for i in bdet})
hdr = '| show | ' + ' | '.join([base] + vars_) + ' |'; rows += [hdr, '|' + '---|' * (len(vars_) + 2)]
dets = {v: S.run(v)[1] for v in [base] + vars_}
for sh in shows:
    cells = []
    for v in [base] + vars_:
        d = {i: x for i, x in dets[v].items() if i.startswith(sh)}
        n = sum(len(x['labs']) for x in d.values()); m = sum(len(x['matched']) for x in d.values()); fp = sum(len(x['fp']) for x in d.values())
        e = [abs(z) for x in d.values() for _, _, s, ee in x['matched'] for z in (s, ee)]
        cells.append(f"{m}/{n}, {fp}, {np.median(e) if e else float('nan'):.1f}, {100*np.mean(np.array(e)<=1) if e else 0:.0f}%")
    rows.append(f'| {sh} | ' + ' | '.join(cells) + ' |')
rows.append('\n### owner by kind (recall, median, <=1s)')
for kinds, name in ((("dynamic",), 'inserted 7'), (("host_read",), 'host-read 10')):
    rows.append(f'- {name}: ' + '; '.join(f"{v if v != base else 'pr14_main'} {OS.score(v if v != base else 'pr14_main', kinds)['recall']} {OS.score(v if v != base else 'pr14_main', kinds)['median']} {OS.score(v if v != base else 'pr14_main', kinds)['w1']}%"
                                          for v in [base] + vars_ if os.path.exists(OS.O + f"ab_{v if v != base else 'pr14_main'}.json")))
def own_edges(lab):
    ab = json.load(open(OS.O + f'ab_{lab}.json')); out = {}
    for n in ('286', '287'):
        bl = [(b[0], b[1]) for b in ab['u' + n]]
        for g in OS.truth(n):
            c = [b for b in bl if min(b[1], g[1]) - max(b[0], g[0]) >= 0.5 * (g[1] - g[0])]
            if c:
                b = min(c, key=lambda b: abs(b[0] - g[0]) + abs(b[1] - g[1]))
                out[(n, g[0], 's', g[3])] = b[0] - g[0]; out[(n, g[0], 'e', g[3])] = b[1] - g[1]
    return out
be = own_edges('pr14_main')
for v in vars_:
    if not os.path.exists(OS.O + f'ab_{v}.json'): continue
    ve = own_edges(v); mv = [(k, be[k], ve[k]) for k in sorted(set(be) & set(ve)) if abs(be[k] - ve[k]) > 0.05]
    rows.append(f'- owner {v}: moved {len(mv)}; ' + '; '.join(f"u{k[0]} {k[3]} {k[2]}@{k[1]:.1f}: {a:+.2f}->{b:+.2f}" for k, a, b in mv))
print('\n'.join(rows))
