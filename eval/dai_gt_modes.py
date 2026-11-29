#!/usr/bin/env python3
"""DAI ground-truth modes (Experiment 18).

diff       : the two-download DAI-diff GT only (gt.json; exact edges, but
             blind to ads that got the same fill twice or are baked in).
diff+supp  : diff GT plus the hand-reviewed supplemental layer
             (gt_supplemental.json, "ads" entries only). Spans that overlap
             or sit within MERGE_GAP_S of each other are merged into one
             break, like a diff slot that holds several ads.
diff+supp+borderline : also adds the "borderline" entries (funder
             credits, network self-promo) for sensitivity checks.

The supplemental file never replaces gt.json. Format: see
eval/DAI_SUPPLEMENTAL_GT.md.

CLI: rescore saved predictions under every mode
    python eval/dai_gt_modes.py --dai-dir eval_work/real_audio_gt/dai LABEL [LABEL ...]
"""
import argparse
import json
import os
import sys

MERGE_GAP_S = 6.0
MODES = ("diff", "diff+supp", "diff+supp+borderline")


def load_supplemental(path):
    with open(path) as f:
        return json.load(f)


def merge_spans(spans, gap=MERGE_GAP_S):
    out = []
    for s, e in sorted(spans):
        if out and s <= out[-1][1] + gap:
            out[-1] = (out[-1][0], max(out[-1][1], e))
        else:
            out.append((s, e))
    return out


def gt_for_mode(diff_ads, supp_episode, mode):
    """diff_ads: [(start, end), ...]; supp_episode: the episode's entry in
    gt_supplemental.json (or None). Returns [(start, end), ...]."""
    if mode not in MODES:
        raise ValueError(f"unknown gt mode {mode!r}")
    spans = [(float(s), float(e)) for s, e in diff_ads]
    if mode == "diff" or not supp_episode:
        return spans
    extra = list(supp_episode.get("ads", []))
    if mode == "diff+supp+borderline":
        extra += supp_episode.get("borderline", [])
    spans += [(float(a["start"]), float(a["end"])) for a in extra]
    return merge_spans(spans)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dai-dir", required=True)
    ap.add_argument("--supp", default=None)
    ap.add_argument("labels", nargs="+")
    a = ap.parse_args()
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from score_segments import score_episode, aggregate
    gt = json.load(open(os.path.join(a.dai_dir, "gt", "gt.json")))
    supp = load_supplemental(a.supp or os.path.join(a.dai_dir, "gt", "gt_supplemental.json"))["episodes"]
    print("| label | GT mode | cov P / R / F1 (TP/FP/FN) | time P / R | start signed / abs | end signed / abs | ≤2s / ≤5s |")
    print("|---|---|---|---|---|---|---|")
    for lab in a.labels:
        pr = json.load(open(os.path.join(a.dai_dir, "results", f"{lab}_predictions.json")))
        for mode in MODES:
            rows = []
            for slug, rec in pr.items():
                if slug not in gt or not gt[slug]["ads"]:
                    continue
                g = gt_for_mode([(x[0], x[1]) for x in gt[slug]["ads"]], supp.get(slug), mode)
                rows.append(score_episode([(b[0], b[1]) for b in rec["blocks"]], g))
            ag = aggregate(rows)
            c, t, E = ag["coverage"], ag["time_based"], ag["edges"]
            print(f"| {lab} | {mode} | {100*c['precision']:.1f} / {100*c['recall']:.1f} / {100*c['f1']:.1f} ({c['tp']}/{c['fp']}/{c['fn']}) | "
                  f"{100*t['precision']:.1f} / {100*t['recall']:.1f} | {E['signed_mean_start']:+.2f} / {E['mean_abs_start']:.2f} | "
                  f"{E['signed_mean_end']:+.2f} / {E['mean_abs_end']:.2f} | {100*E['within_2s']:.0f}% / {100*E['within_5s']:.0f}% |")


if __name__ == "__main__":
    main()
