#!/usr/bin/env python3
"""Learned edge picker: build features, cross-validate, train, evaluate.

  ranker.py sb-spec  --baseline pr14_main --out sb_spec.json
  ranker.py spec     --truth truth.json --manifest manifest.json --out spec.json
  ranker.py build    --spec S [--sem-model DIR] --cache DIR
  ranker.py cv       --spec S --cache DIR --scheme loso|loeo [--model logreg|gbt]
                     [--split split.json] [--sem-model DIR --sem-heads DIR]
                     [--margin 0.1|inner] [--out report.md]
  ranker.py train    --spec S [--spec S2 ...] --cache DIR --split split.json
                     [--model logreg|gbt] [--sem-model DIR --sem-head head.json]
                     [--margin 0.1|inner] --out model.json
  ranker.py train-sem-head --spec S [--spec S2 ...] --cache DIR --split split.json
                     --sem-model DIR --out head.json
  ranker.py evaluate --spec S --cache DIR --model model.json --split split.json
                     [--heldout-only] [--sem-model DIR] [--out report.md]

Held-out / never-train episodes (split config) and the owner truth
(Unsubscribe 286/287) can never enter training, CV or margin selection:
that is a hard error (HeldOutLeak), not a warning. See README.md.
"""
import argparse
import json
import os
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import harness as H  # noqa: E402
E = H.E

MARGIN_GRID = (0.0, 0.05, 0.1, 0.2, 0.3)


def load_spec(path):
    return json.load(open(path))


def build_all(eps, args):
    recs = {}
    for k, ep in enumerate(eps):
        t0 = time.time()
        recs[ep["id"]] = H.build_episode(ep, args.cache, sem_model_dir=args.sem_model,
                                         use_vad=not args.no_vad)
        print(f"  [{k + 1}/{len(eps)}] {ep['id'][:50]} {len(recs[ep['id']]['tables'])} edges "
              f"{time.time() - t0:.1f}s", file=sys.stderr, flush=True)
    return recs


def load_head(path):
    return json.load(open(path)) if path else None


def fold_head(args, show):
    """Semantic head that never saw the test show (Exp 24 per-show heads)."""
    if args.sem_model and getattr(args, "sem_head", None):
        h = json.load(open(args.sem_head))
        if h.get("heldout_show") is None:
            return h    # all-data head: IN-SAMPLE for every fold (reported as such)
    if not (args.sem_model and args.sem_heads):
        return None
    p = os.path.join(args.sem_heads, f"head_{show}.json")
    if not os.path.exists(p):
        raise H.HeldOutLeak(f"no semantic head excluding show {show!r} in {args.sem_heads}")
    h = json.load(open(p))
    if h.get("heldout_show") != show:
        raise H.HeldOutLeak(f"{p} was not trained without show {show!r}")
    return h


def choose_margin(recs, labels, ids, shows, kind, truths):
    """Inner leave-one-show-out on the TRAINING episodes only."""
    groups = sorted(set(shows[i] for i in ids))
    probs = {}
    for g in groups:
        tr = [i for i in ids if shows[i] != g]
        te = [i for i in ids if shows[i] == g]
        X, y = H.stack(recs, labels, tr)
        if len(set(y)) < 2:
            continue
        m = dict(H.fit(X, y, kind), version=E.VERSION, features=E.FEATURES, margin=0)
        for i in te:
            probs[i] = [E.predict(m, tb["X"]) for tb in recs[i]["tables"]]
    if not probs:
        return 0.1
    best = None
    for mg in MARGIN_GRID:
        per = {}
        for i, P in probs.items():
            ch = []
            for p in P:
                j = 1 + int(np.argmax(p[1:])) if len(p) > 1 else 0
                ch.append(j if len(p) > 1 and p[j] - p[0] >= mg else 0)
            b, _ = E.apply_choices(recs[i]["blocks"], recs[i]["tables"], ch, recs[i]["duration"])
            per[i] = (b, truths[i])
        r = H.metrics(per)
        key = (r["w1"] or 0, -(r["median"] or 1e9))
        if best is None or key > best[0]:
            best = (key, mg)
    return best[1]


