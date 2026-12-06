import json, numpy as np, collections
R = json.load(open('step0_edges.json'))
K = ['sent', 'gap03', 'gap05', 'gap08', 'sil', 'cp', 'mp3']
def chance(r, k):
    d = r['dens']
    if k == 'sil': return min(1, d['sil_cov'] + 2 * d['sil_cov'])  # rough
    return min(1.0, 2.0 * d[k])  # point process approx: P(event within +-1s)
groups = collections.OrderedDict()
groups['SB all-24 (all labels)'] = [r for r in R if r['set'] in ('sb', 'stable')]
groups['stable-5'] = [r for r in R if r['set'] == 'stable']
groups['owner all'] = [r for r in R if r['set'] == 'owner']
groups['owner host-read'] = [r for r in R if r['set'] == 'owner' and r['kind'] == 'host_read']
groups['owner inserted (dynamic)'] = [r for r in R if r['set'] == 'owner' and r['kind'] == 'dynamic']
L = []
L.append('## Candidate presence within 1 s of true edges (chance = expected rate at a random time)\n')
L.append('| set | edges | ' + ' | '.join(K) + ' |'); L.append('|---' * (len(K) + 2) + '|')
for g, rs in groups.items():
    cells = []
    for k in K:
        hit = np.mean([r['d_' + k] <= 1.0 for r in rs]) * 100
        ch = np.mean([chance(r, k) for r in rs]) * 100
        cells.append(f'{hit:.0f}% ({ch:.0f}%)')
    L.append(f'| {g} | {len(rs)} | ' + ' | '.join(cells) + ' |')
L.append('\nsent = sentence break (.?! then gap); gapNN = inter-word gap >= 0.NN s; sil = energy silence >= 0.2 s; cp = log-mel change-point peak (top 5%, 0.25 s hop); mp3 = MP3 encoder-restart frame (main_data_begin 0 after >= 100).\n')
# errors: over / under extension on matched baseline edges
L.append('## Main (a9289be) edge errors by direction\n')
L.append('| set | matched edges | <=1 s | over-extended >1 s | under-extended >1 s | median over | median under |'); L.append('|---|---|---|---|---|---|---|')
for g, rs in groups.items():
    m = [r for r in rs if r['matched']]
    def over(r): return (r['side'] == 's' and r['err'] < -1) or (r['side'] == 'e' and r['err'] > 1)
    def under(r): return (r['side'] == 's' and r['err'] > 1) or (r['side'] == 'e' and r['err'] < -1)
    ok = [r for r in m if abs(r['err']) <= 1]; ov = [r for r in m if over(r)]; un = [r for r in m if under(r)]
    md = lambda x: round(float(np.median([abs(r['err']) for r in x])), 1) if x else '-'
    L.append(f'| {g} | {len(m)} | {len(ok)} | {len(ov)} | {len(un)} | {md(ov)} | {md(un)} |')
# semantic ceiling: bad edges (>1s) whose truth is within scan window of block edge and has a sentence break within 1s
L.append('\n## Ceiling for a sentence-level edge scan (edges main misses by > 1 s)\n')
L.append('| set | edges > 1 s | truth inside scan window & <= 20 s move | ...and sentence break <= 1 s of truth | ...or any gap >= 0.3 s <= 1 s |'); L.append('|---|---|---|---|---|')
for g, rs in groups.items():
    bad = [r for r in rs if r['matched'] and abs(r['err']) > 1]
    def inwin(r):
        mv = r['t'] - r['block_edge']  # move needed
        if abs(mv) > 20: return False
        if r['side'] == 's': return -45 <= mv <= 30
        return -30 <= mv <= 45
    w = [r for r in bad if inwin(r)]; ws = [r for r in w if r['d_sent'] <= 1]; wg = [r for r in w if r['d_sent'] <= 1 or r['d_gap03'] <= 1]
    L.append(f'| {g} | {len(bad)} | {len(w)} | {len(ws)} | {len(wg)} |')
allm = [r for r in groups['SB all-24 (all labels)'] if r['matched']]
cur = np.mean([abs(r['err']) <= 1 for r in allm]) * 100
bad = [r for r in allm if abs(r['err']) > 1]
fix = [r for r in bad if abs(r['t'] - r['block_edge']) <= 20 and r['d_sent'] <= 1]
L.append(f'\nSB all-24: within-1 s now {cur:.1f}% of {len(allm)} matched edges; perfect sentence-level scan ceiling {100*(len(allm)-len(bad)+len(fix))/len(allm):.1f}%.')
own = [r for r in groups['owner all'] if r['matched']]; bo = [r for r in own if abs(r['err']) > 1]; fo = [r for r in bo if abs(r['t'] - r['block_edge']) <= 20 and r['d_sent'] <= 1]
L.append(f'Owner: within-1 s now {100*np.mean([abs(r["err"])<=1 for r in own]):.1f}% of {len(own)}; ceiling {100*(len(own)-len(bo)+len(fo))/len(own):.1f}%.')
# error size distribution
e = np.array([abs(r['err']) for r in allm])
L.append(f'SB matched-edge |err| distribution: <=1 s {np.mean(e<=1)*100:.0f}%, 1-2 s {np.mean((e>1)&(e<=2))*100:.0f}%, 2-5 s {np.mean((e>2)&(e<=5))*100:.0f}%, 5-20 s {np.mean((e>5)&(e<=20))*100:.0f}%, >20 s {np.mean(e>20)*100:.0f}%.')
eo = np.array([abs(r['err']) for r in own])
L.append(f'Owner matched-edge |err|: <=1 s {np.mean(eo<=1)*100:.0f}%, 1-2 s {np.mean((eo>1)&(eo<=2))*100:.0f}%, 2-5 s {np.mean((eo>2)&(eo<=5))*100:.0f}%, 5-20 s {np.mean((eo>5)&(eo<=20))*100:.0f}%, >20 s {np.mean(eo>20)*100:.0f}%.')
# owner per-edge mp3
L.append('\n## MP3 restart frames vs owner edges\n')
for r in groups['owner all']:
    L.append(f"- u{r['ep'][1:]} {r['kind']} {r['side']} truth {r['t']}: nearest mp3 restart {r['d_mp3']} s; main err {r['err']}")
open('step0_report.md', 'w').write('\n'.join(L) + '\n'); print('\n'.join(L))
