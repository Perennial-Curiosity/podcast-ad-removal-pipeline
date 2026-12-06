"""tools/marking: review-package builder, candidates, MP3 restarts, truth export, Range server, page."""
import json
import os
import shutil
import subprocess
import sys
import threading
import urllib.request

import pytest

ROOT = os.path.join(os.path.dirname(__file__), "..")
TOOLS = os.path.join(ROOT, "tools", "marking")
sys.path.insert(0, TOOLS)
sys.path.insert(0, os.path.join(ROOT, "eval"))
import candidates as C  # noqa: E402
import export_truth as X  # noqa: E402
import mark_prep as MP  # noqa: E402
import mp3_restarts as M  # noqa: E402
import score_segments as SS  # noqa: E402

CHROME = shutil.which("google-chrome") or shutil.which("chromium") or shutil.which("chromium-browser")
NODE = shutil.which("node")
HAS_FFMPEG = shutil.which("ffmpeg") is not None


def frame(mdb):
    hdr = bytes([0xFF, 0xFB, 0x90, 0x00])
    flen = 144 * 128000 // 44100
    return hdr + bytes([(mdb >> 1) & 0xFF, (mdb & 1) << 7]) + bytes(flen - 6)


def test_mp3_restarts_and_non_mp3(tmp_path):
    p = tmp_path / "a.mp3"
    p.write_bytes(b"".join(frame(0 if k in (0, 1000, 2000) else 200) for k in range(4000)))
    t, dur = M.restart_times(str(p))
    fr = 1152 / 44100.0
    assert t == [round(1000 * fr, 3), round(2000 * fr, 3)] and abs(dur - 4000 * fr) < 1e-6
    junk = tmp_path / "x.bin"
    junk.write_bytes(bytes(range(256)) * 4000)
    assert M.restart_times(str(junk)) == ([], 0.0)
    assert M.restart_times(str(tmp_path / "none.mp3")) == ([], 0.0)


def test_mp3_restarts_match_pipeline_pr17_algorithm_shape(tmp_path):
    # clustering: restarts < 1 s apart count once
    p = tmp_path / "b.mp3"
    p.write_bytes(b"".join(frame(0 if k in (500, 510, 900) else 200) for k in range(2000)))
    t, _ = M.restart_times(str(p))
    assert len(t) == 2


WORDS = [(0.0, 0.4, " Hello"), (0.5, 0.9, " there."), (2.0, 2.4, " Now"), (2.45, 2.9, " an"),
         (3.4, 3.8, " ad"), (3.85, 4.2, " today.")]


def test_gaps_and_silences_and_peaks():
    g = C.gaps_from_words(WORDS)
    # sentence break after 'there.' (gap 0.9-2.0), pause 2.9-3.4 (0.5 s), sentence break after 'today.'? last word, no gap
    assert [0.9, 2.0, 1] in g and [2.9, 3.4, 0] in g
    assert all(not (x[2] == 0 and x[1] - x[0] < 0.3) for x in g)
    import numpy as np
    db = np.full(1000, -20.0, dtype=np.float32)
    db[300:480] = -90.0
    sil = C.silences_from_db(db)
    assert sil and abs(sil[0][0] - 3.0) < 0.02 and abs(sil[0][1] - 4.8) < 0.02
    b64 = C.peaks_b64(db, hz=50)
    pk = C.decode_peaks(b64)
    assert len(pk) == 500 and pk[0] > 150 and pk[200] == 0


def test_parse_suspects_and_proposals():
    s = MP.parse_suspects("[20:55:52]   SUSPECT 'brand-orphan:plus': brand-orphan 238.4s-308.4s (70s) \u2014 not cut (single vote)")
    assert s == [(238.4, 308.4, "suspect (not cut): brand-orphan:plus")]
    props = MP.make_proposals([(10.0, 40.0, "url"), (100.0, 130.0, "x")],
                              [{"start": 12.0, "end": 38.0}, {"start": 400.0, "end": 430.0}], [],
                              suspects=[(238.4, 308.4, "sus"), (105.0, 120.0, "inside block")])
    by = {p["start"]: p for p in props}
    assert by[10.0]["type_guess"] == "inserted" and by[100.0]["type_guess"] == ""
    assert any(p["source"] == "slot-diff" and p["start"] == 400.0 for p in props)
    assert any(p["source"] == "pipeline-suspect" for p in props)
    assert not any(p["start"] == 105.0 for p in props)       # overlaps an existing block
    assert [p["start"] for p in props] == sorted(p["start"] for p in props)