def fold_model(recs, labels, train_ids, shows, truths, args, head, split):
    eps_tr = [dict(id=i, show=shows[i], audio=recs[i].get("audio", "")) for i in train_ids]
    H.assert_trainable(eps_tr, split, "training")
    X, y = H.stack(recs, labels, train_ids)
    if len(set(y)) < 2:
        return None, len(y)
    params = H.fit(X, y, args.model)
    margin = choose_margin(recs, labels, train_ids, shows, args.model, truths) \
        if args.margin == "inner" else float(args.margin)
    req = H.requires_from(X, head is not None, any(recs[i].get("slots") for i in train_ids))
    return H.finalize(params, margin, args.tol, req, head, train_ids, split,
                      extra=dict(kind=args.model, n_rows=int(len(y)), n_pos=int(y.sum()),
                                 shows=sorted(set(shows[i] for i in train_ids)))), len(y)


def report(title, base, new, extra_lines, plumbing):
    b, v = H.metrics(base), H.metrics(new)
    L = [f"## {title}", "",
         "| config | found | FP | median | <=1s | <=2s | p90 |", "|---|---|---|---|---|---|---|"]
    for name, r in (("baseline", b), ("edge ranker", v)):
        L.append(f"| {name} | {r['found']}/{r['labels']} | {r['fp']} | {r['median']} | {r['w1']}% | {r['w2']}% | {r['p90']} |")
    L.append("")
    L.append(f"- moved-edge diagnostic: {H.moved_edges(base, new)}")
    L.append(f"- paired episode bootstrap 95% CI: {H.bootstrap(base, new)}")
    verdict = H.ab_verdict(b, v)
    L.append(f"- A/B rule: {verdict}" + (" (PLUMBING CHECK ONLY - not a verdict)" if plumbing else ""))
    L += extra_lines
    return "\n".join(L), b, v


def cmd_cv(args):
    spec = load_spec(args.spec)
    split = H.load_split(args.split)
    eps = [e for e in spec["episodes"] if H.trainable(e, split)]
    dropped = [e["id"] for e in spec["episodes"] if not H.trainable(e, split)]
    if dropped:
        print(f"cv: excluding held-out / never-train episodes: {dropped}", file=sys.stderr)
    recs = build_all(eps, args)
    for e in eps:
        recs[e["id"]]["audio"] = e["audio"]
        recs[e["id"]]["slots"] = e.get("slots")
    tols = [float(x) for x in args.tol_sweep.split(",")] if args.tol_sweep else [args.tol]
    results = []
    for tol in tols:
        a = argparse.Namespace(**dict(vars(args), tol=tol))
        txt, b, v, new = run_cv(a, spec, eps, recs, split)
        print(txt)
        results.append((tol, b, v))
        if args.out:
            out = args.out if len(tols) == 1 else f"{args.out}.tol{tol}"
            open(out, "w").write(txt + "\n")
            json.dump(dict(base=b, ranker=v, tol=tol, blocks={i: new[i][0] for i in new}), open(out + ".json", "w"))
    if len(tols) > 1:
        L = ["", f"## {spec['name']} - label-tolerance sweep ({args.scheme.upper()}, margin {args.margin}, {args.model})", "",
             "| label tol | found | FP | median | <=1s | <=2s | p90 | A/B |", "|---|---|---|---|---|---|---|---|"]
        b = results[0][1]
        L.append(f"| baseline (main) | {b['found']}/{b['labels']} | {b['fp']} | {b['median']} | {b['w1']}% | {b['w2']}% | {b['p90']} | - |")
        for tol, b, v in results:
            L.append(f"| {tol}s | {v['found']}/{v['labels']} | {v['fp']} | {v['median']} | {v['w1']}% | {v['w2']}% | {v['p90']} | {H.ab_verdict(b, v)} |")
        print("\n".join(L))
        if args.out:
            open(args.out + ".sweep.md", "w").write("\n".join(L) + "\n")


