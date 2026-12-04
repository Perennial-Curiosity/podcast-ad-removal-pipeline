# DAI supplemental ground truth (Experiment 18)

The DAI-diff GT (`eval_work/real_audio_gt/dai/gt/gt.json`) marks the stretches that
differ between two downloads of the same episode. It is exact where it fires, but it
cannot see ads that got the **same fill in both downloads** or are **baked in**
(host-read or produced spots like Dell, Google Workspace, Tremfya). Those count as
false positives under diff-only scoring, so precision and the start-bias gate on
the DAI set are unfair.

`gt_supplemental.json` adds those ads as a **separate layer**. It never edits `gt.json`.
A tracked copy lives at `eval/data/dai_gt_supplemental.json`. The harness reads
`eval_work/real_audio_gt/dai/gt/gt_supplemental.json`.

## Format

```json
{
  "version": 1,
  "method": "...",
  "audio_side": "A",
  "episodes": {
    "<slug>": {
      "ads":        [{"start": 584.3, "end": 601.86, "label": "Google Workspace",
                      "confidence": "high", "reason": "...", "edge_source": "word/word"}],
      "borderline": [{"start": ..., "end": ..., "label": "...", "confidence": "borderline", "reason": "..."}]
    }
  }
}
```

- Times are seconds on the **A-side** audio, the only side `run_dai_eval.py` scores.
- `ads`: spans that are clearly ads from the transcript text. Each one has a sponsor
  cue ("brought to you by", "support for the show comes from", "is supported by") or
  is a produced spot, plus a URL, promo code or legal/Rx tail.
- `borderline`: funder credits, network self-promo and podcast promos. These are
  not scored by default.
- `edge_source` is `<start>/<end>`. `word` means the edge is the first or last word
  timestamp ±0.3 s. `cp` means the edge was moved to a log-mel change-point peak
  (≥ p90 of the episode's curve) within 3 s, on the gap side of the word.

## How the spans were found

The A-side transcripts were read around and between every diff slot, every pipeline
block and false positive (PR #5/#6/#7 labels), and every ad-cue word. The anchor
phrases (start/end words, label, reason) are in `eval/build_dai_supp_gt.py`. It reads
the cached words and change-point curves from `eval_work/novelty/trim_data_sc-v3.pkl`.

## Scoring modes

These live in `eval/dai_gt_modes.py` and run as
`run_dai_eval.py --gt-mode diff|diff+supp|diff+supp+borderline`:

| mode | GT |
|---|---|
| `diff` | gt.json only (the existing gate) |
| `diff+supp` | gt.json ∪ supplemental `ads` |
| `diff+supp+borderline` | also the `borderline` spans (sensitivity check only) |

In the union, spans that overlap or have a gap of **≤ 6 s** are merged into one
break. This matches the diff GT, where one slot is one ad pod. The silent or jingle
gaps between back-to-back spots ran 4–6 s. Merging is what lets a detector block
that covers a whole pod count as one TP and not 1 FP + 3 FN.

Standalone rescoring of saved predictions:
`python eval/dai_gt_modes.py --dai-dir eval_work/real_audio_gt/dai LABEL ...`
