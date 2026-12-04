# Experiment 19 scripts (repeat-anchor edges)

**Library build (needed to run the flag):** `build_library.py --out LIBDIR
<other episodes of the show>` (or `--feed URL --n 6`), then run the pipeline
with `PAD_BUMPER_ANCHOR=1 PAD_BUMPER_LIBRARY=LIBDIR` (or
`PAD_BUMPER_LIBRARY_MAP=map.json`). See the docstring for the in-app
`PAD_BUMPER_LIBRARY_WRITE=1` mode.

Research scripts (paths from `_paths.py`: `PAD_EVAL_WORK`, default
`<repo>/eval_work`, holding `real_audio_gt/dai` and `bumper/`; `PAD_DATASET`,
default `<repo>/../pad-dataset/data`). Order: `fetch_sibs.py 6` (sibling
episodes per DAI show via iTunes feed, into `bumper/sibs`) →
`build_lib.py` / `build_hostlib.py` (pipeline `_bumper_features` → .npz
library + JSON maps `libmap_n2/n6/all.json`) → `anchors.py`, `oracle.py`,
`snap_sim.py`, `snap_sim2.py` (prevalence, oracle, rule search) →
`verify_pipe.py LIBMAP` / `genre_report.py LIBMAP` (pipeline code on DAI
predictions) → `v4v_sim.py` (V4V false-positive growth). Gates:
`PAD_BUMPER_ANCHOR=1 PAD_BUMPER_LIBRARY_MAP=$PAD_EVAL_WORK/bumper/libmap_all.json`.
DAI scoring: `eval/dai_gt_modes.py` with `eval/data/dai_gt_supplemental.json`
(Experiment 18, `eval/DAI_SUPPLEMENTAL_GT.md`).
