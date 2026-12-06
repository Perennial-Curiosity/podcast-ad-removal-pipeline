"""Learned edge picker (PAD_EDGE_RANKER): module, models, harness, leak guards, hook."""
import json
import os
import shutil
import subprocess
import sys

import numpy as np
import pytest

ROOT = os.path.join(os.path.dirname(__file__), "..")
sys.path.insert(0, os.path.join(ROOT, "pipeline"))
sys.path.insert(0, os.path.join(ROOT, "eval", "edge_ranker"))
import edge_ranker as E  # noqa: E402
import harness as H  # noqa: E402
import ranker as R  # noqa: E402

HAS_FFMPEG = shutil.which("ffmpeg") is not None


def frame(mdb):
    flen = 144 * 128000 // 44100
    return bytes([0xFF, 0xFB, 0x90, 0x00, (mdb >> 1) & 0xFF, (mdb & 1) << 7]) + bytes(flen - 6)


def test_restart_detector_matches_pr17_algorithm(tmp_path):
    p = tmp_path / "a.mp3"
    p.write_bytes(b"".join(frame(0 if k in (0, 1000, 1005, 2000) else 200) for k in range(3000)))
    t, d = E.mp3_restart_times(str(p))
    fr = 1152 / 44100.0
    assert t == [round(1000 * fr, 3), round(2000 * fr, 3)] and d > 0
    junk = tmp_path / "x.bin"
    junk.write_bytes(bytes(range(256)) * 2000)
    assert E.episode_restarts(str(junk)) is None and E.episode_restarts(None) is None


def words_at(spec):
    """spec: [(t0, text)] with 0.3 s per word, 0.1 s apart."""
    out = []
    for t0, text in spec:
        for k, w in enumerate(text.split()):
            out.append((round(t0 + 0.4 * k, 2), round(t0 + 0.4 * k + 0.3, 2), " " + w))
    return out


W = words_at([(0, "hello there friends."), (5, "this show is sponsored by acme."), (12, "go to acme dot com."),
              (20, "and now back to the show."), (30, "more talk here and there")])


def test_candidates_keep_first_merged_and_oriented():
    ep = E.Episode(W, 60.0, restarts=[11.0], slots=[(4.7, 19.0)])
    c = E.candidates(ep, None, "start", 6.0)
    assert c[0] == (6.0, {"keep"})
    ts = [x[0] for x in c]
    assert ts == sorted(ts[:1]) + sorted(ts[1:]) and all(abs(a - b) > E.MERGE_S for a, b in zip(ts[1:], ts[2:]))
    # sentence break 1.1 -> 5.0: a start edge goes to the end of the pause (+ slot at 4.7 is separate)
    assert any(abs(t - 4.95) < 1e-6 and "sent" in ty for t, ty in c)
    assert any(abs(t - 4.7) < 1e-6 and "slot" in ty for t, ty in c)
    assert any(abs(t - 11.0) < 1e-6 and "mp3" in ty for t, ty in c)
    e = E.candidates(ep, None, "end", 19.0)
    assert any(abs(t - (12 + 0.4 * 4 + 0.3 + 0.05)) < 1e-6 and "sent" in ty for t, ty in e)  # pause start + 0.05


def test_feature_rows_shape_and_orientation():
    ep = E.Episode(W, 60.0, restarts=None)
    blocks = [(6.0, 19.0, "cta/brand:acme")]
    for side, t in (("start", 6.0), ("end", 19.0)):
        c = E.candidates(ep, None, side, t)
        X = E.feature_rows(ep, None, blocks, 0, side, t, c)
        assert X.shape == (len(c), len(E.FEATURES)) and X[0, E.FI["is_keep"]] == 1
        for r, (ct, _) in enumerate(c):
            grow = ct < t if side == "start" else ct > t
            assert (X[r, E.FI["off_out"]] > 0) == grow or ct == t
        assert X[0, E.FI["blk_nmeth"]] == 2 and X[0, E.FI["rst_avail"]] == 0 and X[0, E.FI["rst_dist"]] == 30