def test_export_formats_match_repo_truth_formats(tmp_path):
    exp = {"meta": {"episode": "ep1"}, "generic": {"ep1": {"ads": [[10.0, 40.0, "A"], [100.0, 130.5, "B"]]}},
           "mapped": {"ep1": [{"label": "A", "kind": "dynamic", "owner": [10.0, 40.0], "mapped": [10.0, 40.0],
                               "n_match": [0, 0], "ad_type": "inserted", "boundary_uncertainty_s": [0.5, None]}]}}
    g = X.convert(exp, "generic")
    p = tmp_path / "truth.json"
    p.write_text(json.dumps(g))
    assert SS.load_generic_gt(str(p)) == {"ep1": [(10.0, 40.0), (100.0, 130.5)]}
    m = X.convert(exp, "owner_mapped")
    for k in ("label", "kind", "owner", "mapped", "n_match"):       # owner_mapped.json schema
        assert k in m["ep1"][0]


def synth_package(tmp_path, with_audio=True):
    audio = tmp_path / "in.mp3"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=300:duration=12",
                    "-ac", "1", "-b:a", "64k", str(audio)], check=True)
    x = C.decode_mono8k(str(audio))
    db = C.energy_db(x)
    words = [(i * 0.5, i * 0.5 + 0.4, " w%d%s" % (i, "." if i % 5 == 4 else "")) for i in range(22)]
    words[3] = (1.5, 1.9, " </script>")
    data = MP.build_data({"id": "synth-1", "title": "Synthetic </script> title", "second_download": False},
                         words, 12.0, [(2.0, 6.0, "url"), (8.0, 11.0, "cta")], [], [3.2], [], C.peaks_b64(db), C.silences_from_db(db))
    out = tmp_path / "pkg"
    MP.write_package(str(out), data, str(audio))
    return out


@pytest.mark.skipif(not HAS_FFMPEG, reason="needs ffmpeg")
def test_write_package_is_self_contained(tmp_path):
    out = synth_package(tmp_path)
    html = (out / "index.html").read_text()
    assert "/*__DATA__*/null" not in html and "Synthetic" in html
    assert (out / "audio.mp3").exists() and (out / "serve.py").exists()
    d = json.loads((out / "review_data.json").read_text())
    assert d["meta"]["audio"] == "audio.mp3" and d["proposals"][0]["start"] == 2.0 and d["restarts"] == [3.2]
    # embedded data must not be able to close the script tag early
    body = html.split("const D = ", 1)[1].split("(function(){", 1)[0]
    assert "</script>" not in body
    # idempotent re-run into the same directory (hardlinked audio)
    MP.write_package(str(out), d, str(out / "audio.mp3"))


@pytest.mark.skipif(not HAS_FFMPEG, reason="needs ffmpeg")
def test_range_server_serves_partial_content(tmp_path):
    out = synth_package(tmp_path)
    import serve as SV
    from http.server import ThreadingHTTPServer
    cwd = os.getcwd()
    os.chdir(out)
    try:
        srv = ThreadingHTTPServer(("127.0.0.1", 0), SV.H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{srv.server_address[1]}/audio.mp3"
        full = urllib.request.urlopen(url).read()
        req = urllib.request.Request(url, headers={"Range": "bytes=100-199"})
        r = urllib.request.urlopen(req)
        assert r.status == 206 and r.read() == full[100:200]
        assert r.headers["Content-Range"] == f"bytes 100-199/{len(full)}"
        srv.shutdown()
    finally:
        os.chdir(cwd)


@pytest.mark.skipif(not (CHROME and NODE and HAS_FFMPEG), reason="needs chrome, node, ffmpeg")
def test_page_selftest_and_keyboard_flow(tmp_path):
    out = synth_package(tmp_path)
    r = subprocess.run([CHROME, "--headless=new", "--no-sandbox", "--disable-gpu", "--allow-file-access-from-files",
                        "--virtual-time-budget=4000", "--dump-dom", f"file://{out}/index.html?selftest"],
                       capture_output=True, text=True, timeout=90)
    assert "SELFTEST OK" in r.stdout, r.stdout[-500:]
    r = subprocess.run([NODE, os.path.join(TOOLS, "e2e_check.mjs"), CHROME, f"{out}/index.html"],
                       capture_output=True, text=True, timeout=120)
    res = json.loads(r.stdout.strip().splitlines()[-1])
    failed = [k for k, v in res["checks"].items() if not v]
    assert not failed, (failed, res["errors"])
    assert res["errors"] == []
