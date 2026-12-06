"""Offline harness for the learned edge picker (pipeline/edge_ranker.py).

Spec (JSON) = one label set:
  {"name": "...", "episodes": [{"id", "show", "audio", "transcript",
     "blocks": <pipeline output .json path or [[s, e, label], ...]>,
     "truth": [[s, e], ...], "slots": [[s, e], ...] (optional)}]}
Split config (JSON) = what may never be trained or tuned on:
  {"heldout": ["<episode id>", "show:<show>", ...], "never_train": [...]}
Owner truth Unsubscribe 286/287 is never trainable whatever the config says.
"""
import hashlib
import json
import math
import os
import pickle
import re
import sys

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "pipeline"))
import edge_ranker as E  # noqa: E402

# Owner truth (Unsubscribe 286 / 287): eval-only, forever.
NEVER_TRAIN_RE = re.compile(r"(^|[^0-9])(286|287)([^0-9]|$)")
NEVER_TRAIN_HINT = re.compile(r"(unsub|^u\d|owner)", re.I)
DEFAULT_TOL = 0.5


class HeldOutLeak(RuntimeError):
    """A held-out / never-train episode reached training or tuning."""


# ---------------------------------------------------------------- specs
def load_truth_any(path):
    """generic {ep: {ads: [[s, e, ...]]}}, owner_mapped {ep: [{mapped: [s, e]}]},
    or a marking-helper export {generic: ..., mapped: ...} -> {ep: [(s, e)]}."""
    d = json.load(open(path))
    if isinstance(d, dict) and "generic" in d and isinstance(d["generic"], dict):
        d = d["generic"]
    out = {}
    for k, v in d.items():
        if k == "meta":
            continue
        if isinstance(v, dict) and "ads" in v:
            out[k] = sorted((float(a[0]), float(a[1])) for a in v["ads"])
        elif isinstance(v, list):
            out[k] = sorted((float(a["mapped"][0]), float(a["mapped"][1])) for a in v
                            if a.get("kind", "dynamic") in ("dynamic", "host_read") and a.get("mapped"))
    return out


def make_spec(truth_path, manifest_path, name=None):
    truth = load_truth_any(truth_path)
    man = json.load(open(manifest_path))
    eps = []
    for k, m in man.items():
        if k not in truth:
            continue
        eps.append(dict(id=k, show=m["show"], audio=m["audio"], transcript=m["transcript"],
                        blocks=m["blocks"], truth=[list(t) for t in truth[k]], slots=m.get("slots")))
    return dict(name=name or os.path.basename(truth_path), episodes=eps)


def make_sb_spec(sb_root="/workspace/sb25", baseline="pr14_main",
                 labels="/workspace/owner_gt/parsed/sponsorblock_25ep_107labels.json"):
    L = json.load(open(labels))
    meta = json.load(open(os.path.join(sb_root, "harness", "episodes.json")))
    eps = []
    for x in L["episodes"]:
        i = x["episode_id"]
        b = os.path.join(sb_root, "out", baseline, i + ".json")
        tr = os.path.join(sb_root, "ep", i, "transcript.json")
        if not (os.path.exists(b) and os.path.exists(tr)):
            continue
        eps.append(dict(id=i, show=meta[i]["show"], audio=os.path.join(sb_root, "ep", i, "original.mp3"),
                        transcript=tr, blocks=b, truth=[[a["start"], a["end"]] for a in x["ads"]]))
    return dict(name=f"sb-{baseline}", episodes=eps)


def load_blocks(ep):
    b = ep["blocks"]
    if isinstance(b, str):
        b = json.load(open(b))["blocks"]
    return sorted((float(x[0]), float(x[1]), x[2] if len(x) > 2 else "") for x in b)


# ---------------------------------------------------------------- split
def load_split(path):
    if not path:
        return {"heldout": [], "never_train": []}
    s = json.load(open(path))
    s.setdefault("heldout", [])
    s.setdefault("never_train", [])
    return s


def _listed(ep, items):
    return ep["id"] in items or f"show:{ep['show']}" in items


def is_owner_truth(ep):
    """Unsubscribe 286 / 287 owner truth, by id or by audio file name."""
    if isinstance(ep, str):
        ep = {"id": ep}
    for k in (ep.get("id", ""), os.path.basename(str(ep.get("audio", "")))):
        if NEVER_TRAIN_RE.search(k) and NEVER_TRAIN_HINT.search(k):
            return True
    return False


def is_heldout(ep, split):
    return _listed(ep, split["heldout"])


def trainable(ep, split):
    return not (is_owner_truth(ep) or _listed(ep, split["heldout"]) or _listed(ep, split["never_train"]))


