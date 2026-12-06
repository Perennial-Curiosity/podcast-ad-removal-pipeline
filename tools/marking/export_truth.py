#!/usr/bin/env python3
"""Convert a review-page export (marking_<id>.json) into the repo's truth formats.

    export_truth.py marking_X.json --format generic  > truth.json
    export_truth.py marking_X.json --format owner_mapped > owner_mapped_X.json

generic      eval/groundtruth/owner_partial.json style:
             {"meta": {...}, "<episode>": {"ads": [[start, end, label], ...]}}
             (also what eval/score_segments.py --gt loads)
owner_mapped eval_work/owner/owner_mapped.json style: {"<episode>": [{"label",
             "kind": "dynamic"|"host_read", "owner": [s, e], "mapped": [s, e],
             "n_match": [0, 0]}, ...]} plus the extra fields ad_type,
             boundary_uncertainty_s, edge_confirmed, note, source. Entries of kind
             cross_promo_unsure / unset are kept here but owner_score2.truth() ignores
             them (it only reads kind == "host_read" from this file).
Rejected proposals are never in the truth; they are kept in "rejected_proposals" of
the raw export for false-positive analysis.
"""
import argparse
import json
import sys


def convert(export, fmt):
    if fmt == "generic":
        out = {"meta": dict(export["meta"], format="generic: {episode: {ads: [[start, end, label]]}}")}
        out.update(export["generic"])
        return out
    if fmt == "owner_mapped":
        return export["mapped"]
    raise ValueError(fmt)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("export")
    ap.add_argument("--format", choices=["generic", "owner_mapped"], default="generic")
    a = ap.parse_args(argv)
    json.dump(convert(json.load(open(a.export)), a.format), sys.stdout, indent=1)
    print()


if __name__ == "__main__":
    main()