def test_semantic_columns_from_head():
    ep = E.Episode(W, 60.0)
    s = E.sentences(ep.words)
    emb = np.eye(len(s), 4, dtype=np.float32)
    ep.set_sentences(s, emb)
    head = {"w": [0.0] * 4 + [5.0, -5.0, -5.0, -5.0] + [0.0] * 4, "b": 0.0}   # only sentence 0 is "ad"
    ep.set_head(head)
    aft, bef = ep.sem_around(4.0)
    assert bef > 0.9 and aft < 0.1


def _toy_xy(n=400, seed=0):
    rng = np.random.default_rng(seed)
    X = rng.normal(size=(n, len(E.FEATURES)))
    y = (X[:, 3] + 0.5 * X[:, 10] + rng.normal(scale=0.5, size=n) > 0).astype(int)
    return X, y


def test_json_models_match_sklearn():
    from sklearn.ensemble import GradientBoostingClassifier
    from sklearn.linear_model import LogisticRegression
    X, y = _toy_xy()
    lr = dict(H.fit(X, y, "logreg"), version=E.VERSION, features=E.FEATURES)
    mu, sd = np.array(lr["mean"]), np.array(lr["std"])
    ref = LogisticRegression(C=1.0, max_iter=5000, class_weight="balanced").fit((X - mu) / sd, y)
    assert np.allclose(E.predict(lr, X), ref.predict_proba((X - mu) / sd)[:, 1], atol=1e-6)
    gb = dict(H.fit(X, y, "gbt"), version=E.VERSION, features=E.FEATURES)
    ref = GradientBoostingClassifier(n_estimators=100, max_depth=3, learning_rate=0.1, random_state=0).fit(X, y)
    assert np.allclose(E.predict(gb, X), ref.predict_proba(X)[:, 1], atol=1e-6)


def test_decide_margin_and_apply_constraints():
    m = {"kind": "logreg", "mean": [0.0], "std": [1.0], "coef": [1.0], "intercept": 0.0, "margin": 0.2}
    assert E.decide(m, np.array([[0.0], [0.5]]))[0] == 0      # 0.62 - 0.5 < 0.2
    assert E.decide(m, np.array([[0.0], [2.0]]))[0] == 1
    blocks = [(10.0, 70.0, "a"), (80.0, 140.0, "b")]
    tables = [dict(block=0, side="end", t=70.0, cands=[70.0, 85.0], types=[["keep"], ["sent"]]),
              dict(block=1, side="start", t=80.0, cands=[80.0, 75.0], types=[["keep"], ["gap"]]),
              dict(block=1, side="end", t=140.0, cands=[140.0, 138.0], types=[["keep"], ["cp"]])]
    out, moves = E.apply_choices(blocks, tables, [1, 1, 1], 200.0)
    assert out[0][1] == 70.0                 # would overlap block 1: kept
    assert out[1][0] == 75.0 and out[1][1] == 138.0 and len(moves) == 2


def test_scorer_and_ab_rule():
    truth = [(10.0, 70.0), (100.0, 160.0)]
    blocks = [(10.5, 68.0, ""), (300.0, 360.0, "")]
    r = H.metrics({"e": (blocks, truth)})
    assert (r["found"], r["fp"], r["median"], r["w1"]) == (1, 1, 1.25, 50.0)
    b = dict(median=5, w1=20, recall=0.7, fp=10)
    assert H.ab_verdict(b, dict(median=4, w1=20, recall=0.69, fp=11)) == "PASS"
    assert H.ab_verdict(b, dict(median=4, w1=19, recall=0.7, fp=10)) == "FAIL"


def test_truth_formats(tmp_path):
    g = tmp_path / "g.json"
    g.write_text(json.dumps({"meta": {}, "ep1": {"ads": [[50, 80, "x"], [10, 20, "y"]]}}))
    m = tmp_path / "m.json"
    m.write_text(json.dumps({"ep1": [{"label": "a", "kind": "dynamic", "owner": [1, 2], "mapped": [10, 20], "n_match": [0, 0]},
                                     {"label": "b", "kind": "cross_promo_unsure", "mapped": [30, 40]}]}))
    x = tmp_path / "x.json"
    x.write_text(json.dumps({"meta": {}, "generic": {"ep1": {"ads": [[1, 2, "z"]]}}, "mapped": {}}))
    assert H.load_truth_any(str(g)) == {"ep1": [(10.0, 20.0), (50.0, 80.0)]}
    assert H.load_truth_any(str(m)) == {"ep1": [(10.0, 20.0)]}
    assert H.load_truth_any(str(x)) == {"ep1": [(1.0, 2.0)]}


