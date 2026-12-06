#!/usr/bin/env python3
"""Baseline detector blocks for newly labelled episodes (edge-ranker input).

    baseline.py episodes.json --out-dir DIR [--pipeline pipeline/run_pipeline.py]

episodes.json: {"<id>": {"audio": "...mp3", "show": "...", "description": "<show
notes html/text>" (optional), "transcript": "transcript.json" (optional),
"slots": [[s, e], ...] (optional) or "align_result": "<work>/align_result.json"
(optional; its gated slots are used, the same ones the pipeline passes the ranker)}}.
Runs detect_ad_blocks exactly like the SponsorBlock driver (sponsors from the
description + Patreon, silences min_dur 0.8, ID3 chapters when readable) with
all flags at their defaults and PAD_EDGE_RANKER forced off, and writes
DIR/<id>.json ({episode, duration, blocks}) plus DIR/manifest.json for
`ranker.py spec --manifest`. Missing transcripts are made with Whisper under
the box guard (2 threads, flock /tmp/whisper.lock).
"""
import argparse
import contextlib
import fcntl
import importlib.util
import io
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("episodes")
    ap.add_argument("--out-dir", required=True)
    ap.add_argument("--pipeline", default=os.path.join(HERE, "..", "..", "pipeline", "run_pipeline.py"))
    a = ap.parse_args(argv)
    os.environ["PAD_EDGE_RANKER"] = "0"
    os.environ.setdefault("PAD_WHISPER_THREADS", "2")
    spec = importlib.util.spec_from_file_location("rp_baseline", a.pipeline)
    rp = importlib.util.module_from_spec(spec)
    sys.modules["rp_baseline"] = rp
    spec.loader.exec_module(rp)
    os.makedirs(a.out_dir, exist_ok=True)
    eps = json.load(open(a.episodes))
    man = {}
    for i, m in eps.items():
        work = os.path.join(a.out_dir, "work", i)
        os.makedirs(work, exist_ok=True)
        tr = m.get("transcript") or os.path.join(work, "transcript", "transcript.json")
        if not os.path.exists(tr):
            os.makedirs(os.path.dirname(tr), exist_ok=True)
            with open("/tmp/whisper.lock", "w") as lk:
                fcntl.flock(lk, fcntl.LOCK_EX)
                rp.ensure_transcript(m["audio"], os.path.dirname(tr))
        t = json.load(open(tr))
        words = [tuple(w[:3]) for w in t["words"]]
        sp = rp.extract_sponsors(m.get("description", "")) + [{"label": "Patreon", "variants": {"patreon", "patreon.com"}}]
        with contextlib.redirect_stdout(io.StringIO()):
            sil = rp.find_silences(m["audio"], work, min_dur=0.8)
        try:
            ch = rp._merge_chapters([(ms / 1000.0, tt) for ms, tt in rp.read_chapters(m["audio"])], [])
        except Exception:
            ch = []
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            blocks, _ = rp.detect_ad_blocks(words, sp, sil, m["audio"], ch)
        out = os.path.join(a.out_dir, f"{i}.json")
        json.dump({"episode": i, "duration": t["duration"],
                   "blocks": [[float(b[0]), float(b[1]), b[2]] for b in blocks]}, open(out, "w"))
        open(os.path.join(a.out_dir, f"{i}.log"), "w").write(buf.getvalue())
        slots = m.get("slots")
        if not slots and m.get("align_result"):
            slots = [[g["start"], g["end"]] for g in json.load(open(m["align_result"])).get("gated", [])]
        m = dict(m, slots=slots)
        man[i] = dict(audio=m["audio"], show=m["show"], transcript=tr, blocks=out,
                      **({"slots": m["slots"]} if m.get("slots") else {}))
        print(i, len(blocks), "blocks", flush=True)
    json.dump(man, open(os.path.join(a.out_dir, "manifest.json"), "w"), indent=1)


if __name__ == "__main__":
    main()
