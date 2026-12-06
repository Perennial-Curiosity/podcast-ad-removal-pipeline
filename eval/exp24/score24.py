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
