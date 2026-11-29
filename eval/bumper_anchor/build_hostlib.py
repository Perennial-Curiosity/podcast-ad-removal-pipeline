"""Show library for V4V hosts + spliced batches: other episodes of the same show (raw host audio)."""
import json, os, sys, glob, time
sys.path.insert(0, '/workspace/pad-bumper/pipeline')
import numpy as np, run_pipeline as rp
H = os.path.dirname(os.path.abspath(__file__)); DATA = '/workspace/pad-dataset/data'
man = json.load(open(DATA + '/hosts/manifest.json'))
os.makedirs(H + '/lib_hosts', exist_ok=True)
feat = {}
for h in man:
    out = f"{H}/lib_hosts/{h['id']}.npz"
    if not os.path.exists(out):
        np.savez_compressed(out, F=rp._bumper_features(h['path']))
    feat[h['id']] = (h['show'], out)
m = {}
for h in man:
    m[h['path']] = [p for i, (sh, p) in feat.items() if sh == h['show'] and i != h['id']]
for b in ('batch1', 'batch2'):
    for d in sorted(glob.glob(f'{DATA}/spliced/{b}/synth-*')):
        meta = json.load(open(d + '/meta.json')); hid = meta['host']
        sh = feat[hid][0] if hid in feat else hid.split('-')[0]
        m[d + '/audio.mp3'] = [p for i, (s2, p) in feat.items() if s2 == sh and i != hid]
dai = json.load(open(H + '/libmap_n6.json')) if os.path.exists(H + '/libmap_n6.json') else {}
m.update(dai)
json.dump(m, open(H + '/libmap_all.json', 'w'), indent=1)
print(len(m), 'entries;', sum(1 for v in m.values() if v), 'with library')