def test_heldout_and_owner_truth_are_hard_errors(tmp_path):
    split = {"heldout": ["ep-h", "show:newshow"], "never_train": ["ep-n"]}
    ok = dict(id="sb-1", show="huberman-lab", audio="a.mp3")
    assert H.trainable(ok, split)
    for bad in (dict(id="ep-h", show="x", audio=""), dict(id="z", show="newshow", audio=""),
                dict(id="ep-n", show="x", audio=""), dict(id="u286", show="unsubscribe", audio=""),
                dict(id="unsub-287", show="unsubscribe", audio=""), dict(id="q", show="s", audio="/o/u287.mp3")):
        with pytest.raises(H.HeldOutLeak):
            H.assert_trainable([ok, bad], split)
    assert H.trainable(dict(id="unsubscribe-ai-slop", show="unsubscribe", audio=""), split)  # Ep 266
    assert H.trainable(dict(id="security-now-sn-1286", show="security-now", audio=""), split)


def _synth_episode(tmp_path, k, show):
    """60 s tone with a 1 s silence at the true ad start (20 s) and end (45 s);
    the baseline block is off by +3 s / -2.5 s."""
    wav = tmp_path / f"e{k}.mp3"
    f = ("aevalsrc='0.3*sin(2*PI*(220+%d*40)*t)*(lt(t,19.5)+gt(t,20.5))*(lt(t,44.5)+gt(t,45.5))':s=16000:d=60" % k)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", f, "-ac", "1", "-b:a", "64k", str(wav)], check=True)
    words = []
    t = 0.5
    while t < 59:
        if not (19.3 < t < 20.7 or 44.3 < t < 45.7):
            words.append([round(t, 2), round(t + 0.3, 2), " word."])
        t += 0.4
    tr = tmp_path / f"t{k}.json"
    tr.write_text(json.dumps({"words": words, "duration": 60.0}))
    return dict(id=f"ep{k}", show=show, audio=str(wav), transcript=str(tr),
                blocks=[[23.0, 42.5, "cta:x"]], truth=[[20.5, 44.5]])


@pytest.mark.skipif(not HAS_FFMPEG, reason="needs ffmpeg")
def test_window_decode_is_sample_exact(tmp_path):
    ep = _synth_episode(tmp_path, 0, "s")
    full = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", ep["audio"], "-ac", "1", "-ar", "16000",
                                         "-f", "f32le", "-"], capture_output=True).stdout, np.float32)
    (t0, x), (t1, y) = E.decode_windows(ep["audio"], [(3.0, 5.0), (40.0, 41.5)])
    assert t0 == 3.0 and np.array_equal(x, full[48000:80000]) and np.array_equal(y, full[640000:664000])


