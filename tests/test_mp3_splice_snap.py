"""Exp 25: PAD_MP3_SPLICE_SNAP (MP3 encoder-restart / splice snap)."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import run_pipeline as rp

FR_S = 1152 / 44100.0  # MPEG-1 Layer III 128 kbps 44.1 kHz frame


def frame(mdb, mpeg1=True):
    """One CBR frame with the given main_data_begin and zero payload."""
    if mpeg1:
        hdr = bytes([0xFF, 0xFB, 0x90, 0x00])            # 128 kbps, 44.1 kHz, no CRC
        flen = 144 * 128000 // 44100
        side = bytes([(mdb >> 1) & 0xFF, (mdb & 1) << 7])
    else:
        hdr = bytes([0xFF, 0xF3, 0x80, 0x00])            # MPEG-2 64 kbps, 22.05 kHz
        flen = 72 * 64000 // 22050
        side = bytes([mdb & 0xFF, 0])
    return hdr + side + bytes(flen - 6)


def write_mp3(tmp_path, restart_frames, n=4000, id3=True, mpeg1=True, name="a.mp3"):
    body = b"".join(frame(0 if k in restart_frames or k == 0 else 200 if mpeg1 else 150, mpeg1)
                    for k in range(n))
    if id3:
        body = b"ID3\x03\x00\x00\x00\x00\x00\x10" + bytes(16) + body
    p = tmp_path / name
    p.write_bytes(body)
    return str(p)


def t_of(k, spf=FR_S):
    return round(k * spf, 3)


def test_flag_default_off():
    assert os.environ.get("PAD_MP3_SPLICE_SNAP") is None
    assert rp.MP3_SPLICE_SNAP is False


def test_restart_times_mpeg1_with_id3(tmp_path):
    p = write_mp3(tmp_path, {1000, 2000})
    times, dur = rp._mp3_restart_times(p)
    assert times == [t_of(1000), t_of(2000)]
    assert abs(dur - 4000 * FR_S) < 1e-6


def test_restart_times_mpeg2(tmp_path):
    p = write_mp3(tmp_path, {500}, n=1000, mpeg1=False)
    times, _ = rp._mp3_restart_times(p)
    assert times == [t_of(500, 576 / 22050.0)]


def test_restarts_clustered_within_1s(tmp_path):
    p = write_mp3(tmp_path, {1000, 1010, 1030, 1100})   # 1010 is 0.26 s after 1000
    times, _ = rp._mp3_restart_times(p)
    assert t_of(1010) not in times and t_of(1000) in times and t_of(1100) in times


def test_non_mp3_and_missing_are_noop(tmp_path):
    junk = tmp_path / "x.m4a"
    junk.write_bytes(bytes(range(256)) * 4000)
    assert rp._mp3_restart_times(str(junk)) == ([], 0.0)
    assert rp._mp3_restart_times(str(tmp_path / "missing.mp3")) == ([], 0.0)
    assert rp._mp3_restart_times(None) == ([], 0.0)
    blocks = [(10.0, 50.0, "a")]
    assert rp._mp3_splice_snap_edges(blocks, str(junk)) == blocks


def test_bracket_snaps_block_to_segment():
    # restarts 100 / 220: block 130-219 overlaps the segment with IoU 0.74
    out = rp._mp3_splice_snap_edges([(130.0, 219.0, "x")], None,
                                    restarts=[100.0, 220.0], duration=3600.0)
    assert out == [(100.0, 220.0, "x")]


def test_low_iou_and_long_segment_untouched():
    assert rp._mp3_splice_snap_edges([(100.0, 130.0)], None, restarts=[90.0, 250.0],
                                     duration=3600.0) == [(100.0, 130.0)]
    # segment longer than SEG_MAX (300 s)
    assert rp._mp3_splice_snap_edges([(100.0, 400.0)], None, restarts=[90.0, 410.0],
                                     duration=3600.0) == [(100.0, 400.0)]


def test_min_move_keeps_close_edges():
    out = rp._mp3_splice_snap_edges([(100.4, 180.0)], None, restarts=[100.0, 200.0],
                                    duration=3600.0)
    assert out == [(100.4, 200.0)]    # start moved 0.4 s < MINMOVE 1 s: kept


def test_dense_file_is_noop():
    R = [i * 100.0 for i in range(20)]           # 20 restarts in 1800 s = 40/h
    assert rp._mp3_splice_snap_edges([(130.0, 199.0)], None, restarts=R,
                                     duration=1800.0) == [(130.0, 199.0)]


def test_never_crosses_neighbour():
    blocks = [(50.0, 104.0), (130.0, 219.0)]
    out = rp._mp3_splice_snap_edges(blocks, None, restarts=[100.0, 220.0], duration=3600.0)
    assert out[0] == (50.0, 104.0)
    assert out[1][0] >= 104.5 and out[1][1] == 220.0


def test_single_edge_mode_off_by_default_and_on(monkeypatch):
    blocks = [(130.0, 300.0)]
    assert rp._mp3_splice_snap_edges(blocks, None, restarts=[110.0], duration=3600.0) == blocks
    monkeypatch.setenv("PAD_MP3_SPLICE_SINGLE_W", "30")
    assert rp._mp3_splice_snap_edges(blocks, None, restarts=[110.0], duration=3600.0) == [(110.0, 300.0)]


def test_end_to_end_file(tmp_path, monkeypatch):
    monkeypatch.setenv("PAD_MP3_SPLICE_MAX_PER_H", "100")  # short synthetic file
    p = write_mp3(tmp_path, {1000, 2000})       # segment 26.1-52.2 s
    out = rp._mp3_splice_snap_edges([(30.0, 52.0, "ad")], p)
    assert out == [(t_of(1000), 52.0, "ad")]    # end 0.2 s off: < MINMOVE
