#!/usr/bin/env python3
"""Detect on Unsubscribe 286/287 A copies with one pipeline file.

  PAD_BUMPER_ANCHOR=1 PAD_BUMPER_LIBRARY_MAP=libmap.json \
  python3 run_owner.py LABEL PIPELINE --audio-dir DIR --work-dir DIR --desc descriptions.json

DIR holds unsub-286_A.mp3 / unsub-287_A.mp3 (sha256 in gt_slots_A.json);
transcripts are cached in WORK/<ep>/transcript (Whisper base, the
pipeline's own transcribe_chunked). descriptions.json = {ep: show-notes
HTML} from the feed. Library: build_library.py on other episodes of the
show (Exp 19 used 283-285,287-289 for 286 and 284-286,288-290 for 287).
Writes WORK/pred_LABEL.json."""
import argparse, importlib.util, json, os, sys

ap = argparse.ArgumentParser()
ap.add_argument("label"); ap.add_argument("pipeline")
ap.add_argument("--audio-dir", required=True); ap.add_argument("--work-dir", required=True)
ap.add_argument("--desc", required=True); ap.add_argument("--eps", default="286,287")
a = ap.parse_args()
spec = importlib.util.spec_from_file_location("rp_own", a.pipeline)
mod = importlib.util.module_from_spec(spec); sys.modules["rp_own"] = mod; spec.loader.exec_module(mod)
descs = json.load(open(a.desc))
pf = os.path.join(a.work_dir, f"pred_{a.label}.json")
out = json.load(open(pf)) if os.path.exists(pf) else {}
for ep in a.eps.split(","):
    audio = os.path.join(a.audio_dir, f"unsub-{ep}_A.mp3")
    wd = os.path.join(a.work_dir, ep); sd = os.path.join(wd, a.label); os.makedirs(sd, exist_ok=True)
    words, dur = mod.ensure_transcript(audio, os.path.join(wd, "transcript"))[:2]
    sil = mod.find_silences(audio, sd, min_dur=0.8)
    blocks, _ = mod.detect_ad_blocks(words, mod.extract_sponsors(descs[ep]), sil, audio, [])
    out[ep] = [(float(b[0]), float(b[1]), b[2] if len(b) > 2 else "") for b in blocks]
    print(ep, len(out[ep]), "blocks", flush=True)
json.dump(out, open(pf, "w"), indent=1)
