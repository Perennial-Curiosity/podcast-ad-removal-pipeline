"""MP3 encoder-restart ("splice") frame finder, stdlib only.

Same algorithm as PR #17 (`_mp3_restart_times` in pipeline/run_pipeline.py,
flag PAD_MP3_SPLICE_SNAP): a separately encoded MP3 piece starts with an empty
bit reservoir, so the first frame after a splice has main_data_begin == 0 right
after a frame whose main_data_begin was >= 100 bytes. Header walk only, no
decode. Returns ([], 0.0) for anything that is not a clean Layer III stream.
Kept tool-local so the marking helper does not depend on PR #17 being merged.
"""
_BR = {1: (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320),
       2: (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160)}
_SR = {3: (44100, 48000, 32000), 2: (22050, 24000, 16000), 0: (11025, 12000, 8000)}


def _hdr(b, o):
    if o + 4 > len(b) or b[o] != 0xFF or (b[o + 1] & 0xE0) != 0xE0:
        return None
    ver = (b[o + 1] >> 3) & 3
    layer = (b[o + 1] >> 1) & 3
    bri = (b[o + 2] >> 4) & 15
    sri = (b[o + 2] >> 2) & 3
    if ver == 1 or layer != 1 or bri in (0, 15) or sri == 3:
        return None
    mpeg1 = ver == 3
    br = _BR[1 if mpeg1 else 2][bri] * 1000
    sr = _SR[ver][sri]
    flen = (144 if mpeg1 else 72) * br // sr + ((b[o + 2] >> 1) & 1)
    return flen, (1152 if mpeg1 else 576), sr, mpeg1, not (b[o + 1] & 1)


def _skip_id3(b, o):
    if b[o:o + 3] == b"ID3" and o + 10 <= len(b):
        sz = ((b[o + 6] & 127) << 21) | ((b[o + 7] & 127) << 14) | \
             ((b[o + 8] & 127) << 7) | (b[o + 9] & 127)
        return o + 10 + sz + (10 if b[o + 5] & 0x10 else 0)
    return o


def restart_times(path, mdb_min=100, cluster_s=1.0):
    try:
        with open(path, "rb") as f:
            b = f.read()
    except (OSError, TypeError):
        return [], 0.0
    n = len(b)
    o = _skip_id3(b, 0)
    t = 0.0
    junk = frames = 0
    prev = None
    out = []
    while o + 4 <= n:
        h = _hdr(b, o)
        if h is not None and o + h[0] + 4 <= n and _hdr(b, o + h[0]) is None \
                and b[o + h[0]:o + h[0] + 3] not in (b"TAG", b"ID3"):
            h = None
        if h is None:
            if b[o:o + 3] == b"ID3":
                o2 = _skip_id3(b, o)
                if o2 > o:
                    o = o2
                    continue
            if b[o:o + 3] == b"TAG" and n - o == 128:
                break
            o += 1
            junk += 1
            continue
        flen, spf, sr, mpeg1, crc = h
        p = o + 4 + (2 if crc else 0)
        if p + 2 > n or flen <= 0:
            break
        mdb = ((b[p] << 1) | (b[p + 1] >> 7)) if mpeg1 else b[p]
        if mdb == 0 and prev is not None and prev >= mdb_min:
            if not out or t - out[-1] > cluster_s:
                out.append(round(t, 3))
        prev = mdb
        frames += 1
        t += spf / sr
        o += flen
    if frames < 100 or junk > 0.05 * n:
        return [], 0.0
    return out, t
