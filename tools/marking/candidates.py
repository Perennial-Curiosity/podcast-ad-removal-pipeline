"""Candidate edge points and waveform peaks for the marking helper (no Whisper)."""
import base64
import subprocess

import numpy as np

SENT_END = ".?!"


def gaps_from_words(words, min_gap=0.3):
    """Inter-word gaps worth offering as edge points: every sentence break
    (word ends in . ? ! or ... ) plus any pause >= min_gap seconds.
    Returns [[gap_start, gap_end, is_sentence_break], ...] (seconds)."""
    out = []
    ws = sorted(words, key=lambda w: (w[0], w[1]))
    for a, b in zip(ws, ws[1:]):
        g0, g1 = float(a[1]), max(float(a[1]), float(b[0]))
        sent = 1 if a[2].strip()[-1:] in SENT_END else 0
        if sent or g1 - g0 >= min_gap:
            out.append([round(g0, 2), round(g1, 2), sent])
    return out


def decode_mono8k(path):
    r = subprocess.run(["ffmpeg", "-v", "error", "-threads", "1", "-i", path, "-ac", "1",
                        "-ar", "8000", "-f", "s16le", "-"], capture_output=True, check=True)
    return np.frombuffer(r.stdout, dtype="<i2").astype(np.float32) / 32768.0


def energy_db(x, sr=8000, frame_s=0.01):
    f = int(sr * frame_s)
    n = len(x) // f
    if n == 0:
        return np.zeros(0, np.float32)
    return 10 * np.log10(np.mean(x[:n * f].reshape(n, f) ** 2, axis=1) + 1e-10)


def silences_from_db(db, frame_s=0.01, min_s=0.2, margin_db=3.0):
    """Runs >= min_s below (10th percentile + margin_db): [[start, end], ...]."""
    if len(db) == 0:
        return []
    low = db < np.percentile(db, 10) + margin_db
    out, i, n = [], 0, len(db)
    while i < n:
        if low[i]:
            j = i
            while j < n and low[j]:
                j += 1
            if (j - i) * frame_s >= min_s:
                out.append([round(i * frame_s, 2), round(j * frame_s, 2)])
            i = j
        else:
            i += 1
    return out


def peaks_b64(db, hz=50, frame_s=0.01):
    """Waveform summary: one byte per 1/hz s = max 10 ms level in that bin,
    scaled -80..0 dB -> 0..255. Returns base64 text."""
    per = max(1, int(round(1.0 / (hz * frame_s))))
    n = len(db) // per
    if n == 0:
        return ""
    m = db[:n * per].reshape(n, per).max(axis=1)
    q = np.clip((m + 80.0) / 80.0 * 255.0, 0, 255).astype(np.uint8)
    return base64.b64encode(q.tobytes()).decode("ascii")


def decode_peaks(b64):
    return np.frombuffer(base64.b64decode(b64), dtype=np.uint8)