def run_cv(args, spec, eps, recs, split):
    shows = {e["id"]: e["show"] for e in eps}
    truths = {e["id"]: [tuple(t) for t in e["truth"]] for e in eps}
    ids = [e["id"] for e in eps]
    folds = ([[i for i in ids if shows[i] == s] for s in sorted(set(shows.values()))]
             if args.scheme == "loso" else [[i] for i in ids])
    base, new, lines, coefs = {}, {}, [], []
    for te in folds:
        tr = [i for i in ids if i not in te]
        head = fold_head(args, shows[te[0]])
        for i in ids:
            H.set_head(recs[i], head)
        labels = {i: H.label_tables(recs[i], truths[i], args.tol) for i in ids}
        model, n = fold_model(recs, labels, tr, shows, truths, args, head, split)
        nm = 0
        for i in te:
            base[i] = (recs[i]["blocks"], truths[i])
            if model is None:
                new[i] = base[i]
                continue
            b, moves = H.apply_model(model, recs[i])
            new[i] = (b, truths[i])
            nm += len(moves)
        if model is not None and model["kind"] == "logreg":
            coefs.append(model["coef"])
        lines.append(f"  - fold {shows[te[0]] if args.scheme == 'loso' else te[0][:40]}: train rows {n}, "
                     f"margin {model['margin'] if model else '-'}, test edges moved {nm}")
    per_show = ["", "| show | baseline median / <=1s | ranker median / <=1s |", "|---|---|---|"]
    for s in sorted(set(shows.values())):
        bb = {i: base[i] for i in base if shows[i] == s}
        vv = {i: new[i] for i in new if shows[i] == s}
        rb, rv = H.metrics(bb), H.metrics(vv)
        per_show.append(f"| {s} | {rb['median']} / {rb['w1']}% | {rv['median']} / {rv['w1']}% |")
    sem_desc = ("ALL-DATA head (IN-SAMPLE: the head saw every fold's labels)" if args.sem_model and getattr(args, "sem_head", None)
                else "per-fold (never saw the test show)" if args.sem_heads and args.sem_model else "off")
    extra = ["", f"- scheme {args.scheme}, model {args.model}, margin {args.margin}, tol {args.tol}s, "
                 f"semantic heads {sem_desc}", "- folds:"] + lines + per_show
    if coefs:
        c = np.mean(coefs, 0)
        top = sorted(zip(E.FEATURES, c), key=lambda x: -abs(x[1]))[:10]
        extra.append("\n- mean standardized LR coefficients (top 10): " + ", ".join(f"{f} {w:+.2f}" for f, w in top))
    txt, b, v = report(f"{spec['name']} - {args.scheme.upper()} cross-validation, label tol {args.tol}s",
                       base, new, extra, args.plumbing)
    return txt, b, v, new


def cmd_train(args):
    split = H.load_split(args.split)
    eps = []
    for sp in args.spec:
        eps += load_spec(sp)["episodes"]
    H.assert_trainable(eps, split, "training")  # whole spec must be trainable: hard error
    recs = build_all(eps, args)
    head = load_head(args.sem_head) if args.sem_model else None
    shows = {e["id"]: e["show"] for e in eps}
    truths = {e["id"]: [tuple(t) for t in e["truth"]] for e in eps}
    for e in eps:
        recs[e["id"]]["audio"] = e["audio"]
        recs[e["id"]]["slots"] = e.get("slots")
        H.set_head(recs[e["id"]], head)
    labels = {i: H.label_tables(recs[i], truths[i], args.tol) for i in recs}
    model, n = fold_model(recs, labels, list(recs), shows, truths, args, head, split)
    if model is None:
        sys.exit("train: no positive and negative candidates to learn from")
    json.dump(model, open(args.out, "w"))
    print(f"wrote {args.out}: {model['kind']}, {n} rows, margin {model['margin']}, requires {model['requires']}, "
          f"{os.path.getsize(args.out)} bytes")


def cmd_train_sem_head(args):
    split = H.load_split(args.split)
    eps = []
    for sp in args.spec:
        eps += load_spec(sp)["episodes"]
    H.assert_trainable(eps, split, "sem-head training")  # hard error, never silently dropped
    if not args.sem_model:
        sys.exit("train-sem-head: --sem-model DIR is required")
    recs = build_all(eps, args)
    for e in eps:
        recs[e["id"]]["audio"] = e["audio"]
    shows = {e["id"]: e["show"] for e in eps}
    truths = {e["id"]: [tuple(t) for t in e["truth"]] for e in eps}
    head, rep = H.train_sem_head(recs, truths, shows, split, C=args.C,
                                 model_name=os.path.basename(args.sem_model.rstrip("/")))
    json.dump(head, open(args.out, "w"))
    print(f"wrote {args.out}: {rep}")


