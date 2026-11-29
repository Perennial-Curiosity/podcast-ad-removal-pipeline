# Experiment 18 scripts (repeat-anchor edges)

Research scripts as run on the Grok box; paths are hard-coded to
`/workspace/podcast-ad-removal-pipeline/eval_work/{real_audio_gt/dai,bumper}`
and `/workspace/pad-dataset/data`. Order: `fetch_sibs.py 6` (sibling
episodes per DAI show via iTunes feed) → `build_lib.py` / `build_hostlib.py`
(pipeline `_bumper_features` → .npz library + JSON maps) → `anchors.py`,
`oracle.py`, `snap_sim.py`, `snap_sim2.py` (prevalence, oracle, rule search)
→ `verify_pipe.py` / `genre_report.py LIBMAP` (pipeline code on mb-v3 DAI
predictions) → `v4v_sim.py` (V4V false-positive growth). NOTES.md is the
running log. Gates: `PAD_BUMPER_ANCHOR=1 PAD_BUMPER_LIBRARY_MAP=libmap_all.json`.
