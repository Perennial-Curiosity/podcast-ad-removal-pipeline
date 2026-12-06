#!/usr/bin/env python3
"""Marking helper: build a self-contained review package for hand-marking ads.

    mark_prep.py SOURCE [--out DIR] ...

SOURCE is a local audio file, a direct audio URL, or a podcast feed URL
(then --episode N picks the Nth newest item, or --match TEXT a title/guid
substring). The package (DIR/index.html + DIR/audio.<ext> + DIR/review_data.json)
holds the audio, the transcript, the current detector's proposed ad blocks
(main pipeline, flags off), alternative edge candidates (sentence breaks,
pauses, silences, MP3 encoder-restart frames, chapters) and, when a second
download is given, the dynamic-slot diff. Open index.html in Firefox, or run
serve.py DIR. See tools/marking/README.md.
"""
import argparse
import contextlib
import fcntl
import hashlib
import importlib.util
import io
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import candidates as C  # noqa: E402
import mp3_restarts as M  # noqa: E402

TOOL_VERSION = "marking-helper-1"
AUDIO_EXT = (".mp3", ".m4a", ".aac", ".wav", ".ogg", ".opus", ".flac", ".mp4")


def load_pipeline(path=None):
    path = path or os.path.join(HERE, "..", "..", "pipeline", "run_pipeline.py")
    path = os.path.abspath(path)
    sys.path.insert(0, os.path.dirname(path))
    spec = importlib.util.spec_from_file_location("rp_marking", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["rp_marking"] = mod
    spec.loader.exec_module(mod)
    return mod


def slug(s, n=60):
    return re.sub(r"[^a-z0-9]+", "-", (s or "episode").lower()).strip("-")[:n] or "episode"


def http_get(url, timeout=60):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (marking-helper)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(), r.headers.get("Content-Type", "")


def resolve_source(src, work, rp, episode=0, match=None):
    """-> (audio_path, info dict). info: title, description, audio_url, guid."""
    info = {"title": "", "description": "", "audio_url": "", "guid": ""}
    if os.path.exists(src):
        info["title"] = os.path.splitext(os.path.basename(src))[0]
        return os.path.abspath(src), info
    if not re.match(r"https?://", src):
        raise SystemExit(f"not a file or URL: {src}")
    path = src.split("?", 1)[0].lower()
    audio_url = src
    if not path.endswith(AUDIO_EXT):
        body, ctype = http_get(src)
        text = body[:4000].decode("utf-8", "replace")
        if "<rss" in text or "<feed" in text or "xml" in ctype:
            items = rp.parse_items(body.decode("utf-8", "replace"))
            if not items:
                raise SystemExit("feed has no items")
            if match:
                hit = [i for i in items if match.lower() in (i["title"] + i["guid"]).lower()]
                if not hit:
                    raise SystemExit(f"no feed item matches {match!r}")
                it = hit[0]
            else:
                it = items[min(episode, len(items) - 1)]
            info.update(title=it["title"], description=it["description"],
                        audio_url=it["audio_url"], guid=it["guid"])
            audio_url = it["audio_url"]
        else:
            audio_url = src
    info["audio_url"] = audio_url
    ext = os.path.splitext(audio_url.split("?", 1)[0])[1].lower()
    ext = ext if ext in AUDIO_EXT else ".mp3"
    dest = os.path.join(work, "download_A" + ext)
    rp.download(audio_url, dest)
    return dest, info


@contextlib.contextmanager
def whisper_lock(enabled=True):
    """One Whisper job at a time on the box, 2 threads (project rule)."""
    if not enabled:
        yield
        return
    os.environ.setdefault("PAD_WHISPER_THREADS", "2")
    with open("/tmp/whisper.lock", "w") as f:
        fcntl.flock(f, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(f, fcntl.LOCK_UN)


def load_words(path):
    d = json.load(open(path))
    words = [tuple(w[:3]) for w in (d["words"] if isinstance(d, dict) else d)]
    dur = d.get("duration") if isinstance(d, dict) else None
    return words, float(dur or (words[-1][1] if words else 0.0))


_SUSPECT_RE = re.compile(r"SUSPECT '([^']*)': .*?(\d+(?:\.\d+)?)s-(\d+(?:\.\d+)?)s")


def parse_suspects(log_text):
    """The detector prints single-vote suspects it did not cut ("SUSPECT 'x': ...
    123.4s-170.0s (46s) — not cut"); detect_ad_blocks returns them only
    sometimes, so read the log. -> [(start, end, label)]"""
    out = []
    for m in _SUSPECT_RE.finditer(log_text):
        out.append((float(m.group(2)), float(m.group(3)), "suspect (not cut): " + m.group(1)))
    return out


def guess_type(block, slots, restarts):
    """Suggestion only. 'inserted' when a second-download diff slot overlaps the
    block; otherwise no guess (host-read vs inserted is the marker's call)."""
    for s in slots:
        ov = min(block[1], s["end"]) - max(block[0], s["start"])
        if ov > 0.5 * min(block[1] - block[0], s["end"] - s["start"]):
            return "inserted", "overlaps a slot that differs between two downloads"
    return "", ""


def make_proposals(blocks, slots, restarts, suspects=()):
    props = []
    for k, b in enumerate(sorted(blocks)):
        t, why = guess_type(b, slots, restarts)
        props.append({"id": f"p{k + 1}", "source": "pipeline", "start": round(float(b[0]), 2),
                      "end": round(float(b[1]), 2), "label": str(b[2]) if len(b) > 2 else "",
                      "type_guess": t, "type_reason": why})
    n = len(props)
    for s in slots:  # differing slots the pipeline did not block
        if not any(min(p["end"], s["end"]) - max(p["start"], s["start"]) > 0 for p in props):
            n += 1
            props.append({"id": f"p{n}", "source": "slot-diff", "start": round(s["start"], 2),
                          "end": round(s["end"], 2), "label": "slot diff (not in pipeline blocks)",
                          "type_guess": "inserted", "type_reason": "differs between two downloads"})
    for (a0, a1, why) in suspects:  # detector saw it but did not cut it
        if not any(min(p["end"], a1) - max(p["start"], a0) > 0 for p in props):
            n += 1
            props.append({"id": f"p{n}", "source": "pipeline-suspect", "start": round(a0, 2),
                          "end": round(a1, 2), "label": why, "type_guess": "", "type_reason": ""})
    props.sort(key=lambda p: p["start"])
    return props


def build_data(meta, words, duration, blocks, slots, restarts, chapters, peaks, sil, hz=50, suspects=()):
    return {
        "meta": dict(meta, duration=round(duration, 2), tool_version=TOOL_VERSION,
                     created=time.strftime("%Y-%m-%d %H:%M:%S %Z"),
                     n_restarts=len(restarts),
                     restarts_per_hour=round(len(restarts) / duration * 3600, 1) if duration else 0),
        "words": [[round(float(w[0]), 2), round(float(w[1]), 2), w[2].strip()] for w in words],
        "gaps": C.gaps_from_words(words),
        "silences": sil,
        "restarts": [round(r, 2) for r in restarts],
        "chapters": [[round(float(t), 2), str(n)] for t, n in chapters],
        "slots": [{"start": round(s["start"], 2), "end": round(s["end"], 2)} for s in slots],
        "proposals": make_proposals(blocks, slots, restarts, suspects),
        "peaks_hz": hz, "peaks_b64": peaks,
    }


def write_package(out, data, audio_path, compact=False):
    os.makedirs(out, exist_ok=True)
    ext = os.path.splitext(audio_path)[1].lower() or ".mp3"
    if compact:
        ext = ".mp3"
        dest = os.path.join(out, "audio" + ext)
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", audio_path, "-ac", "1", "-b:a", "64k",
                        "-write_xing", "0", dest], check=True)
        data["meta"]["audio_note"] = "re-encoded 64 kbps mono CBR; clock may differ by up to ~50 ms"
    else:
        dest = os.path.join(out, "audio" + ext)
        if not (os.path.exists(dest) and os.path.samefile(dest, audio_path)):
            if os.path.exists(dest):
                os.remove(dest)
            try:
                os.link(audio_path, dest)
            except OSError:
                shutil.copyfile(audio_path, dest)
    data["meta"]["audio"] = "audio" + ext
    with open(dest, "rb") as f:
        data["meta"]["audio_sha1_first_mb"] = hashlib.sha1(f.read(1 << 20)).hexdigest()
    with open(os.path.join(out, "review_data.json"), "w") as f:
        json.dump(data, f, separators=(",", ":"))
    tpl = open(os.path.join(HERE, "review_template.html"), encoding="utf-8").read()
    blob = json.dumps(data, separators=(",", ":")).replace("</", "<\\/")
    html = tpl.replace("/*__DATA__*/null", blob)
    with open(os.path.join(out, "index.html"), "w", encoding="utf-8") as f:
        f.write(html)
    shutil.copyfile(os.path.join(HERE, "serve.py"), os.path.join(out, "serve.py"))
    return os.path.join(out, "index.html")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("source", help="audio file, audio URL, or feed URL")
    ap.add_argument("--out", help="package directory (default ./marking-<slug>)")
    ap.add_argument("--title")
    ap.add_argument("--episode", type=int, default=0, help="feed: Nth newest item (0 = newest)")
    ap.add_argument("--match", help="feed: pick the item whose title/guid contains this text")
    ap.add_argument("--description-file", help="show notes text (sponsor names help the detector)")
    ap.add_argument("--second", help="second download of the same episode (file or URL)")
    ap.add_argument("--redownload", action="store_true",
                    help="download the same URL a second time for the dynamic-slot diff")
    ap.add_argument("--transcript", help="existing transcript.json ({words:[[s,e,text]],duration})")
    ap.add_argument("--second-transcript", help="existing transcript.json for --second")
    ap.add_argument("--pipeline", help="path to run_pipeline.py (default: this repo's)")
    ap.add_argument("--compact", action="store_true", help="re-encode audio to 64k mono (smaller)")
    ap.add_argument("--no-whisper-lock", action="store_true")
    ap.add_argument("--no-detect", action="store_true", help="skip the detector (candidates only)")
    a = ap.parse_args(argv)

    rp = load_pipeline(a.pipeline)
    out = os.path.abspath(a.out or ("marking-" + slug(a.title or os.path.basename(a.source))))
    work = os.path.join(out, "work")
    os.makedirs(work, exist_ok=True)
    audio, info = resolve_source(a.source, work, rp, a.episode, a.match)
    title = a.title or info["title"] or os.path.basename(audio)
    desc = open(a.description_file).read() if a.description_file else info["description"]
    print(f"[mark] audio: {audio}", file=sys.stderr)

    def transcribe(path, tdir, given):
        if given:
            return load_words(given)
        with whisper_lock(not a.no_whisper_lock):
            words, dur = rp.ensure_transcript(path, tdir)
        return words, dur

    words, duration = transcribe(audio, os.path.join(work, "transcript"), a.transcript)

    slots = []
    second = a.second
    if not second and a.redownload and info["audio_url"]:
        second = os.path.join(work, "download_B" + os.path.splitext(audio)[1])
        rp.download(info["audio_url"], second)
    if second:
        if re.match(r"https?://", second):
            dest = os.path.join(work, "download_B" + (os.path.splitext(second.split("?")[0])[1] or ".mp3"))
            rp.download(second, dest)
            second = dest
        wb, _ = transcribe(second, os.path.join(work, "transcript_B"), a.second_transcript)
        sys.path.insert(0, os.path.join(HERE, "..", "..", "pipeline"))
        import slot_align
        res = slot_align.align_words([list(w) for w in words], [list(w) for w in wb])
        slots = res["slots"]
        print(f"[mark] slot diff: {len(slots)} slots, differing-token rate {res['differing_token_rate']}",
              file=sys.stderr)

    blocks, suspects = [], []
    if not a.no_detect:
        sponsors = rp.extract_sponsors(desc or "")
        silences = rp.find_silences(audio, work, min_dur=0.8)
        try:
            chapters = rp._merge_chapters([(ms / 1000.0, t) for ms, t in rp.read_chapters(audio)], [])
        except Exception:
            chapters = []
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            blocks, _ = rp.detect_ad_blocks(words, sponsors, silences, audio, chapters)
        sys.stderr.write(buf.getvalue())
        suspects = parse_suspects(buf.getvalue())
        print(f"[mark] pipeline proposed {len(blocks)} blocks (+{len(suspects)} low-confidence suspects)",
              file=sys.stderr)
    try:
        chap = [(ms / 1000.0, t) for ms, t in rp.read_chapters(audio)]
    except Exception:
        chap = []

    restarts, rdur = M.restart_times(audio)
    print(f"[mark] mp3 restarts: {len(restarts)}"
          + (f" ({len(restarts) / rdur * 3600:.1f}/h)" if rdur else " (not a clean MP3)"), file=sys.stderr)
    x = C.decode_mono8k(audio)
    db = C.energy_db(x)
    meta = {"id": slug(title) + "-" + hashlib.sha1((audio + title).encode()).hexdigest()[:6],
            "title": title, "source": a.source, "audio_url": info["audio_url"],
            "pipeline": "main a9289be (all flags off)" if not a.pipeline else a.pipeline,
            "second_download": bool(second)}
    data = build_data(meta, words, duration or len(x) / 8000.0, blocks, slots, restarts, chap,
                      C.peaks_b64(db), C.silences_from_db(db), suspects=suspects)
    idx = write_package(out, data, audio, a.compact)
    print(f"[mark] package: {out}\n[mark] open: {idx}\n[mark] or: python3 {os.path.join(out, 'serve.py')}",
          file=sys.stderr)
    return out


if __name__ == "__main__":
    main()
