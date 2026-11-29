# Bumper-anchor notes (Experiment 19) — started 2026-11-29 12:45 CT
- Worktree /workspace/pad-bumper, branch grok/bumper-anchor off grok/music-bed 2046780. Scripts/results in eval_work/bumper/.
- Baseline (mb-v3 == PR #6, flag off): DAI 77.3/100/-10.30, mean|start| 14.26 |end| 5.28, 34 edges.
- Plan: (1) repeat-segment (self-similarity) finder on DAI A audio; (2) prevalence near GT edges; (3) oracle/realistic snap; (4) pipeline flag PAD_BUMPER_ANCHOR (off); (5) gates.
## 12:58 CT checkpoint
- Siblings: 2 neighbour episodes per DAI show fetched via iTunes feed (bumper/sibs/, sibs.json). Scripts: bumper/repeats.py (log-mel 48b @5Hz, CMN, 3 s z-norm windows, diag-consistent runs), anchors.py (self + cross runs -> runs_dai.json), oracle.py.
- Within-episode repeats near DAI edges: ~none (shows play a sting once per break). Cross-episode: mostly REPEATED ADS (same DAI campaign in sibling eps: Indicator HubSpot r=.99, Science Vs, Crime Junkie Mint) + NPR "Stay tuned for the following announcements" line (Up First 55.2, Throughline 205/1110 run start == GT start) + Daily Show outro.
- Big DAI start errors are mostly GT artifacts (same-fill earlier ads in the break): Today Explained -84.7, Athletic -35.4/-19.7, Science Vs -40.3 (+27.3 end: Petivity ad after GT end). Prof G 647 -19.9 and Radiolab end -18.8 are real.
- Prevalence v1 (24 interior GT edges): anchor within 5 s = 25-38% depending on threshold; chance baseline not yet computed. Next: merge same-lag runs + frame-level edge refinement, chance baseline, realistic snap sim on mb-v3 preds.
## 13:12 CT checkpoint
- refine_runs (merge same-lag, frame-level edges, c=mean frame corr) -> runs_dai_v2.json. Edge precision when present: Daily Show outro end 1983.6 vs GT 1983.8; Prof G repeated BambooHR 648.0 vs 647.0; Crime Junkie Mint 645.4 vs 643.5.
- Prevalence: 10/24 interior DAI GT edges have a repeat-run edge within 5 s (c>=0.6) vs chance 2.6/24.
- snap_sim.py: ORACLE (pick anchor nearest GT within W of pred) W=5: start -10.15 |s| 13.83; W=40: start -7.77 |s| 11.56 |e| 3.66. Typed/nearest realistic rules: no gain or worse (inside-run END anchors truncate pods, e.g. Science Vs 2056->2041).
- snap_sim2.py straddle rule (run straddling an edge: mostly inside -> extend to cover; mostly outside -> trim to exclude), c>=0.6: start -10.15, |s| 14.26->13.85, |e| 5.28->5.25, <=2s 35->38%, F1/recall unchanged. Small.
- Large DAI start errors (Today Explained -84.7, Athletic -35/-20, Science Vs -40) are GT artifacts (same-fill ads) -> no anchor can fix them against this GT.
- Fetching 6 siblings/show (fetch_sibs6.log) to test whether more library helps.
## 13:20 CT checkpoint
- Pipeline code in /workspace/pad-bumper (commit 5767041 WIP): PAD_BUMPER_ANCHOR=1, library via PAD_BUMPER_LIBRARY dir or PAD_BUMPER_LIBRARY_MAP json; straddle rule, max move 20 s; called after final _snap_block_edges. 95 tests pass.
- 6 siblings/show fetched; features built by pipeline fn (bumper/lib/, libmap_n2/n6.json); V4V/spliced library = other raw host eps of same show (bumper/lib_hosts, libmap_all.json).
- verify_pipe.py reproduces sim exactly for n2. n6 on mb-v3 DAI preds: start -10.30->-10.18, |s| 14.26->13.83, |e| 5.28->5.07, median 2.69->2.23, <=2s 35->38%; F1/R unchanged. Excluding 5 GT-artifact edges: start +0.37->+0.17, |s| 4.80->4.60, |e| 3.91->3.59, <=2s 41->45%. 10 edges moved: 8 better, 2 slightly worse (+ Science Vs artifact end). genre_n6.txt.
- CPU: 14.4 CPU-s/audio-h (2-ep library), 22.3 (6-ep), incl. ffmpeg decode.
- Gates ba-v1 launched 13:05 (frozen /workspace/rebase/frozen/ba-v1, log /workspace/rebase/ba-v1.log, results rebase_gates/ba-v1).
## 13:30 CT checkpoint (after interruption)
- ba-v1 gates: snap/blab/batch1/v4v finished, phase 2 (batch2, DAI) never ran (job died). V4V clean FP 1.71% -> 1.81% (1.11/h same): straddle-extend grew 'duplicate' FP blocks via SELF repeats (value4value, doerfelverse) -> FAIL.
- Added PAD_BUMPER_SELF (default 1) and PAD_BUMPER_MAX_MOVE env to pipeline (uncommitted). v4v_sim.py offline: move<=20 self: +68.9 s on 7 blocks; library-only move<=20: +12.4 s/2 blocks; library-only move<=5: +2.1 s/1 block.
- Next: DAI genre_report for move {20,5} x self {1,0}; pick variant; rerun gates as ba-v2.
## 13:40 CT checkpoint
- ba-v1 gates DID finish: batch1 44.6, b2n 40.3, b2b 50.8/+4.65, DAI 77.3/100/-10.18 (|s| 13.83), BLAB 39.2, snap 5.44/8.78/4.86 (all = base) ; V4V 1.81% (FAIL, base 1.71%), 1.11/h.
- DAI variants (variants.txt): library-only + move<=5 keeps the gain: start -10.18, |s| 13.83, |e| 5.14, median 2.23, <=2s 38%; no-artifact |e| 3.66.
- Defaults now library-only, max move 5 s (commit on grok/bumper-anchor). Gates ba-v2 launched 13:40 (frozen/ba-v2).
