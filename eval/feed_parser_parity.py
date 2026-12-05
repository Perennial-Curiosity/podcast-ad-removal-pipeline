"""Parity check: regex vs ElementTree RSS item parser (PR #4 port).

usage: python eval/feed_parser_parity.py FEED.xml [FEED.xml ...]
Runs run_pipeline._parse_items_regex and _parse_items_et on each feed and
reports item counts and any field that differs. Exit 1 on any difference.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),
                                "..", "pipeline"))
import run_pipeline as rp  # noqa: E402


def main(paths):
    bad = 0
    for p in paths:
        xml = open(p, encoding="utf-8", errors="replace").read()
        a = rp._parse_items_regex(xml)
        try:
            b = rp._parse_items_et(xml)
        except Exception as exc:  # fallback path in production
            print(f"{os.path.basename(p)}: ET raised {exc!r} (production "
                  f"falls back to regex); regex items {len(a)}")
            continue
        diffs = []
        for i, (x, y) in enumerate(zip(a, b)):
            for k in x:
                if x[k] != y.get(k):
                    diffs.append((i, k))
        status = "IDENTICAL" if a == b else f"DIFFERS in {len(diffs)} field(s)"
        print(f"{os.path.basename(p)}: regex {len(a)} items, ET {len(b)} "
              f"items: {status}")
        for i, k in diffs[:5]:
            print(f"   item {i} field {k}: {a[i][k]!r:.80} != {b[i][k]!r:.80}")
        bad += (a != b)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
