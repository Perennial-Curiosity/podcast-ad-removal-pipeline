"""Exp 24 step 0: candidate-type presence within 1 s of every true edge (SB all-24, stable-5, owner 286/287).
Baseline = main a9289be outputs (SB out/pr14_main, owner ab_pr14_main.json). Writes step0_edges.json."""
import os, sys, json, subprocess, bisect, importlib.util
os.environ.setdefault('PAD_SOUNDCHANGE_HOP', '0.25'); os.environ['WHISPER_LOCAL_ONLY'] = '1'
import numpy as np
sys.path.insert(0, '/workspace/sb25'); import sb_score as S
sys.path.insert(0, '/workspace/pad-novelty/eval/owner_ab'); import owner_score2 as OS
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import mdbzero as MZ
spec = importlib.util.spec_from_file_location('rpm', '/workspace/wt-pr9-eval/main_a9289be_run_pipeline.py')
rp = importlib.util.module_from_spec(spec); sys.modules['rpm'] = rp; spec.loader.exec_module(rp)
OUT = os.path.dirname(os.path.abspath(__file__)); CACHE = OUT + '/cache'; os.makedirs(CACHE, exist_ok=True)
STABLE = set(json.load(open('/workspace/sb25/stable.json')))
O = '/workspace/podcast-ad-removal-pipeline/eval_work/owner/'

def decode(mp3):
    r = subprocess.run(['ffmpeg', '-v', 'quiet', '-threads', '1', '-i', mp3, '-ac', '1', '-ar', '16000', '-f', 'f32le', '-'], capture_output=True)
    return np.frombuffer(r.stdout, np.float32)

def cands(key, mp3, words):
    cp = f'{CACHE}/{key}.json'
    if os.path.exists(cp): return json.load(open(cp))
    words = sorted(words); C = {k: [] for k in ('sent', 'gap03', 'gap05', 'gap08', 'sil', 'cp', 'mp3')}
    for a, b in zip(words, words[1:]):
        g = (a[1], max(a[1], b[0])); L = b[0] - a[1]
        if a[2].strip()[-1:] in '.?!': C['sent'].append(g)
        for th, k in ((0.3, 'gap03'), (0.5, 'gap05'), (0.8, 'gap08')):
            if L >= th: C[k].append(g)
    au = decode(mp3); fr = 160; n = len(au) // fr
    db = 10 * np.log10(np.mean(au[:n * fr].reshape(n, fr) ** 2, 1) + 1e-10)
    th = np.percentile(db, 10) + 3.0; low = db < th; i = 0
    while i < n:
        if low[i]:
            j = i
            while j < n and low[j]: j += 1
            if j - i >= 20: C['sil'].append((i * 0.01, j * 0.01))
            i = j
        else: i += 1
    F = rp._spec_per_second(au, hop=0.25); c = rp._soundchange_curve(F)
    if c is not None:
        thr = np.percentile(c, 95); W = 4
        for k in range(W, len(c) - W):
            if c[k] >= thr and c[k] == c[k - W:k + W + 1].max(): C['cp'].append((k * 0.25 + 0.125,) * 2)
    C['mp3'] = [(t, t) for t in MZ.restarts(MZ.frames(mp3))]
    C['dur'] = len(au) / 16000.0
    json.dump(C, open(cp, 'w')); return C

def dist(iv, t):
    if not iv: return 9e9
    s = [a for a, b in iv]; k = bisect.bisect(s, t); best = 9e9
    for j in range(max(0, k - 2), min(len(iv), k + 2)):
        a, b = iv[j]; best = min(best, 0.0 if a <= t <= b else min(abs(t - a), abs(t - b)))
    return best

rows = []
def add(ep, setname, kind, side, t, blk_edge, err, C):
    r = dict(ep=ep, set=setname, kind=kind, side=side, t=round(t, 2), matched=err is not None,
             err=None if err is None else round(err, 2), block_edge=blk_edge, dur=C['dur'])
    for k in ('sent', 'gap03', 'gap05', 'gap08', 'sil', 'cp', 'mp3'): r['d_' + k] = round(min(dist(C[k], t), 999), 2)
    r['dens'] = {k: len(C[k]) / C['dur'] for k in ('sent', 'gap03', 'gap05', 'gap08', 'cp', 'mp3')}
    r['dens']['sil_cov'] = sum(b - a for a, b in C['sil']) / C['dur']
    rows.append(r)

# SB all-24 (labels = SponsorBlock, i.e. baked/host-read segments of the YouTube cut)
_, det = S.run('pr14_main')
for x in S.L['episodes']:
    i = x['episode_id']
    if i not in det: continue
    w = [tuple(v[:3]) for v in json.load(open(f'/workspace/sb25/ep/{i}/transcript.json'))['words']]
    C = cands('sb_' + i, f'/workspace/sb25/ep/{i}/original.mp3', w); d = det[i]
    m = {li: (bi, s, e) for li, bi, s, e in d['matched']}
    for li, l in enumerate(d['labs']):
        bi = m.get(li); blk = d['blocks'][bi[0]] if bi else None
        add(i, 'stable' if i in STABLE else 'sb', 'sb_label', 's', l['start'], blk[0] if blk else None, bi[1] if bi else None, C)
        add(i, 'stable' if i in STABLE else 'sb', 'sb_label', 'e', l['end'], blk[1] if blk else None, bi[2] if bi else None, C)
    print(i[:40], len(d['labs']), flush=True)

# owner truth
ab = json.load(open(O + 'ab_pr14_main.json'))
for n in ('286', '287'):
    words, _ = rp.ensure_transcript(O + f'u{n}.mp3', O + f'u{n}_work/transcript')
    C = cands('own_' + n, O + f'u{n}.mp3', [tuple(v[:3]) for v in words])
    bl = [(b[0], b[1]) for b in ab['u' + n]]
    for g in OS.truth(n):
        c = [b for b in bl if min(b[1], g[1]) - max(b[0], g[0]) >= 0.5 * (g[1] - g[0])]
        b = min(c, key=lambda b: abs(b[0] - g[0]) + abs(b[1] - g[1])) if c else None
        if g[0] > 0.5: add('u' + n, 'owner', g[3], 's', g[0], b[0] if b else None, (b[0] - g[0]) if b else None, C)
        add('u' + n, 'owner', g[3], 'e', g[1], b[1] if b else None, (b[1] - g[1]) if b else None, C)
    print('owner', n, flush=True)
json.dump(rows, open(OUT + '/step0_edges.json', 'w'), indent=0)
print('DONE', len(rows))
