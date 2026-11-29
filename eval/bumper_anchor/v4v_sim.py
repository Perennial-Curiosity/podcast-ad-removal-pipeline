"""Apply the straddle snap offline to fix2-densest V4V blocks; report added/removed seconds."""
import json, os, sys, re, ast
sys.path.insert(0, '/workspace/pad-bumper/pipeline')
import run_pipeline as rp
rp.log = lambda *a, **k: None
os.environ['PAD_BUMPER_LIBRARY_MAP'] = os.path.dirname(os.path.abspath(__file__)) + '/libmap_all.json'
man = {h['id']: h for h in json.load(open('/workspace/pad-dataset/data/hosts/manifest.json'))}
rows = {}
for l in open('/workspace/podcast-ad-removal-pipeline/eval_work/rebase_gates/fix2-densest/v4v.log'):
    m = re.match(r"^(\S+) (\{'n_blocks'.*?\}) (\[.*\])$", l.strip())
    if m and m.group(1) in man: rows[m.group(1)] = ast.literal_eval(m.group(3))
cache = {}
for move in (20.0, 5.0):
    for use_self in (True, False):
        rp.BUMPER_MAX_MOVE_S = move
        add = 0; moved = 0
        for hid, blocks in rows.items():
            key = (hid, use_self)
            if key not in cache: cache[key] = rp._bumper_runs(man[hid]['path'], use_self=use_self)
            nb = rp._bumper_straddle_snap([tuple(b) for b in blocks], cache[key])
            for a, b in zip(blocks, nb):
                d = (b[1] - b[0]) - (a[1] - a[0])
                if d: moved += 1; add += d; print(f'   move{move} self{int(use_self)} {hid} {a[0]:.1f}-{a[1]:.1f} -> {b[0]:.1f}-{b[1]:.1f}')
        print(f'V4V move<={move} self={use_self}: {moved} blocks changed, net {add:+.1f} s')