@pytest.mark.skipif(not HAS_FFMPEG, reason="needs ffmpeg")
def test_cv_train_evaluate_end_to_end(tmp_path, capsys):
    eps = [_synth_episode(tmp_path, k, f"show{k % 3}") for k in range(6)]
    spec = tmp_path / "spec.json"
    spec.write_text(json.dumps({"name": "synth", "episodes": eps}))
    split = tmp_path / "split.json"
    split.write_text(json.dumps({"heldout": ["show:show2"], "never_train": []}))
    cache = str(tmp_path / "cache")
    R.main(["cv", "--spec", str(spec), "--cache", cache, "--scheme", "loso", "--split", str(split),
            "--out", str(tmp_path / "cv.md")])
    out = capsys.readouterr().out
    assert "LOSO cross-validation" in out and "fold show0" in out and "fold show2" not in out
    # training on a spec that contains held-out episodes is refused
    with pytest.raises(H.HeldOutLeak):
        R.main(["train", "--spec", str(spec), "--cache", cache, "--split", str(split), "--out", str(tmp_path / "m.json")])
    tr = tmp_path / "train.json"
    tr.write_text(json.dumps({"name": "t", "episodes": [e for e in eps if e["show"] != "show2"]}))
    R.main(["train", "--spec", str(tr), "--cache", cache, "--split", str(split), "--model", "gbt",
            "--out", str(tmp_path / "m.json")])
    m = E.load_model(str(tmp_path / "m.json"))
    assert m["kind"] == "gbt" and "sem" not in m["requires"] and m["train"]["shows"] == ["show0", "show1"]
    R.main(["evaluate", "--spec", str(spec), "--cache", cache, "--split", str(split), "--heldout-only",
            "--model", str(tmp_path / "m.json")])
    assert "evaluate m.json" in capsys.readouterr().out
    with pytest.raises(H.HeldOutLeak):   # evaluating on its own training episodes
        R.main(["evaluate", "--spec", str(tr), "--cache", cache, "--split", str(split), "--model", str(tmp_path / "m.json")])
    # online stage == offline harness on the same inputs
    e5 = eps[5] if eps[5]["show"] == "show2" else eps[2]
    rec = H.build_episode(e5, cache)
    off, _ = H.apply_model(m, rec)
    t = json.load(open(e5["transcript"]))
    on, info = E.rerank_blocks(e5["blocks"], t["words"], e5["audio"], 60.0, m)
    assert [tuple(b[:2]) for b in on] == [tuple(b[:2]) for b in off]


def test_pipeline_hook_off_by_default_and_noop_without_model(monkeypatch):
    import run_pipeline as rp
    assert rp.EDGE_RANKER is False or os.environ.get("PAD_EDGE_RANKER") == "1"
    blocks = [(10.0, 70.0, "cta:x")]
    monkeypatch.setenv("PAD_EDGE_RANKER_MODEL", "/nonexistent/model.json")
    assert rp._edge_ranker_blocks(blocks, [], None, 100.0) == blocks
    monkeypatch.delenv("PAD_EDGE_RANKER_MODEL")
    assert rp._edge_ranker_blocks(blocks, [], None, 100.0) == blocks


def test_model_version_and_features_checked(tmp_path):
    p = tmp_path / "m.json"
    p.write_text(json.dumps({"version": "other", "features": E.FEATURES}))
    with pytest.raises(ValueError):
        E.load_model(str(p))
    p.write_text(json.dumps({"version": E.VERSION, "features": E.FEATURES[:-1]}))
    with pytest.raises(ValueError):
        E.load_model(str(p))


def test_missing_inputs_make_the_stage_a_noop():
    m = {"version": E.VERSION, "features": E.FEATURES, "kind": "logreg", "requires": ["sem"],
         "mean": [0] * len(E.FEATURES), "std": [1] * len(E.FEATURES), "coef": [0] * len(E.FEATURES), "intercept": 0}
    b = [(10.0, 70.0, "x")]
    out, info = E.rerank_blocks(b, W, None, 100.0, m, sem_model_dir=None)
    assert out == b and "semantic" in info["skipped"]
    m["requires"] = ["slot"]            # slots are optional inputs: no slots = no slot candidates, no skip
    out, info = E.rerank_blocks(b, W, None, 100.0, m)
    assert "skipped" not in info


def test_shared_signal_module_is_the_single_implementation():
    import signal_common as SC
    assert E.mp3_restart_times is SC.mp3_restart_times and E.sem_embed is SC.sem_embed
    assert E.sentences is SC.sentences and E.sem_model is SC.sem_model
    s = SC.sentences(words_at([(0, "one two."), (0.5, "three four"), (9, "five six seven")]))
    assert [x[2] for x in s] == ["one two.", "three four", "five six seven"]   # split after '.', then at the 1 s gap
    Em = np.arange(6, dtype=np.float32).reshape(3, 2)
    F = SC.sem_features(Em)
    assert F.shape == (3, 6) and list(F[1]) == [0, 1, 2, 3, 4, 5] and list(F[0][:2]) == [0, 0] and list(F[2][4:]) == [0, 0]
    head = {"w": [0.0] * 6, "b": 0.0}
    assert np.allclose(SC.sem_probs_from_embeddings(Em, head), 0.5) and len(SC.sem_probs_from_embeddings(Em[:0], head)) == 0


