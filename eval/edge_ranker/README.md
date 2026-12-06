# Learned edge picker (PAD_EDGE_RANKER) - harness

Infrastructure for the learned edge picker. **No model ships with the repo and
nothing is tuned yet**; the flag is off by default and a missing model file
makes the stage a no-op.

* `pipeline/signal_common.py` - the one implementation of MP3 restart detection (#17) and semantic
  sentence scoring (#16), imported by `edge_ranker.py`.
* `pipeline/edge_ranker.py` - candidates, features, JSON models (numpy inference),
  the decision rule and the pipeline entry point. Shared by the pipeline and this harness,
  so offline numbers equal what the online stage would do (checked on 3 SB episodes).
* `eval/edge_ranker/harness.py` - specs, truth loaders, SB-rule scorer, leak guards, cache, training.
* `eval/edge_ranker/ranker.py` - CLI (`sb-spec`, `spec`, `build`, `cv`, `train`, `evaluate`).
* `eval/edge_ranker/baseline.py` - detector blocks (all flags default) for new episodes.

## What it does

For each final block edge (after every other edge stage), candidates within +/-15 s:
the current edge (**keep**), sentence breaks, inter-word pauses >= 0.3 s, energy
silences, Silero VAD speech on/offsets, log-mel change points, MP3 encoder-restart
frames (PR #17 algorithm) and slot-diff edges when given. One row of 36 features per
candidate: type flags, signed offset ("out" = block grows), pause length, semantic
ad-score in/out/delta (Exp 24 potion head), VAD in/out, change-point strength and rank,
loudness step (log-mel energy, dB), speaker-change proxy (MFCC cosine distance),
restart distance/density/regularity, block length/position/method count/neighbour gap.
A logistic regression or 100x depth-3 gradient-boosted trees scores the rows; the edge
moves to the best candidate only when `p(best) - p(keep) >= margin` (default 0.1) and the
move keeps blocks ordered, non-overlapping and within the length limits.

Labels: a baseline block matched to a truth ad (SB rules: overlap >= 50 % of the ad,
greedy, one-to-one) gives its two edges a target; a candidate is positive when within
`--tol` (0.5 s) of the true edge. Edges of unmatched blocks are not trained on.

## When the held-out labels arrive

```bash
cd <repo>; export OPENBLAS_NUM_THREADS=1
# 1. baseline blocks for the new episodes (transcribes if needed, under the whisper lock)
python eval/edge_ranker/baseline.py new_eps.json --out-dir runs/new
# 2. a spec from the labels (generic, owner_mapped or marking-helper export)
python eval/edge_ranker/ranker.py spec --truth labels.json --manifest runs/new/manifest.json --out new_spec.json
# 3. decide the held-out split FIRST (split.json, see split_example.json)
# 4. cross-validate on the trainable episodes (held-out ones are excluded automatically)
python eval/edge_ranker/ranker.py cv --spec new_spec.json --cache cache --split split.json --scheme loso --model logreg
python eval/edge_ranker/ranker.py cv --spec new_spec.json --cache cache --split split.json --scheme loeo --model gbt
# 5. train the final model on trainable episodes only (refuses any held-out / owner episode)
python eval/edge_ranker/ranker.py train --spec train_spec.json --cache cache --split split.json --model logreg --out ranker.json
# 6. one look at the held-out set
python eval/edge_ranker/ranker.py evaluate --spec new_spec.json --cache cache --split split.json --heldout-only --model ranker.json
# 7. in the pipeline
PAD_EDGE_RANKER=1 PAD_EDGE_RANKER_MODEL=ranker.json PAD_EDGE_RANKER_SEM_MODEL=/path/potion-base-8M python pipeline/run_pipeline.py ...
```

Semantic features: add `--sem-model DIR` (model2vec potion-base-8M) and either
`--sem-heads DIR` (cv; a `head_<show>.json` per show that was trained *without* that
show, as in Exp 24, checked) or `--sem-head FILE` (train; embedded in the model file).
Without them the semantic columns are blank and the model does not require them.
`ranker.py train-sem-head --spec S --cache C --split split.json --sem-model DIR --out head.json` trains one
head on all trainable episodes (same labels and F1-tau rule as Exp 24; refuses held-out/owner episodes). Use it
with `train --sem-head`. In `cv`, `--sem-head head.json` applies that all-data head to every fold: **in-sample**,
reported as such; use `--sem-heads DIR` for honest per-fold heads.
`--margin inner` picks the margin by inner leave-one-show-out on the training folds only.

## Slot-diff edges in the pipeline

A model trained with slot candidates (`requires` contains `slot`) is deferred out of `detect_ad_blocks` and
applied in `run_slot_flow` just before the slot merge, with the gated slots (`[(start, end)]` on the episode's
clock), so inference sees the candidate set it trained on. When no slots exist (static feed, failed B download,
no gated slots) it is applied after the dynamic step with no slot candidates. Slot-free models still run in
`detect_ad_blocks`. For training, give `baseline.py` `"align_result": "<work>/align_result.json"` (or `"slots"`)
per episode: the gated slots are the ones the pipeline passes. `tests/test_edge_ranker.py` checks that the harness
and the pipeline stage build identical feature matrices.

## Label tolerance

`--tol` (default 0.5 s) is the distance within which a candidate counts as the true edge. `cv --tol-sweep 0.25,0.5,1.0`
runs the whole cross-validation once per tolerance and adds a summary table; the default is unchanged.

## Leak guards (hard errors, `HeldOutLeak`)

* `train` refuses a spec with any held-out / never-train / owner-truth episode.
* `cv` drops held-out episodes before folding; each fold re-checks its training set.
* `evaluate` refuses a model whose recorded training episodes or shows overlap the
  evaluation set or the split's held-out / never-train lists.
* Unsubscribe 286/287 (by id or audio file name) are never trainable.
* Per-fold semantic heads must declare the fold's test show as their `heldout_show`.

## Cache

`--cache DIR` holds one pickle per episode keyed by code version, audio path, baseline
blocks and slots (features with blank semantic columns + sentence embeddings). Semantic
columns are filled per fold from the cached embeddings, so heads never leak across folds.
