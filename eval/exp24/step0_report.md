## Candidate presence within 1 s of true edges (chance = expected rate at a random time)

| set | edges | sent | gap03 | gap05 | gap08 | sil | cp | mp3 |
|---|---|---|---|---|---|---|---|---|
| SB all-24 (all labels) | 204 | 63% (38%) | 60% (35%) | 44% (18%) | 21% (5%) | 50% (18%) | 24% (9%) | 20% (2%) |
| stable-5 | 46 | 67% (33%) | 72% (34%) | 57% (20%) | 35% (6%) | 57% (20%) | 17% (9%) | 0% (0%) |
| owner all | 32 | 72% (63%) | 75% (38%) | 53% (21%) | 34% (9%) | 44% (23%) | 12% (8%) | 22% (2%) |
| owner host-read | 20 | 65% (63%) | 60% (38%) | 35% (21%) | 15% (9%) | 15% (23%) | 0% (8%) | 0% (2%) |
| owner inserted (dynamic) | 12 | 83% (63%) | 100% (38%) | 83% (21%) | 67% (9%) | 92% (23%) | 33% (8%) | 58% (2%) |

sent = sentence break (.?! then gap); gapNN = inter-word gap >= 0.NN s; sil = energy silence >= 0.2 s; cp = log-mel change-point peak (top 5%, 0.25 s hop); mp3 = MP3 encoder-restart frame (main_data_begin 0 after >= 100).

## Main (a9289be) edge errors by direction

| set | matched edges | <=1 s | over-extended >1 s | under-extended >1 s | median over | median under |
|---|---|---|---|---|---|---|
| SB all-24 (all labels) | 148 | 38 | 57 | 53 | 16.2 | 18.6 |
| stable-5 | 34 | 6 | 10 | 18 | 19.1 | 5.2 |
| owner all | 29 | 8 | 13 | 8 | 11.3 | 3.3 |
| owner host-read | 20 | 5 | 7 | 8 | 6.9 | 3.3 |
| owner inserted (dynamic) | 9 | 3 | 6 | 0 | 18.4 | - |

## Ceiling for a sentence-level edge scan (edges main misses by > 1 s)

| set | edges > 1 s | truth inside scan window & <= 20 s move | ...and sentence break <= 1 s of truth | ...or any gap >= 0.3 s <= 1 s |
|---|---|---|---|---|
| SB all-24 (all labels) | 110 | 62 | 28 | 36 |
| stable-5 | 28 | 21 | 14 | 17 |
| owner all | 21 | 16 | 7 | 13 |
| owner host-read | 15 | 13 | 6 | 10 |
| owner inserted (dynamic) | 6 | 3 | 1 | 3 |

SB all-24: within-1 s now 25.7% of 148 matched edges; perfect sentence-level scan ceiling 44.6%.
Owner: within-1 s now 27.6% of 29; ceiling 51.7%.
SB matched-edge |err| distribution: <=1 s 26%, 1-2 s 8%, 2-5 s 11%, 5-20 s 23%, >20 s 32%.
Owner matched-edge |err|: <=1 s 28%, 1-2 s 14%, 2-5 s 14%, 5-20 s 28%, >20 s 17%.

## MP3 restart frames vs owner edges