def _slot_model(requires, margin=0.1):
    n = len(E.FEATURES)
    coef = [0.0] * n
    coef[E.FI["t_slot"]] = 5.0
    return {"version": E.VERSION, "features": E.FEATURES, "kind": "logreg", "requires": requires, "margin": margin,
            "mean": [0.0] * n, "std": [1.0] * n, "coef": coef, "intercept": -2.0}


def test_pipeline_stage_phases_and_slot_deferral(tmp_path, monkeypatch):
    import run_pipeline as rp
    blocks = [(6.0, 19.0, "cta:x")]
    slots = [(4.7, 19.0)]            # start edge candidate at 4.7 s
    for requires, expect in ((["slot"], {"detect": False, "slots": True, "final": False}),
                             ([], {"detect": True, "slots": False, "final": False})):
        p = tmp_path / ("m_%d.json" % len(requires))
        p.write_text(json.dumps(_slot_model(requires)))
        monkeypatch.setenv("PAD_EDGE_RANKER_MODEL", str(p))
        for phase, moved in expect.items():
            out = rp._edge_ranker_blocks(blocks, W, None, 60.0, slots=slots if phase == "slots" else None, phase=phase)
            got = out != blocks
            if not requires and phase == "detect":
                assert not got          # no slots at detect time: slot-free model cannot see them -> keeps
            else:
                assert got == moved, (requires, phase, out)
    # slot-using model, final phase (no slots found): applied without slots, nothing to move to
    p = tmp_path / "m_1.json"
    monkeypatch.setenv("PAD_EDGE_RANKER_MODEL", str(p))
    assert rp._edge_ranker_blocks(blocks, W, None, 60.0, slots=None, phase="final") == blocks


def test_dynamic_wrapper_runs_ranker_only_when_flagged_and_not_merged(monkeypatch):
    import run_pipeline as rp
    calls = []
    monkeypatch.setattr(rp, "_edge_ranker_blocks", lambda *a, **k: calls.append(k.get("phase")) or a[0])
    for status in ("slots", "no_slots", "static"):
        monkeypatch.setattr(rp, "_run_dynamic_for_episode_inner",
                            lambda *a, _s=status: {"dynamic_status": _s, "blocks": a[-1], "sources": []})
        for flag, rank in ((False, True), (True, False), (True, True)):
            monkeypatch.setattr(rp, "EDGE_RANKER", flag)
            calls.clear()
            r = rp._run_dynamic_for_episode(None, None, None, None, None, [], 10.0, [], [], [], [], [(1, 2, "x")], rank=rank)
            assert r["blocks"] == [(1, 2, "x")]
            assert calls == (["final"] if (flag and rank and status != "slots") else []), (status, flag, rank, calls)


def test_train_inference_feature_parity_including_slots(tmp_path, monkeypatch):
    """The harness (build_episode + set_head) and the pipeline stage (tables_for_episode)
    must produce identical feature matrices for the same episode, slots and head."""
    if not HAS_FFMPEG:
        pytest.skip("needs ffmpeg")
    ep = _synth_episode(tmp_path, 0, "s")
    ep["slots"] = [[20.5, 44.5], [50.0, 55.0]]
    fake = lambda texts, d: np.cos(np.arange(len(texts) * 4, dtype=np.float32).reshape(len(texts), 4))
    monkeypatch.setattr(E, "sem_embed", fake)
    head = {"w": [0.3, -0.2, 0.5, 0.1] * 3, "b": 0.05, "model": "fake"}
    rec = H.build_episode(ep, str(tmp_path / "c"), sem_model_dir="/fake")
    H.set_head(rec, head)
    t = json.load(open(ep["transcript"]))
    _, tabs = E.tables_for_episode([tuple(w[:3]) for w in t["words"]], rec["duration"], ep["audio"], rec["blocks"],
                                   slots=[tuple(s) for s in ep["slots"]], sem_model_dir="/fake", head=head)
    assert len(tabs) == len(rec["tables"]) > 0
    saw_slot = saw_sem = False
    for a, b in zip(rec["tables"], tabs):
        assert (a["block"], a["side"], a["cands"], a["types"]) == (b["block"], b["side"], b["cands"], b["types"])
        assert np.array_equal(a["X"], b["X"])
        saw_slot |= bool(a["X"][:, E.FI["t_slot"]].any())
        saw_sem |= bool(a["X"][:, E.FI["sem_avail"]].any())
    assert saw_slot and saw_sem
    # a model that uses them gets the same decisions offline and through rerank_blocks
    m = dict(_slot_model(["slot", "sem"]), sem_head=head)
    off, _ = H.apply_model(m, rec)
    on, _ = E.rerank_blocks(rec["blocks"], t["words"], ep["audio"], rec["duration"], m, sem_model_dir=str(tmp_path),
                            slots=[tuple(s) for s in ep["slots"]])
    assert [tuple(x[:2]) for x in on] == [tuple(x[:2]) for x in off]


