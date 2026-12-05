"""Tests for the PR #1 / PR #4 leftovers (EVAL_LOG Experiment 23).

Everything here is behind a flag that defaults off; the flag-off tests pin
main's behaviour.
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import run_pipeline as rp  # noqa: E402


def _words(text, t0=0.0, step=0.5):
    return [(t0 + i * step, t0 + i * step + 0.4, w)
            for i, w in enumerate(text.split())]


# ---- flags default off ----------------------------------------------------

def test_flags_default_off():
    assert rp.DUP_EVIDENCE_GATE is False
    assert rp.PROMO_CODE_CTA is False
    assert rp.ET_PARSE_ITEMS is False


# ---- PR #1: YouTube-style sponsor extraction is already in main ----------

def test_main_has_unknown_tld_sponsor_bitbox_swiss():
    desc = ("Where to store your Bitcoin? I use a BitBox! "
            "- Get a 5% Discount with code 'ROBIN' "
            "- visit: https://bitbox.swiss/robin "
            "Also https://instagram.com/someone")
    labels = {b["label"].lower() for b in rp.extract_sponsors(desc)}
    assert "bitbox" in labels
    assert "instagram" not in labels


def test_main_url_tlds_keep_me():
    assert "me" in rp.URL_TLDS and "tools" in rp.URL_TLDS


# ---- PR #1: promo-code CTA -------------------------------------------------

def _codes(text):
    nw = rp.norm_words(_words(text))
    return [b for b, _ in rp.find_url_mentions(nw) if b.startswith("code-")]


def test_promo_code_leadins_flag_off_matches_main(monkeypatch):
    monkeypatch.setattr(rp, "PROMO_CODE_CTA", False)
    assert _codes("so use code robin today") == ["code-robin"]
    assert _codes("just use the code robin today") == []
    assert _codes("using code robin today") == []


def test_promo_code_leadins_flag_on(monkeypatch):
    monkeypatch.setattr(rp, "PROMO_CODE_CTA", True)
    assert _codes("just use the code robin today") == ["code-robin"]
    assert _codes("using code robin today") == ["code-robin"]
    assert _codes("with code robin you get a discount") == ["code-robin"]
    assert _codes("so use code robin today") == ["code-robin"]
    # Security Now tech talk (SN 1103 regression) and stopword values
    assert _codes("the code containing the bug") == []
    assert _codes("use the code downloaded earlier") == []
    assert _codes("use code of ethics here") == []


def test_promo_code_fallback_bounded():
    words = _words(" ".join(["blah"] * 200))
    seg = rp._promo_code_fallback(words, [], [150])  # anchor at 75 s
    assert seg is not None
    s, e, _ = seg
    assert abs(s - (75.0 - 45.0)) < 1e-6 and abs(e - 90.0) < 1e-6
    # too close to episode start to reach the 20 s minimum
    assert rp._promo_code_fallback(words, [], [4]) is None


# ---- PR #1: duplicate ad-evidence gate -------------------------------------

def _dup_words(repeat_phrase, ad_extra=""):
    a = _words(repeat_phrase + " " + ad_extra, t0=100.0)
    filler = _words(" ".join(f"filler{i}" for i in range(400)), t0=130.0)
    b = _words(repeat_phrase + " " + ad_extra, t0=100.0 + 400.0)
    return a + filler + b


PHRASE = ("there is no market there is no bid that is the cosmic moment "
          "we are living through right now my friend")


def test_duplicate_gate_flag_off_unchanged():
    w = _dup_words(PHRASE)
    assert rp.find_duplicate_segments(w)  # main: pet-phrase repeat -> block
    assert rp.find_duplicate_segments(w, sponsors=None)


def test_duplicate_gate_drops_pet_phrase_but_keeps_ad_copy():
    sp = [{"label": "Acme", "variants": {"acme"}}]
    assert rp.find_duplicate_segments(_dup_words(PHRASE), sponsors=sp) == []
    ad = _dup_words(PHRASE, "visit acme dot com slash robin")
    assert rp.find_duplicate_segments(ad, sponsors=sp)


# ---- PR #4: ElementTree item parser ---------------------------------------

FEED = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:psc="http://podlove.org/simple-chapters"
     xmlns:podcast="https://podcastindex.org/namespace/1.0">
<channel><title>T</title>
<item>
  <title>Ep &amp; one</title><guid isPermaLink="false">g1</guid>
  <pubDate>Mon, 01 Dec 2026 00:00:00 +0000</pubDate>
  <description><![CDATA[<p>a &amp; b <a href="https://x.com/?a=1&amp;b=2">x</a></p>]]></description>
  <enclosure url="https://cdn.example/1.mp3?x=1" length="1" type="audio/mpeg"/>
  <psc:chapters><psc:chapter start="0:10" title="Intro &amp; more"/></psc:chapters>
  <podcast:transcript url="https://t.example/1.vtt" type="text/vtt"/>
</item>
<item>
  <title>Two</title>
  <description>&lt;p&gt;plain &amp;amp; double&lt;/p&gt;</description>
  <enclosure url="https://cdn.example/2.mp3" length="1" type="audio/mpeg"/>
</item>
</channel></rss>"""


def test_et_parser_matches_regex_parser():
    a = rp._parse_items_regex(FEED)
    b = rp._parse_items_et(FEED)
    assert a == b
    assert b[0]["rss_chapters"] == [(10.0, "Intro & more")]  # PR #4 lost these
    assert b[0]["has_transcript"] and b[0]["transcript_tags"]
    assert b[1]["guid"] == "https://cdn.example/2.mp3"


def test_parse_items_default_is_regex_and_et_falls_back(monkeypatch):
    monkeypatch.setattr(rp, "ET_PARSE_ITEMS", False)
    assert rp.parse_items(FEED) == rp._parse_items_regex(FEED)
    monkeypatch.setattr(rp, "ET_PARSE_ITEMS", True)
    assert rp.parse_items(FEED) == rp._parse_items_regex(FEED)
    broken = FEED.replace("</channel></rss>", "")  # ill-formed XML
    assert rp.parse_items(broken) == rp._parse_items_regex(broken)