- u286 dynamic e truth 20.0: nearest mp3 restart 0.09 s; main err None
- u286 host_read s truth 869.36: nearest mp3 restart 115.36 s; main err 8.96
- u286 host_read e truth 972.36: nearest mp3 restart 218.36 s; main err 25.02
- u286 dynamic s truth 1379.9: nearest mp3 restart 0.1 s; main err -0.42
- u286 dynamic e truth 1414.8: nearest mp3 restart 7.93 s; main err 16.63
- u286 host_read s truth 1966.76: nearest mp3 restart 15.02 s; main err -6.87
- u286 host_read e truth 2075.8: nearest mp3 restart 39.56 s; main err -1.53
- u286 dynamic s truth 2382.7: nearest mp3 restart 0.86 s; main err -11.31
- u286 dynamic e truth 2411.9: nearest mp3 restart 7.43 s; main err 11.04
- u286 host_read s truth 2916.72: nearest mp3 restart 18.9 s; main err -25.6
- u286 host_read e truth 3024.72: nearest mp3 restart 126.9 s; main err 1.28
- u286 dynamic s truth 3551.7: nearest mp3 restart 0.04 s; main err None
- u286 dynamic e truth 3582.0: nearest mp3 restart 0.14 s; main err None
- u286 host_read s truth 4011.8: nearest mp3 restart 74.08 s; main err 1.16
- u286 host_read e truth 4111.82: nearest mp3 restart 10.09 s; main err 3.28
- u286 host_read s truth 5109.88: nearest mp3 restart 199.59 s; main err 3.89
- u286 host_read e truth 5214.88: nearest mp3 restart 94.59 s; main err 0.72
- u287 dynamic e truth 29.4: nearest mp3 restart 391.82 s; main err 41.56
- u287 host_read s truth 949.06: nearest mp3 restart 164.79 s; main err -10.8
- u287 host_read e truth 1074.06: nearest mp3 restart 56.26 s; main err -18.47
- u287 dynamic s truth 1543.0: nearest mp3 restart 0.42 s; main err -20.19
- u287 dynamic e truth 1572.6: nearest mp3 restart 29.18 s; main err -0.13
- u287 host_read s truth 1860.62: nearest mp3 restart 45.95 s; main err 0.27
- u287 host_read e truth 1899.64: nearest mp3 restart 20.39 s; main err -0.06
- u287 dynamic s truth 2623.2: nearest mp3 restart 0.04 s; main err -20.2
- u287 dynamic e truth 2652.4: nearest mp3 restart 23.48 s; main err -0.34
- u287 host_read s truth 2769.92: nearest mp3 restart 94.04 s; main err -0.54
- u287 host_read e truth 2839.92: nearest mp3 restart 43.84 s; main err 4.24
- u287 host_read s truth 3651.92: nearest mp3 restart 51.1 s; main err 1.21
- u287 host_read e truth 3702.92: nearest mp3 restart 64.88 s; main err -0.47
- u287 host_read s truth 4558.76: nearest mp3 restart 58.78 s; main err 6.44
- u287 host_read e truth 4659.76: nearest mp3 restart 94.86 s; main err -2.72

## MP3 restart frames by SB show (edges within 1 s / edges; restart events per hour)

- security: 0/52 edges; 1.3 restarts/h; within-1s of a main edge? matched 42
- lex: 0/8 edges; 0.0 restarts/h; within-1s of a main edge? matched 6
- huberman: 35/64 edges; 6.6 restarts/h; within-1s of a main edge? matched 50
- vergecast: 1/24 edges; 14.0 restarts/h; within-1s of a main edge? matched 8
- 99pi: 0/6 edges; 0.0 restarts/h; within-1s of a main edge? matched 6
- modern: 3/32 edges; 136.9 restarts/h; within-1s of a main edge? matched 26
- acquired: 0/8 edges; 0.0 restarts/h; within-1s of a main edge? matched 2
- unsubscribe: 1/10 edges; 70.8 restarts/h; within-1s of a main edge? matched 8

## MP3 restart snap ceiling (episodes with <= 20 restarts/h)

- SB all-24: 114 matched edges in sparse-restart episodes; 78 miss by >1 s; 0 have a restart frame within 1 s of truth and truth within 20 s of the main edge
- owner: 0 matched edges in sparse-restart episodes; 0 miss by >1 s; 0 have a restart frame within 1 s of truth and truth within 20 s of the main edge

Edges with a restart frame within 1 s of truth: 47 | main matched: 37 | main already <=1 s: 21 | main >1 s: [('huberman-lab', 'e', -79.1, 6.4), ('huberman-lab', 'e', 26.7, 6.4), ('huberman-lab', 's', 53.9, 9.3), ('huberman-lab', 'e', -78.6, 4.6), ('huberman-lab', 's', -26.8, 4.6), ('vergecast-wh', 's', -112.2, 14.3), ('modern-wisdo', 'e', 2.4, 344.5), ('modern-wisdo', 'e', -19.5, 47.2), ('unsubscribe-', 's', 1.1, 70.8), ('huberman-lab', 's', 64.9, 10.2), ('huberman-lab', 's', 38.2, 10.2), ('huberman-lab', 's', -32.4, 8.7), ('huberman-lab', 's', 27.2, 4.9), ('u286', 's', -11.31, 33.2), ('u287', 's', -20.19, 47.3), ('u287', 's', -20.2, 47.3)]
