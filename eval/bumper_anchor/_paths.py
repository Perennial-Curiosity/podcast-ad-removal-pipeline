"""Shared paths for the Exp 19 research scripts (override with env vars).

PAD_EVAL_WORK  local working dir (default <repo>/eval_work): holds
               real_audio_gt/dai (DAI set), bumper/ (sibling audio, libraries)
               and rebase_gates/ (gate outputs). Not in the repo.
PAD_DATASET    pad-dataset data dir (default <repo>/../pad-dataset/data).
"""
import os
import sys

REPO = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
EVAL_WORK = os.environ.get("PAD_EVAL_WORK", os.path.join(REPO, "eval_work"))
DATASET = os.environ.get("PAD_DATASET", os.path.join(REPO, "..", "pad-dataset", "data"))
DAI = os.path.join(EVAL_WORK, "real_audio_gt", "dai")
BUMPER = os.path.join(EVAL_WORK, "bumper")
for _p in (os.path.join(REPO, "pipeline"), os.path.join(REPO, "eval")):
    if _p not in sys.path:
        sys.path.insert(0, _p)
