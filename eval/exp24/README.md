# Experiment 24 scripts (semantic edge scan + step-0 diagnostic)

Eval-only scripts used for EVAL_LOG Experiment 24. They hard-code box paths
(`/workspace/sb25`, `/workspace/pad-novelty/eval/owner_ab`, `/workspace/models/...`)
and need the cached SponsorBlock-25 transcripts/audio and owner truth, which are
not in the repo. Kept for reproducibility, not as a supported tool.

- `mp3probe.py`, `mdbzero.py`: MP3 frame header / side-info parser; encoder-restart
  frames (`main_data_begin == 0` right after a frame with mdb >= 100).
- `step0.py`, `step0_report.py` -> `step0_report.md`: candidate presence within 1 s of
  every true edge, error direction, sentence-scan ceiling, MP3 appendices.
- `train_heads.py` -> `heads_potion8m/`, `heads_minilm/`: leave-one-show-out logistic
  heads (`head_<show>.json` is trained on every show except `<show>`).
- `run_sb_sem.py`, `owner_sem.sh`, `owner_ab_sem.py`: drivers (ABL=semout = outward-only
  post-hoc diagnostic).
- `score24.py` -> `score_all.md`: SB all-24 / stable-5 / owner scoring, moved-edge
  diagnostic, shared-label rescore, paired episode bootstrap (2000 resamples).
