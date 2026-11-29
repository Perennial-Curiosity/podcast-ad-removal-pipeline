"""Feature library (pipeline's own _bumper_features) for DAI siblings + map JSONs."""
import json, os, sys, glob, time
sys.path.insert(0, '/workspace/pad-bumper/pipeline')
import numpy as np, run_pipeline as rp
H = os.path.dirname(os.path.abspath(__file__))
gt = json.load(open('/workspace/podcast-ad-removal-pipeline/eval_work/real_audio_gt/dai/gt/gt.json'))
sibs = json.load(open(H + '/sibs/sibs.json'))
maps = {2: {}, 6: {}}; cpu = {}
for slug, v in sibs.items():
    d = f'{H}/lib/{slug}'; os.makedirs(d, exist_ok=True)
    feats = []
    for k, s in enumerate(v['sibs']):
        out = f'{d}/sib{k}.npz'
        if not os.path.exists(out):
            c0 = time.process_time(); F = rp._bumper_features(s['path']); cpu[out] = (time.process_time() - c0, len(F) * 0.2)
            np.savez_compressed(out, F=F)
        feats.append(out)
    for n in maps: maps[n][gt[slug]['audio']] = feats[:n]
for n, m in maps.items(): json.dump(m, open(f'{H}/libmap_n{n}.json', 'w'), indent=1)
tot = sum(c for c, _ in cpu.values()); dur = sum(d for _, d in cpu.values())
print('feature CPU', round(tot, 1), 's for', round(dur / 3600, 2), 'h ->', round(tot / max(dur / 3600, 1e-9), 2), 'CPU-s per audio hour')
