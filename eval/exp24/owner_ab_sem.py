"""owner_ab.py + optional ABL=semout (outward-only semantic moves; diagnostic)."""
import sys, json, os
from pathlib import Path
sys.path.insert(0, "/workspace/podcast-ad-removal-pipeline/eval_work/real_audio_gt/dai"); import run_dai_eval as R
pipe, label = sys.argv[1], sys.argv[2]
O = Path("/workspace/podcast-ad-removal-pipeline/eval_work/owner")
descs = json.load(open(O / "descriptions.json")); mod = R.load_pipeline(Path(pipe))
if 'semout' in os.environ.get('ABL', ''):
    _se = mod._semantic_edges
    def _semout(blocks, *a, **k):
        new = _se(blocks, *a, **k)
        return [(min(b[0], n[0]), max(b[1], n[1])) + tuple(n[2:]) for b, n in zip(sorted(blocks), new)]
    mod._semantic_edges = _semout
res = {}
for ep in ("u286", "u287"):
    rec = R.detect_one(mod, O / f"{ep}.mp3", O / f"{ep}_work", description=descs.get(ep, ""))
    res[ep] = rec["blocks"]
json.dump(res, open(O / f"ab_{label}.json", "w"), indent=1)