def assert_trainable(eps, split, what="training"):
    bad = [e["id"] for e in eps if not trainable(e, split)]
    if bad:
        raise HeldOutLeak(f"held-out / never-train episodes in {what}: {bad}")


def split_sha(split):
    return hashlib.sha256(json.dumps(split, sort_keys=True).encode()).hexdigest()[:12]


# ---------------------------------------------------------------- scoring (SB rules)
def _ov(a, b, c, d):
    return max(0.0, min(b, d) - max(a, c))


def match(blocks, truth):
    """SponsorBlock harness rules: overlap >= 50 % of the label, greedy by
    overlap, one-to-one. Returns [(li, bi, start_err, end_err)], missed, fp."""
    pairs = sorted(((_ov(l[0], l[1], b[0], b[1]), li, bi) for li, l in enumerate(truth)
                    for bi, b in enumerate(blocks) if _ov(l[0], l[1], b[0], b[1]) > 0), reverse=True)
    ul, ub, m = set(), set(), []
    for o, li, bi in pairs:
        if li in ul or bi in ub:
            continue
        l = truth[li]
        if o >= 0.5 * (l[1] - l[0]):
            ul.add(li)
            ub.add(bi)
            m.append((li, bi, blocks[bi][0] - l[0], blocks[bi][1] - l[1]))
    return m, [i for i in range(len(truth)) if i not in ul], [i for i in range(len(blocks)) if i not in ub]


def _p90(x):
    x = sorted(x)
    k = 0.9 * (len(x) - 1)
    f = int(k)
    c = min(f + 1, len(x) - 1)
    return x[f] + (x[c] - x[f]) * (k - f)


def metrics(per_ep):
    """per_ep: {id: (blocks, truth)} -> the usual A/B numbers."""
    n = m = fp = 0
    errs = []
    for blocks, truth in per_ep.values():
        mm, _, f = match(blocks, truth)
        n += len(truth)
        m += len(mm)
        fp += len(f)
        for _, _, s, e in mm:
            errs += [s, e]
    a = [abs(v) for v in errs]
    return dict(labels=n, found=m, recall=round(m / n, 3) if n else None, fp=fp,
                median=round(float(np.median(a)), 2) if a else None,
                w1=round(100 * sum(v <= 1 for v in a) / len(a), 1) if a else None,
                w2=round(100 * sum(v <= 2 for v in a) / len(a), 1) if a else None,
                p90=round(_p90(a), 1) if a else None)


def _edge_errs(blocks, truth):
    out = {}
    for li, bi, s, e in match(blocks, truth)[0]:
        out[(li, "s")] = s
        out[(li, "e")] = e
    return out


def moved_edges(base, new):
    """base/new: {id: (blocks, truth)}; label edges matched on both sides."""
    r = dict(moved=0, closer=0, farther=0, lost_w1=0, gained_w1=0)
    for i in base:
        be, ve = _edge_errs(*base[i]), _edge_errs(*new[i])
        for k in set(be) & set(ve):
            if abs(be[k] - ve[k]) > 0.05:
                r["moved"] += 1
                r["closer" if abs(ve[k]) < abs(be[k]) else "farther"] += 1
                r["lost_w1"] += abs(be[k]) <= 1 < abs(ve[k])
                r["gained_w1"] += abs(ve[k]) <= 1 < abs(be[k])
    return r


def bootstrap(base, new, B=2000, seed=0):
    """Paired episode bootstrap 95 % CIs of new-minus-base median |err| and
    within-1 s share (pp)."""
    rng = np.random.default_rng(seed)
    ids = sorted(base)
    def st(d, ss):
        e = []
        for i in ss:
            e += [abs(v) for v in _edge_errs(*d[i]).values()]
        return (float(np.median(e)), 100 * float(np.mean(np.array(e) <= 1))) if e else (np.nan, np.nan)
    dm, dw = [], []
    for _ in range(B):
        ss = rng.choice(ids, len(ids), replace=True)
        mb, wb = st(base, ss)
        mv, wv = st(new, ss)
        dm.append(mv - mb)
        dw.append(wv - wb)
    q = lambda x: (round(float(np.nanpercentile(x, 2.5)), 2), round(float(np.nanpercentile(x, 97.5)), 2))
    return dict(d_median=q(dm), d_w1_pp=q(dw))


def ab_verdict(b, v):
    """The project's A/B rule (informational)."""
    ok = (v["median"] < b["median"] and v["w1"] >= b["w1"] and v["recall"] >= b["recall"] - 0.02
          and v["fp"] <= b["fp"] * 1.10 + 1e-9)
    return "PASS" if ok else "FAIL"


