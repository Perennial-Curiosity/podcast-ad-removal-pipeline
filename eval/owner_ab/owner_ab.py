"""Pipeline A/B on Unsubscribe 286/287 dynamic-slot edges (owner slots, our fills).
usage: owner_ab.py PIPE LABEL  (flags from env)"""
import sys, json, os
from pathlib import Path
sys.path.insert(0, "/workspace/podcast-ad-removal-pipeline/eval_work/real_audio_gt/dai"); import run_dai_eval as R
pipe, label = sys.argv[1], sys.argv[2]
O = Path("/workspace/podcast-ad-removal-pipeline/eval_work/owner")
descs = json.load(open(O / "descriptions.json")); mod = R.load_pipeline(Path(pipe))
res = {}
for ep in ("u286", "u287"):
    rec = R.detect_one(mod, O / f"{ep}.mp3", O / f"{ep}_work", description=descs.get(ep, ""))
    res[ep] = rec["blocks"]
    print(ep, json.dumps(rec["blocks"]), flush=True)
json.dump(res, open(O / f"ab_{label}.json", "w"), indent=1)
