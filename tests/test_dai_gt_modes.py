import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "eval"))
from dai_gt_modes import gt_for_mode, merge_spans


def test_merge_spans_gap():
    assert merge_spans([(10, 20), (24, 30), (40, 50)], gap=6) == [(10, 30), (40, 50)]


def test_modes():
    supp = {"ads": [{"start": 0, "end": 18}], "borderline": [{"start": 100, "end": 120}]}
    diff = [(20, 50)]
    assert gt_for_mode(diff, supp, "diff") == [(20.0, 50.0)]
    assert gt_for_mode(diff, supp, "diff+supp") == [(0.0, 50.0)]
    assert gt_for_mode(diff, supp, "diff+supp+borderline") == [(0.0, 50.0), (100.0, 120.0)]
    assert gt_for_mode(diff, None, "diff+supp") == [(20.0, 50.0)]
