# Owner-GT check for Experiments 19/20 (Unsubscribe 286/287)

1. Download two copies (A, B) of each episode from the feed
   (`podcasts.yaml` `unsubscribe`) and A/B-diff them
   (`eval_work/real_audio_gt/dai/audio_align.py`, the DAI-set tool) to get
   the dynamic slots on the A clock. Our A copies and slots are in
   `gt_slots_A.json` (sha256 per file; another download gets other fills
   and other times, so re-diff it).
2. Library: `../build_library.py --out LIB unsub-283.mp3 ...` (other
   episodes of the show), then a map JSON `{"unsub-286_A.mp3": [...npz]}`.
3. `run_owner.py LABEL PIPELINE --audio-dir ... --work-dir ... --desc ...`
   with flags via env, then `score_owner.py WORK/pred_LABEL.json`.

The SponsorBlock 25-episode set is not in the repo (TESTS.md: local
working files), so it was not run.
