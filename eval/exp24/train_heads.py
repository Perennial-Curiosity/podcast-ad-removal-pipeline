"""Exp 24: leave-one-show-out logistic heads for PAD_SEMANTIC_EDGE.
Train data = SponsorBlock all-24 sentences (y=1 if midpoint inside an SB label; sentences inside
unmatched main blocks are dropped as likely unlabeled inserted ads). Owner 286/287 never used.
tau per head = threshold maximizing sentence F1 in inner leave-one-show-out CV on the training shows.
usage: train_heads.py MODEL_DIR OUTDIR"""
import os, sys, json, importlib.util
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score, f1_score
sys.path.insert(0, '/workspace/sb25'); import sb_score as S
spec = importlib.util.spec_from_file_location('rps', '/workspace/wt-sem/pipeline/run_pipeline.py')
rp = importlib.util.module_from_spec(spec); sys.modules['rps'] = rp; spec.loader.exec_module(rp)
model, outdir = sys.argv[1], sys.argv[2]; os.makedirs(outdir, exist_ok=True)
C = float(os.environ.get('SEM_C', '1.0'))
E = json.load(open('/workspace/sb25/harness/episodes.json'))
_, det = S.run('pr14_main')
X, Y, G, EP = [], [], [], []
for x in S.L['episodes']:
    i = x['episode_id']
    if i not in det: continue
    d = det[i]; labs = d['labs']; fpb = [d['blocks'][k] for k in d['fp']]
    w = [tuple(v[:3]) for v in json.load(open(f'/workspace/sb25/ep/{i}/transcript.json'))['words']]
    se = rp._sem_sentences(w); F = rp._sem_features(rp._sem_embed([t for _, _, t in se], model))
    for k, (a, b, t) in enumerate(se):
        m = 0.5 * (a + b)
        y = int(any(l['start'] <= m <= l['end'] for l in labs))
        if not y and any(bb[0] <= m <= bb[1] for bb in fpb): continue
        X.append(F[k]); Y.append(y); G.append(E[i]['show']); EP.append(i)
X = np.array(X, np.float32); Y = np.array(Y); G = np.array(G)
shows = sorted(set(G)); print('sentences', len(Y), 'pos', int(Y.sum()), 'shows', shows, flush=True)
def fit(idx):
    m = LogisticRegression(C=C, max_iter=2000); m.fit(X[idx], Y[idx]); return m
def best_tau(idx):
    sh = sorted(set(G[idx])); ps = np.zeros(len(idx)); pos = {k: n for n, k in enumerate(idx)}
    for h in sh:
        tr = idx[G[idx] != h]; te = idx[G[idx] == h]
        if len(set(Y[tr])) < 2: continue
        ps[[pos[k] for k in te]] = fit(tr).predict_proba(X[te])[:, 1]
    grid = np.arange(0.1, 0.91, 0.05)
    f = [f1_score(Y[idx], ps >= t) for t in grid]
    return float(grid[int(np.argmax(f))]), float(max(f))
rep = {}
allp = np.zeros(len(Y))
for h in shows:
    tr = np.where(G != h)[0]; te = np.where(G == h)[0]
    m = fit(tr); tau, f1in = best_tau(tr); p = m.predict_proba(X[te])[:, 1]; allp[te] = p
    auc = roc_auc_score(Y[te], p) if len(set(Y[te])) > 1 else None
    json.dump(dict(w=m.coef_[0].tolist(), b=float(m.intercept_[0]), tau=tau, model=os.path.basename(model.rstrip('/')),
                   heldout_show=h, C=C, n_train=int(len(tr))), open(f'{outdir}/head_{h}.json', 'w'))
    rep[h] = dict(n=int(len(te)), pos=int(Y[te].sum()), auc=None if auc is None else round(auc, 3), tau=tau, inner_f1=round(f1in, 3),
                  heldout_f1=round(f1_score(Y[te], p >= tau), 3) if Y[te].sum() else None)
    print(h, rep[h], flush=True)
rep['_pooled_loso_auc'] = round(roc_auc_score(Y, allp), 3)
json.dump(rep, open(f'{outdir}/train_report.json', 'w'), indent=1); print(rep['_pooled_loso_auc'])
