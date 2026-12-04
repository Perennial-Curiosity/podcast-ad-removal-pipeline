#!/usr/bin/env python3
"""Build a per-show repeat-anchor library (Experiment 19, PAD_BUMPER_ANCHOR).

The anchor compares an episode against other episodes of the same show.
This script turns a show's other episodes into the compact feature files
the pipeline loads (48-band log-mel at 5 Hz, float32, ~3.5 MB per audio
hour; the same `_bumper_features` the pipeline computes).

  python3 eval/bumper_anchor/build_library.py --out LIBDIR ep1.mp3 ep2.mp3 ...
  python3 eval/bumper_anchor/build_library.py --out LIBDIR --feed URL --n 6 \
      [--skip-title 'Ep 286'] [--audio-dir DIR]

Then run with  PAD_BUMPER_ANCHOR=1 PAD_BUMPER_LIBRARY=LIBDIR  (the episode
being processed is skipped by file stem; at most BUMPER_MAX_LIBRARY files
are used). PAD_BUMPER_LIBRARY_MAP=map.json ({episode basename: [paths]})
picks a library per episode instead. In the live app the library can be
filled as a side effect of processing: PAD_BUMPER_LIBRARY_WRITE=1 saves
each processed episode's features into PAD_BUMPER_LIBRARY.
"""
import argparse
import os
import sys
import urllib.request
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "pipeline"))
import numpy as np  # noqa: E402
import run_pipeline as rp  # noqa: E402


def feed_audio(url, n, skip, audio_dir):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 podcast-ad-eval"})
    root = ET.fromstring(urllib.request.urlopen(req, timeout=60).read())
    out = []
    for it in root.findall("./channel/item"):
        title = it.findtext("title") or ""
        enc = it.find("enclosure")
        if enc is None or any(s.lower() in title.lower() for s in skip):
            continue
        dst = os.path.join(audio_dir, f"lib{len(out):02d}.mp3")
        if not os.path.exists(dst):
            req = urllib.request.Request(enc.get("url"), headers={"User-Agent": "Mozilla/5.0 podcast-ad-eval"})
            with urllib.request.urlopen(req, timeout=600) as r, open(dst, "wb") as f:
                f.write(r.read())
        out.append(dst)
        if len(out) >= n:
            break
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--feed")
    ap.add_argument("--n", type=int, default=6)
    ap.add_argument("--skip-title", action="append", default=[])
    ap.add_argument("--audio-dir")
    ap.add_argument("audio", nargs="*")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    files = list(a.audio)
    if a.feed:
        ad = a.audio_dir or os.path.join(a.out, "audio")
        os.makedirs(ad, exist_ok=True)
        files += feed_audio(a.feed, a.n, a.skip_title, ad)
    for p in files:
        dst = os.path.join(a.out, os.path.splitext(os.path.basename(p))[0] + ".npz")
        if os.path.exists(dst):
            continue
        F = rp._bumper_features(p)
        np.savez_compressed(dst, F=F)
        print(f"{dst}: {len(F) * rp.BUMPER_HOP / 3600:.2f} h")


if __name__ == "__main__":
    main()