# ---------------------------------------------------------------- feature cache
def _cache_key(ep, blocks):
    h = hashlib.sha256(json.dumps([E.VERSION, ep["id"], ep["audio"], blocks, ep.get("slots")],
                                  sort_keys=True).encode()).hexdigest()[:16]
    return f"{re.sub(r'[^A-Za-z0-9_.-]', '_', ep['id'])[:60]}__{h}.pkl"


def build_episode(ep, cache_dir, sem_model_dir=None, use_vad=True):
    """Candidates + features (semantic columns blank) + sentence embeddings,
    cached on disk keyed by code version, audio path, blocks and slots."""
    blocks = load_blocks(ep)
    os.makedirs(cache_dir, exist_ok=True)
    p = os.path.join(cache_dir, _cache_key(ep, blocks))
    t = None
    if os.path.exists(p):
        with open(p, "rb") as f:
            rec = pickle.load(f)
        if rec["emb"] is not None or not sem_model_dir:
            return rec
        # cached without sentence embeddings and they are wanted now: add them, keep the tables
        t = json.load(open(ep["transcript"]))
        sents = E.sentences([tuple(w[:3]) for w in t["words"]])
        rec["sents"] = [(a, b) for a, b, _ in sents]
        rec["emb"] = E.sem_embed([x[2] for x in sents], sem_model_dir)
        with open(p + ".tmp", "wb") as f:
            pickle.dump(rec, f)
        os.replace(p + ".tmp", p)
        return rec
    t = json.load(open(ep["transcript"]))
    words = [tuple(w[:3]) for w in t["words"]]
    dur = float(t.get("duration") or (words[-1][1] if words else 0.0))
    x = E.Episode(words, dur, restarts=E.episode_restarts(ep["audio"]), slots=ep.get("slots"))
    sents, emb = [], None
    if sem_model_dir:
        sents = E.sentences(x.words)
        emb = E.sem_embed([s[2] for s in sents], sem_model_dir)
    tables = E.episode_tables(x, blocks, ep["audio"], use_vad=use_vad)
    rec = dict(id=ep["id"], blocks=blocks, duration=dur, tables=tables,
               sents=[(a, b) for a, b, _ in sents], emb=emb, restarts=x.restarts)
    with open(p + ".tmp", "wb") as f:
        pickle.dump(rec, f)
    os.replace(p + ".tmp", p)
    return rec


def set_head(rec, head):
    """Fill the semantic columns of rec's tables for one head (or blank)."""
    x = E.Episode([], rec["duration"])
    if head is not None and rec["emb"] is not None:
        x.set_sentences([(a, b, "") for a, b in rec["sents"]], rec["emb"])
        x.set_head(head)
    E.refresh_sem(x, rec["tables"])


def label_tables(rec, truth, tol=DEFAULT_TOL):
    """Per table: truth edge time for edges of blocks matched to a label
    (SB rules), else None; y per candidate = |c - truth| <= tol."""
    m, _, _ = match(rec["blocks"], truth)
    tt = {}
    for li, bi, _, _ in m:
        tt[(bi, "start")] = truth[li][0]
        tt[(bi, "end")] = truth[li][1]
    out = []
    for tb in rec["tables"]:
        g = tt.get((tb["block"], tb["side"]))
        y = None if g is None else (np.abs(np.asarray(tb["cands"]) - g) <= tol).astype(int)
        out.append((g, y))
    return out


# ---------------------------------------------------------------- models
def fit(X, y, kind="logreg", seed=0):
    if kind == "logreg":
        from sklearn.linear_model import LogisticRegression
        mu = X.mean(0)
        sd = X.std(0)
        sd[sd < 1e-6] = 1.0
        m = LogisticRegression(C=1.0, max_iter=5000, class_weight="balanced")
        m.fit((X - mu) / sd, y)
        return dict(kind="logreg", mean=mu.tolist(), std=sd.tolist(),
                    coef=m.coef_[0].tolist(), intercept=float(m.intercept_[0]))
    if kind == "gbt":
        from sklearn.ensemble import GradientBoostingClassifier
        m = GradientBoostingClassifier(n_estimators=100, max_depth=3, learning_rate=0.1,
                                       subsample=1.0, random_state=seed)
        m.fit(X, y)
        prior = float(np.clip(y.mean(), 1e-6, 1 - 1e-6))
        trees = []
        for est in m.estimators_[:, 0]:
            t = est.tree_
            trees.append(dict(f=t.feature.tolist(), t=t.threshold.tolist(), l=t.children_left.tolist(),
                              r=t.children_right.tolist(), v=t.value[:, 0, 0].tolist()))
        return dict(kind="gbt", init=math.log(prior / (1 - prior)), lr=0.1, trees=trees)
    raise ValueError(kind)