def cmd_evaluate(args):
    split = H.load_split(args.split)
    model = E.load_model(args.model)
    spec = load_spec(args.spec)
    eps = spec["episodes"]
    if args.heldout_only:
        eps = [e for e in eps if H.is_heldout(e, split)]
    leak = sorted(set(model["train"]["episodes"]) & {e["id"] for e in eps})
    if leak:
        raise H.HeldOutLeak(f"model was trained on evaluation episodes: {leak}")
    held_trained = [i for i in model["train"]["episodes"]
                    if not H.trainable(dict(id=i, show="", audio=""), split)]
    held_trained += [f"show:{s}" for s in model["train"].get("shows", [])
                     if f"show:{s}" in split["heldout"] + split["never_train"]]
    if held_trained:
        raise H.HeldOutLeak(f"model training set contains held-out / never-train ids: {held_trained}")
    recs = build_all(eps, args)
    base, new = {}, {}
    for e in eps:
        r = recs[e["id"]]
        H.set_head(r, model.get("sem_head"))
        base[e["id"]] = (r["blocks"], [tuple(t) for t in e["truth"]])
        b, _ = H.apply_model(model, r)
        new[e["id"]] = (b, base[e["id"]][1])
    txt, _, _ = report(f"{spec['name']} - evaluate {os.path.basename(args.model)}", base, new, [], False)
    print(txt)
    if args.out:
        open(args.out, "w").write(txt + "\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("sb-spec")
    a.add_argument("--sb-root", default="/workspace/sb25")
    a.add_argument("--baseline", default="pr14_main")
    a.add_argument("--labels", default="/workspace/owner_gt/parsed/sponsorblock_25ep_107labels.json")
    a.add_argument("--out", required=True)
    a = sub.add_parser("spec")
    a.add_argument("--truth", required=True)
    a.add_argument("--manifest", required=True)
    a.add_argument("--name")
    a.add_argument("--out", required=True)
    for name in ("build", "cv", "train", "evaluate", "train-sem-head"):
        a = sub.add_parser(name)
        a.add_argument("--spec", required=True, action="append" if name in ("train", "train-sem-head") else "store")
        a.add_argument("--cache", required=True)
        a.add_argument("--sem-model")
        a.add_argument("--no-vad", action="store_true")
        a.add_argument("--split")
        a.add_argument("--tol", type=float, default=H.DEFAULT_TOL)
        a.add_argument("--out")
        if name in ("cv", "train"):
            a.add_argument("--model", default="logreg", choices=("logreg", "gbt"))
            a.add_argument("--margin", default="0.1")
        if name == "cv":
            a.add_argument("--scheme", choices=("loso", "loeo"), default="loso")
            a.add_argument("--sem-heads")
            a.add_argument("--sem-head", help="single all-data head (in-sample for every fold)")
            a.add_argument("--tol-sweep", help="comma list of label tolerances, e.g. 0.25,0.5,1.0 (default off; --tol unchanged)")
            a.add_argument("--plumbing", action="store_true", help="label the verdict as plumbing check only")
        if name == "train-sem-head":
            a.add_argument("--C", type=float, default=1.0)
        if name == "train":
            a.add_argument("--sem-head")
        if name == "evaluate":
            a.add_argument("--model", required=True)
            a.add_argument("--heldout-only", action="store_true")
    args = ap.parse_args(argv)
    if args.cmd == "sb-spec":
        json.dump(H.make_sb_spec(args.sb_root, args.baseline, args.labels), open(args.out, "w"), indent=1)
    elif args.cmd == "spec":
        json.dump(H.make_spec(args.truth, args.manifest, args.name), open(args.out, "w"), indent=1)
    elif args.cmd == "build":
        build_all(load_spec(args.spec)["episodes"], args)
    elif args.cmd == "cv":
        cmd_cv(args)
    elif args.cmd == "train":
        cmd_train(args)
    elif args.cmd == "train-sem-head":
        cmd_train_sem_head(args)
    elif args.cmd == "evaluate":
        cmd_evaluate(args)


if __name__ == "__main__":
    main()