def _fake_sem_recs():
    rng = np.random.default_rng(1)
    recs, truths, shows = {}, {}, {}
    for k in range(4):
        n = 40
        sents = [(i * 5.0, i * 5.0 + 4.0) for i in range(n)]
        emb = rng.normal(size=(n, 6)).astype(np.float32)
        ad = (10, 20)                      # sentences 10..19 are the ad: shift embedding dim 0
        emb[ad[0]:ad[1], 0] += 3.0
        recs[f"e{k}"] = dict(blocks=[(50.0, 100.0, "x"), (150.0, 160.0, "fp")], sents=sents, emb=emb, audio="")
        truths[f"e{k}"] = [(50.0, 100.0)]
        shows[f"e{k}"] = f"s{k % 2}"
    return recs, truths, shows


def test_train_sem_head_all_data_and_guards():
    recs, truths, shows = _fake_sem_recs()
    split = {"heldout": [], "never_train": []}
    head, rep = H.train_sem_head(recs, truths, shows, split, model_name="fake")
    assert head["heldout_show"] is None and head["trained_on"] == sorted(recs) and len(head["w"]) == 18
    assert rep["loso_auc"] > 0.9 and rep["insample_auc"] >= rep["loso_auc"] - 1e-6
    p = E.sem_probs(recs["e0"]["emb"], head)
    assert p[10:20].mean() > 0.7 > p[:10].mean() + 0.2
    # sentences inside the unmatched (false-positive) block are dropped from training
    y, keep = H.sem_sentence_labels(recs["e0"], truths["e0"])
    assert not keep[30:32].any() and keep[:30].all() and y.sum() == 10
    with pytest.raises(H.HeldOutLeak):
        H.train_sem_head(recs, truths, shows, {"heldout": ["show:s1"], "never_train": []})
    recs["u286"] = dict(recs["e0"]); truths["u286"] = truths["e0"]; shows["u286"] = "unsubscribe"
    with pytest.raises(H.HeldOutLeak):
        H.train_sem_head(recs, truths, shows, split)


@pytest.mark.skipif(not HAS_FFMPEG, reason="needs ffmpeg")
def test_label_tolerance_sweep_option_and_default_unchanged(tmp_path, capsys):
    eps = [_synth_episode(tmp_path, k, f"show{k % 3}") for k in range(6)]
    spec = tmp_path / "spec.json"
    spec.write_text(json.dumps({"name": "synth", "episodes": eps}))
    cache = str(tmp_path / "cache")
    R.main(["cv", "--spec", str(spec), "--cache", cache, "--scheme", "loso", "--no-vad"])
    plain = capsys.readouterr().out
    assert "label tol 0.5s" in plain and "label-tolerance sweep" not in plain
    R.main(["cv", "--spec", str(spec), "--cache", cache, "--scheme", "loso", "--no-vad", "--tol-sweep", "0.25,0.5,1.0",
            "--out", str(tmp_path / "r.md")])
    sweep = capsys.readouterr().out
    assert all(f"label tol {t}s" in sweep for t in (0.25, 0.5, 1.0)) and "label-tolerance sweep" in sweep
    assert (tmp_path / "r.md.sweep.md").exists() and (tmp_path / "r.md.tol0.25").exists()
    sec = sweep.split("label tol 0.5s", 1)[1].split("## ", 1)[0]
    assert sec.split("- folds:")[0].splitlines()[2:6] == plain.split("label tol 0.5s", 1)[1].split("- folds:")[0].splitlines()[2:6]
