#!/usr/bin/env python3
"""Download the YAMNet TFLite model used by the optional music-bed vote.

The music-bed vote (PAD_MUSICBED_VOTE=1, EVAL_LOG Experiment 16) needs
this 4.1 MB model plus a TFLite runtime (`pip install ai-edge-litert`,
or `tflite-runtime`). Without either, the vote logs a warning and does
nothing. The model is not committed to the repo.

Source: Google's MediaPipe model bucket (Apache-2.0, AudioSet 521-class
YAMNet, float32). This is the exact file the Experiment 16 gates were
run with; the SHA-256 is checked after download.

usage: python3 pipeline/fetch_yamnet.py [DEST]
  DEST defaults to $PAD_YAMNET_MODEL or
  ~/.cache/podcast-ad-removal/yamnet.tflite (where the pipeline looks).
"""
import hashlib
import os
import sys
import urllib.request

URL = ("https://storage.googleapis.com/mediapipe-models/audio_classifier/"
       "yamnet/float32/1/yamnet.tflite")
SHA256 = "4d8b4a53282dc83ef04e3e7dbc4fbc98082e34e44ed798e16c3a0cdd4c584faf"


def default_dest():
    return os.environ.get("PAD_YAMNET_MODEL") or os.path.join(
        os.path.expanduser("~"), ".cache", "podcast-ad-removal", "yamnet.tflite")


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def main():
    dest = sys.argv[1] if len(sys.argv) > 1 else default_dest()
    if os.path.exists(dest) and sha256(dest) == SHA256:
        print(f"ok: {dest} already present (sha256 matches)")
        return 0
    os.makedirs(os.path.dirname(os.path.abspath(dest)), exist_ok=True)
    tmp = dest + ".part"
    urllib.request.urlretrieve(URL, tmp)
    got = sha256(tmp)
    if got != SHA256:
        os.remove(tmp)
        print(f"error: sha256 mismatch ({got}); not installed", file=sys.stderr)
        return 1
    os.replace(tmp, dest)
    print(f"ok: saved {dest} ({os.path.getsize(dest)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