def stack(recs, labels, idx):
    X, Y = [], []
    for k in idx:
        for tb, (g, y) in zip(recs[k]["tables"], labels[k]):
            if y is not None:
                X.append(tb["X"])
                Y.append(y)
    if not X:
        return np.zeros((0, len(E.FEATURES))), np.zeros(0, int)
    return np.vstack(X).astype(np.float64), np.concatenate(Y)


def apply_model(model, rec, min_len=15.0, max_len=720.0):
    choices = [E.decide(model, tb["X"])[0] for tb in rec["tables"]]
    blocks, moves = E.apply_choices(rec["blocks"], rec["tables"], choices, rec["duration"], min_len, max_len)
    return [tuple(b) for b in blocks], moves


def requires_from(X, used_sem, slots):
    req = []
    if used_sem:
        req.append("sem")
    if len(X) and X[:, E.FI["vad_avail"]].any():
        req.append("vad")
    if slots:
        req.append("slot")
    return req


def finalize(params, margin, tol, req, head, train_ids, split, extra=None):
    m = dict(version=E.VERSION, features=E.FEATURES, margin=float(margin), tol_s=tol,
             window_s=E.WINDOW_S, requires=req, **params)
    if head is not None:
        m["sem_head"] = dict(w=head["w"], b=head["b"], model=head.get("model"),
                             heldout_show=head.get("heldout_show"))
    m["train"] = dict(episodes=sorted(train_ids), split_sha=split_sha(split), **(extra or {}))
    return m


# ---------------------------------------------------------------- semantic head
def sem_sentence_labels(rec, truth):
    """Per sentence: y = midpoint inside a truth ad; keep = False for sentences inside
    unmatched (false-positive) baseline blocks, which are probably unlabelled real ads
    (same rule as Exp 24 train_heads.py)."""
    _, _, fp = match(rec["blocks"], truth)
    fpb = [rec["blocks"][k] for k in fp]
    y, keep = [], []
    for a, b in rec["sents"]:
        m = 0.5 * (a + b)
        yy = int(any(t[0] <= m <= t[1] for t in truth))
        y.append(yy)
        keep.append(bool(yy or not any(bb[0] <= m <= bb[1] for bb in fpb)))
    return np.array(y), np.array(keep)


def train_sem_head(recs, truths, shows, split, C=1.0, model_name=None):
    """One logistic head on [prev, cur, next] sentence embeddings over ALL given
    episodes (no per-show exclusion). Refuses held-out / never-train / owner episodes.
    tau = F1-maximising threshold from an inner leave-one-show-out on the same episodes.
    Returns (head dict, report dict)."""
    from sklearn.linear_model import LogisticRegression
    from sklearn.metrics import f1_score, roc_auc_score
    assert_trainable([dict(id=i, show=shows[i], audio=recs[i].get("audio", "")) for i in recs], split, "sem-head training")
    X, Y, G, I = [], [], [], []
    for i, r in recs.items():
        if r["emb"] is None or not len(r["emb"]):
            continue
        y, keep = sem_sentence_labels(r, truths[i])
        F = E.sem_features(r["emb"])
        X.append(F[keep]); Y.append(y[keep]); G += [shows[i]] * int(keep.sum()); I += [i] * int(keep.sum())
    X = np.vstack(X).astype(np.float32); Y = np.concatenate(Y); G = np.array(G)
    fit = lambda idx: LogisticRegression(C=C, max_iter=2000).fit(X[idx], Y[idx])
    ps = np.zeros(len(Y))
    for g in sorted(set(G)):
        tr, te = np.where(G != g)[0], np.where(G == g)[0]
        if len(set(Y[tr])) > 1:
            ps[te] = fit(tr).predict_proba(X[te])[:, 1]
    grid = np.arange(0.1, 0.91, 0.05)
    f1s = [f1_score(Y, ps >= t) for t in grid]
    tau = float(grid[int(np.argmax(f1s))])
    m = fit(np.arange(len(Y)))
    insample = float(roc_auc_score(Y, m.predict_proba(X)[:, 1]))
    head = dict(w=m.coef_[0].tolist(), b=float(m.intercept_[0]), tau=tau, model=model_name, heldout_show=None,
                C=C, n_train=int(len(Y)), trained_on=sorted(recs), shows=sorted(set(G)),
                note="all-data head: in-sample for every episode it was trained on")
    rep = dict(sentences=int(len(Y)), positives=int(Y.sum()), shows=len(set(G)),
               loso_auc=round(float(roc_auc_score(Y, ps)), 3), insample_auc=round(insample, 3), tau=tau,
               loso_f1=round(float(max(f1s)), 3))
    return head, rep
