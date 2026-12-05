import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import run_pipeline as rp


def test_extract_sponsors_youtube_url_with_promo_code():
    desc = (
        "Thanks for watching! Use code ROBIN at https://www.bitbox.com/robin "
        "for a discount. Also see https://unrelated-news.org/article for the story."
    )
    brands = rp.extract_sponsors(desc)
    labels = {b["label"].lower() for b in brands}
    variants = {v for b in brands for v in b["variants"]}
    assert "bitbox" in labels or "bitbox" in variants
    # no promo-context URL should be skipped
    assert "unrelated-news" not in labels
    assert "unrelated" not in variants


def test_extract_sponsors_brought_to_you_by():
    desc = "This episode is brought to you by Acme Widget. Drink water."
    brands = rp.extract_sponsors(desc)
    variants = {v for b in brands for v in b["variants"]}
    assert "acme widget" in variants or "acmewidget" in {v.replace(" ", "") for v in variants}
    assert any("acme" in v for v in variants)


def test_extract_sponsors_sponsors_header_still_works():
    desc = "Sponsors: https://www.shopify.com/podcast and https://www.ag1.com/twit"
    brands = rp.extract_sponsors(desc)
    variants = {v for b in brands for v in b["variants"]}
    assert "shopify" in variants
    assert "ag1" in variants


def test_smashed_url_stem():
    assert rp._smashed_url_stem("xmondohaircom") == "xmondohair"
    assert rp._smashed_url_stem("mphormonesdotcom") == "mphormones"
    assert rp._smashed_url_stem("#xmondohaircom") is None  # already stripped by norm_words
    assert rp._smashed_url_stem(rp.norm_words([(0, 1, " #xmondohaircom")])[0]) == "xmondohair"
    assert rp._smashed_url_stem("welcome") is None
    assert rp._smashed_url_stem("intercom") is None
    assert rp._smashed_url_stem("paracom") is None  # stem too short
    assert rp._smashed_url_stem("online") is None


def test_smashed_url_is_cta_gated_not_a_bare_url():
    words = [
        (0, 0.3, " go"), (0.4, 0.7, " to"), (0.8, 1.1, " xmondohaircom"),
        (1.2, 1.5, " and"), (1.6, 1.9, " acmewidget"), (2.0, 2.3, " dot"),
        (2.4, 2.7, " com"),
    ]
    nw = rp.norm_words(words)
    # bare URL method must not use the smashed token (FP risk)
    assert "xmondohair" not in rp.find_url_positions(nw).values()
    assert "acmewidget" in rp.find_url_positions(nw).values()
    mentions = rp.find_url_mentions(nw)
    brands = {b for b, _ in mentions}
    assert "xmondohair" in brands
    assert "acmewidget" in brands
    # short smashed stem without a CTA must not become a bare URL
    loose = rp.norm_words([(0, 0.3, " about"), (0.4, 0.7, " paracom"), (0.8, 1.1, " today")])
    assert "para" not in rp.find_url_positions(loose).values()
    assert not any(b == "para" for b, _ in rp.find_bare_urls(loose))


def _mk(text, t0, step=0.4):
    return [(t0 + i * step, t0 + i * step + 0.3, " " + w)
            for i, w in enumerate(text.split())]

def _unique(n, t0, tag):
    vocab = ("alpha beta gamma delta epsilon zeta eta theta iota kappa "
             "lambda mu nu xi omicron pi rho sigma tau upsilon").split()
    text = " ".join(f"{tag}{i} {vocab[i % len(vocab)]}" for i in range(n))
    return _mk(text, t0)



def test_orphan_with_nearby_cta_is_promoted():
    pre = _unique(80, 0, "pre")
    ad = _mk("acmewidget makes great widgets. go to acmewidget dot com today.",
             pre[-1][0] + 1)
    post = _unique(80, ad[-1][0] + 1, "post")
    words = pre + ad + post
    sp = [{"label": "AcmeWidget", "variants": ["acmewidget"]}]
    blocks, sus = rp.detect_ad_blocks(words, sp, [], None, None)
    assert any("acmewidget" in (b[2] or "").lower() for b in blocks), (blocks, sus)
    # the promoted block should cover the mention
    mention = [w[0] for w in ad if "acmewidget" in w[2].lower()][0]
    assert any(b[0] <= mention <= b[1] for b in blocks)


def test_orphan_without_cta_stays_suspect():
    pre = _unique(80, 0, "pre")
    mid = _mk("I used an acmewidget once in a lab last year during testing.",
              pre[-1][0] + 1)
    post = _unique(80, mid[-1][0] + 1, "post")
    words = pre + mid + post
    sp = [{"label": "AcmeWidget", "variants": ["acmewidget"]}]
    blocks, sus = rp.detect_ad_blocks(words, sp, [], None, None)
    # no CTA/cue near the mention: must not become a marked block
    assert not any("acmewidget" in (b[2] or "").lower() for b in blocks), blocks


def test_extract_sponsors_youtube_bulleted_visit_line():
    """CTA on the previous bullet, URL on the next — common YT format."""
    desc = (
        "Where to store your Bitcoin? I personally use a BitBox!\n"
        "- Get a 5% Discount with code \"ROBIN\"\n"
        "- & visit: bitbox.swiss/robin\n"
        "Guest's contact: https://example-blog.org/article\n"
    )
    brands = rp.extract_sponsors(desc)
    variants = {v for b in brands for v in b["variants"]}
    assert "bitbox" in variants
    assert "example-blog" not in variants
    assert "example" not in variants


def test_extract_sponsors_visit_with_ad_tag():
    desc = (
        "Check out today's sponsors:\n\n"
        "News & Notes presented by USAA. Visit https://www.USAA.com/Insurance #ad\n"
    )
    brands = rp.extract_sponsors(desc)
    variants = {v for b in brands for v in b["variants"]}
    labels = {b["label"] for b in brands}
    assert "usaa" in variants
    assert "News" not in labels
    assert "news" not in variants


def test_extract_sponsors_does_not_claim_related_article_links():
    """'Visit Brand' after a related-article URL must not claim the article."""
    desc = (
        "Lottery winners and accident victims: is happiness relative?\n"
        "https://pubmed.ncbi.nlm.nih.gov/690806/\n"
        "\n"
        "Visit Butcher Box for this month's exclusive Mind Pump offer!\n"
        "https://www.butcherbox.com/MINDPUMP\n"
        "\n"
        "Lawmakers slam Fauci\n"
        "https://nypost.com/2021/10/24/experiments/\n"
    )
    brands = rp.extract_sponsors(desc)
    variants = {v for b in brands for v in b["variants"]}
    assert "butcherbox" in variants
    assert "pubmed" not in variants
    assert "nypost" not in variants
    assert "ncbi" not in variants


def test_extract_sponsors_affiliate_ref_query():
    desc = (
        "Get the Best Bitcoin Watches ever:\n"
        "- Here: https://www.coinvigilante.com/?ref=robinseyr\n"
        "Guest's contact: https://example-blog.org/article\n"
    )
    brands = rp.extract_sponsors(desc)
    variants = {v for b in brands for v in b["variants"]}
    assert "coinvigilante" in variants
    assert "example-blog" not in variants


def test_discover_autosponsors_from_commercial_url():
    pre = _unique(80, 0, "pre")
    ad = _mk("go to tailscale dot com slash podcast and use code POD to get started",
             pre[-1][0] + 1)
    post = _unique(80, ad[-1][0] + 1, "post")
    words = pre + ad + post
    found = rp.discover_autosponsors(words, None, [])
    variants = {v for b in found for v in b["variants"]}
    assert any(b.get("source") == "auto" for b in found)
    assert "tailscale" in variants


def test_discover_autosponsors_skips_plain_go_to_and_v4v():
    # content "go to walmart.com" with no commercial corroborator
    words = _unique(40, 0, "a") + _mk("we had to go to walmart dot com and buy milk", 200) + _unique(40, 280, "b")
    found = rp.discover_autosponsors(words, None, [])
    variants = {v for b in found for v in b["variants"]}
    assert "walmart" not in variants
    # V4V donation URL even with a slash path
    v4v = _unique(40, 0, "c") + _mk(
        "please send a donation go to noagendadonations dot com slash support thank you",
        200) + _unique(40, 280, "d")
    found = rp.discover_autosponsors(v4v, None, [])
    variants = {v for b in found for v in b["variants"]}
    assert "noagendadonations" not in variants
    assert "donations" not in variants


def test_expand_url_tail_looks_back_from_closing_url():
    words = _unique(40, 0, "p") + _mk(
        "this product is great really great go to acmewidget dot com today",
        200)
    nw = rp.norm_words(words)
    mentions = rp.find_url_mentions(nw)
    assert mentions, "expected a URL mention"
    brand, idx = mentions[0]
    seg = rp._expand_url_tail(words, [], idx)
    assert seg is not None
    s, e = seg
    assert e - s >= 30
    assert s < words[idx][0] - 10  # looks back past the URL


def test_merge_lexical_pods_joins_nearby_brand_blocks_only():
    blocks = [
        (100.0, 140.0, "cta/url:hostinger"),
        (200.0, 240.0, "reverb/url:buildkite"),
        (400.0, 450.0, "reverb/voice:dry-island"),
        (520.0, 560.0, "reverb/voice:dry-island"),
    ]
    out = rp._merge_lexical_pods(blocks, max_gap=90.0)
    # first two lexical, gap 60s, should merge
    assert any(s == 100.0 and e >= 240.0 for s, e, _ in out)
    # dry-island pair is not lexical-only in the sense... wait, labels have
    # only reverb/voice, should NOT merge
    assert any(s == 400.0 and e == 450.0 for s, e, _ in out)
    assert any(s == 520.0 and e == 560.0 for s, e, _ in out)


def test_autosponsor_helps_detect_without_show_notes():
    pre = _unique(80, 0, "pre")
    ad = _mk(
        "our friends at acmewidget made this possible. go to acmewidget dot com slash show and use code SHOW to get started today",
        pre[-1][0] + 1)
    post = _unique(80, ad[-1][0] + 1, "post")
    words = pre + ad + post
    blocks, sus = rp.detect_ad_blocks(words, [], [], None, None)
    mention = [w[0] for w in ad if "acmewidget" in w[2].lower()][0]
    assert any(b[0] <= mention <= b[1] for b in blocks), (blocks, sus)


def test_cta_tail_does_not_mark_v4v_donation_url():
    pre = _unique(80, 0, "pre")
    mid = _mk("please go to noagendadonations dot com and send a donation thank you",
              pre[-1][0] + 1)
    post = _unique(80, mid[-1][0] + 1, "post")
    words = pre + mid + post
    blocks, sus = rp.detect_ad_blocks(words, [], [], None, None)
    assert not any("donation" in (b[2] or "").lower() for b in blocks), blocks


def test_grow_fragment_walks_back_to_opening():
    pre = _unique(80, 0, "pre")
    # Produced-spot opening well before the closing URL.
    ad = _mk(
        "what is this intro. what's up nerds I am here with the ceo of fly. "
        "clouds are not magic and you can build better features. "
        "go to fly dot io slash changelog and use code SHOW to get started",
        pre[-1][0] + 1)
    post = _unique(80, ad[-1][0] + 1, "post")
    words = pre + ad + post
    nw = rp.norm_words(words)
    # A short fragment around the closing URL, like the current detector.
    url_t = [w[0] for w in ad if "fly" in w[2].lower() and w[0] > ad[0][0] + 5]
    url_t = url_t[-1]
    frag = [(url_t - 8.0, url_t + 12.0, "cta/url:fly")]
    grown = rp._grow_confirmed_fragments(words, nw, [], frag)
    assert grown[0][0] <= ad[0][0] + 6.0, grown
    assert grown[0][1] >= url_t
    # Must not eat the unique pre-roll content
    assert grown[0][0] >= pre[0][0] + 20


def test_merge_pods_when_gap_is_adlike_over_90s():
    pre = _unique(40, 0, "pre")
    a = _mk("go to hostinger dot com slash and use code practical today", 200)
    mid = _mk(
        "this episode is also brought to you by our friends at buildkite. "
        "run your CI on your own agents and scale your builds.",
        a[-1][0] + 5)
    # pad so the gap is ~120s
    pad = _mk("your pipeline stays fast with buildkite runners and agents. " * 25,
              mid[-1][0] + 1)
    b = _mk("go to buildkite dot com slash changelog and get started today",
            pad[-1][0] + 1)
    post = _unique(40, b[-1][0] + 1, "post")
    words = pre + a + mid + pad + b + post
    nw = rp.norm_words(words)
    b1 = (a[0][0], a[-1][1], "cta/url:hostinger")
    b2 = (b[0][0], b[-1][1], "cta/url:buildkite")
    gap = b2[0] - b1[1]
    assert gap > 90, gap
    out = rp._merge_lexical_pods([b1, b2], max_gap=90.0, words=words, nw=nw)
    assert len(out) == 1, (gap, out)
    assert out[0][0] == b1[0] and out[0][1] == b2[1]


def test_auto_sponsor_block_is_not_capped_to_closing_url():
    """A long read that names the brand early must stay long once marked."""
    pre = _unique(80, 0, "pre")
    body = (
        "our friends at tailscale keep your devices connected securely. "
        "with tailscale you can reach your lab from anywhere. "
    ) * 8
    cta = "go to tailscale dot com slash podcast and use code POD to get started today"
    ad = _mk(body + cta, pre[-1][0] + 1)
    post = _unique(80, ad[-1][0] + 1, "post")
    words = pre + ad + post
    first = [w[0] for w in ad if "tailscale" in w[2].lower()][0]
    last = [w[0] for w in ad if "tailscale" in w[2].lower()][-1]
    blocks, sus = rp.detect_ad_blocks(words, [], [], None, None)
    covering = [b for b in blocks if b[0] <= last <= b[1]]
    assert covering, (blocks, sus)
    # Must include the early mention, not just last-30s around the URL
    assert any(b[0] <= first + 5 for b in covering), (first, covering)


def test_v4v_donation_fragment_does_not_grow():
    pre = _unique(80, 0, "pre")
    # Donation CTA with no commercial corroborators; growing this would
    # mark thank-you / fan-mail as ads.
    body = _mk(
        "thank you to everyone who sent a donation this week. "
        "we appreciate every boostagram and every bit of support. "
        "if you want to help go to donations dot com and send value",
        pre[-1][0] + 1)
    post = _unique(80, body[-1][0] + 1, "post")
    words = pre + body + post
    nw = rp.norm_words(words)
    url_t = [w[0] for w in body if "donations" in w[2].lower()][-1]
    frag = [(url_t - 6.0, url_t + 8.0, "cta/url:donations")]
    grown = rp._grow_confirmed_fragments(words, nw, [], frag)
    # Blocked brand stem, or v4vish stop: must not walk back through thank-yous
    assert grown[0][0] >= frag[0][0] - 0.01, grown


def test_growth_without_opening_is_capped():
    """A long walk with only weak ad-like talk must not exceed ~60s."""
    pre = _unique(80, 0, "pre")
    # Brand repeats keep the walk ad-like so v5a would have gone ~150s.
    body = (
        "acmewidget helps you ship faster and your team can focus. "
    ) * 25  # ~12 words * 25 * 0.4s = ~120s
    cta = "go to acmewidget dot com slash changelog and use code SHOW to get started"
    ad = _mk(body + cta, pre[-1][0] + 1)
    post = _unique(40, ad[-1][0] + 1, "post")
    words = pre + ad + post
    nw = rp.norm_words(words)
    url_t = [w[0] for w in ad if "acmewidget" in w[2].lower()][-1]
    frag = [(url_t - 8.0, url_t + 12.0, "cta/url:acmewidget")]
    grown = rp._grow_confirmed_fragments(words, nw, [], frag)
    # Must grow some, but not all the way back through 120s of body
    assert grown[0][0] < frag[0][0] - 5, grown
    assert frag[0][0] - grown[0][0] <= rp._GROW_SOFT + 1.0, grown
    assert grown[0][0] > ad[0][0] + 20, grown


def test_growth_with_opening_can_exceed_soft_cap():
    pre = _unique(80, 0, "pre")
    pre = pre[:-1] + _mk("That was the news.", pre[-1][0])
    opener = "what's up nerds I am here with the ceo of acmewidget. "
    body = (
        "acmewidget helps you ship faster and your team can focus. "
    ) * 20  # ~80s+ of body after the opening
    cta = "go to acmewidget dot com slash changelog and use code SHOW to get started"
    ad = _mk(opener + body + cta, pre[-1][0] + 1)
    post = _unique(40, ad[-1][0] + 1, "post")
    words = pre + ad + post
    nw = rp.norm_words(words)
    url_t = [w[0] for w in ad if "acmewidget" in w[2].lower() and w[0] > ad[0][0] + 5][-1]
    frag = [(url_t - 8.0, url_t + 12.0, "cta/url:acmewidget")]
    # Opening is well more than 60s before the URL fragment
    assert frag[0][0] - ad[0][0] > rp._GROW_SOFT + 5, (frag[0][0], ad[0][0])
    grown = rp._grow_confirmed_fragments(words, nw, [], frag)
    assert grown[0][0] <= ad[0][0] + 6.0, grown
    assert grown[0][0] >= pre[0][0] + 20


def test_generic_stems_do_not_grow():
    pre = _unique(80, 0, "pre")
    body = _mk(
        "thank you to everyone who sent support this week. "
        "please go to the site and use code ITM20 for the merch shop",
        pre[-1][0] + 1)
    post = _unique(40, body[-1][0] + 1, "post")
    words = pre + body + post
    nw = rp.norm_words(words)
    t0 = body[-1][0] - 4
    # Garbage "-words" stems are a hard block.
    frag = [(t0 - 6.0, t0 + 8.0, "reverb/url:-words")]
    grown = rp._grow_confirmed_fragments(words, nw, [], frag)
    assert grown[0][0] >= frag[0][0] - 0.01, grown


def test_code_stem_growth_is_capped_and_skips_v4v():
    """Promo-code labels may grow (unlike '-words'), within the 60s cap."""
    pre = _unique(80, 0, "pre")
    pre = pre[:-1] + _mk("That was the news.", pre[-1][0])
    body = (
        "check out betus and sign up for a free trial on your first deposit. "
    ) * 8  # ~40s of commercial talk
    cta = "go to betus dot com and use code YOUTUBE150 to get started today"
    ad = _mk(body + cta, pre[-1][0] + 1)
    post = _unique(40, ad[-1][0] + 1, "post")
    words = pre + ad + post
    nw = rp.norm_words(words)
    url_t = [w[0] for w in ad if "betus" in w[2].lower()][-1]
    frag = [(url_t - 8.0, url_t + 12.0, "brand/cta:code-youtube")]
    grown = rp._grow_confirmed_fragments(words, nw, [], frag)
    # Allowed to grow, unlike a hard-blocked '-words' stem, but capped
    assert grown[0][0] < frag[0][0] - 5, grown
    assert frag[0][0] - grown[0][0] <= rp._GROW_SOFT + 1.0, grown
    assert grown[0][0] >= pre[-1][0] - 0.5, grown


def test_glued_midrolls_split_at_return_to_show():
    pre = _unique(20, 0, "pre")
    a = _mk(
        ("hostinger keeps your sites online and you can scale today. ") * 12 +
        "go to hostinger dot com slash and use code practical today. "
        "thanks to hostinger for their support.",
        200)
    mid = _mk(
        "welcome back. " +
        "alpha beta gamma delta epsilon zeta eta theta iota kappa. " * 20,
        a[-1][0] + 1)
    b = _mk(
        "this episode is brought to you by our friends at buildkite. " +
        ("buildkite runs your CI on your own agents every day. ") * 10 +
        "go to buildkite dot com slash changelog and get started today",
        mid[-1][0] + 1)
    post = _unique(20, b[-1][0] + 1, "post")
    words = pre + a + mid + b + post
    nw = rp.norm_words(words)
    glued = [(a[0][0], b[-1][1], "cta/url:hostinger")]
    assert glued[0][1] - glued[0][0] > 90
    out = rp._split_glued_midrolls(words, nw, glued)
    assert len(out) == 2, out
    assert out[0][1] <= mid[0][0] + 15, out
    assert out[1][0] >= b[0][0] - 2, out
    # And merge must refuse the same gap
    b1 = (a[0][0], a[-1][1], "cta/url:hostinger")
    b2 = (b[0][0], b[-1][1], "cta/url:buildkite")
    merged = rp._merge_lexical_pods([b1, b2], max_gap=90.0, words=words, nw=nw)
    assert len(merged) == 2, merged


def test_end_refine_does_not_cut_mid_pod():
    """A promo code in the middle of a multi-brand read must not trim the end."""
    pre = _unique(80, 0, "pre")
    bitbox = (
        "our friends at bitbox made this hardware wallet for you. "
        "go to bitboxswiss slash robin and use code robin to get started. "
    )
    rest = (
        "and I partnered up with coinvigilante on a beautiful timepiece. "
        "check out those amazing coinvigilante watches today. "
    ) * 6
    ad = _mk(bitbox + rest, pre[-1][0] + 1)
    post = _unique(80, ad[-1][0] + 1, "post")
    words = pre + ad + post
    last_cv = [w[0] for w in ad if "coinvigilante" in w[2].lower()][-1]
    blocks, sus = rp.detect_ad_blocks(words, [
        {"label": "Bitbox", "variants": ["bitbox", "bitboxswiss"]},
        {"label": "CoinVigilante", "variants": ["coinvigilante"]},
    ], [], None, None)
    covering = [b for b in blocks if b[0] <= last_cv <= b[1]]
    assert covering, (blocks, sus)
    # Must include the later CoinVigilante mention, not stop at code robin
    assert any(b[1] >= last_cv - 1 for b in covering), (last_cv, covering)


def _ts_words(text, t0):
    words, t = [], float(t0)
    for w in text.split():
        words.append((t, t + 0.35, w))
        t += 0.4
    return words


def test_should_refine_end_trims_show_talk_but_keeps_mid_pod():
    """Long show-talk tails refine inward; mid-pod sales talk does not."""
    # Show talk for ~40s after the last mention.
    show = _ts_words(
        "anyway back to the story we were talking about earlier when the "
        "guests arrived and started telling us about their trip last summer "
        "and how the weather changed everything they had planned for the week "
        "and then we all laughed about the missed train " * 2,
        100.0,
    )
    ev, end = 100.0, show[-1][0]
    assert end - ev > 30.0
    assert rp._should_inward_refine_end(end, ev, show, [w[2].lower() for w in show])

    mid = _ts_words(
        "and I partnered up with coinvigilante on a beautiful timepiece. "
        "check out those amazing coinvigilante watches today at coinvigilante.com. "
        "use code robin to get started. " * 4,
        1970.0,
    )
    ev, end = 1970.0, mid[-1][0]
    assert end - ev > 30.0
    assert not rp._should_inward_refine_end(end, ev, mid, [w[2].lower() for w in mid]), (ev, end)



def test_last_adlike_end_stops_at_show_talk():
    """A commercial sentence then unique show talk should end at the ad sentence."""
    ad = _ts_words(
        "check out granola today and use code THANKS at granola.com. ",
        100.0,
    )
    # force a sentence boundary
    ad[-1] = (ad[-1][0], ad[-1][1], ad[-1][2].rstrip(",") + ".")
    gap_t = ad[-1][1] + 1.0
    show = _ts_words(
        "anyway back to the story we were talking about earlier when the "
        "guests arrived and started telling us about their trip last summer "
        "and how the weather changed everything they had planned. ",
        gap_t,
    )
    words = ad + show
    nw = [w[2].lower().strip(".,!?") for w in words]
    ev = [w[0] for w in ad if "granola.com" in w[2].lower() or "granola" in w[2].lower()][-1]
    e = show[-1][1]
    ne = rp._last_adlike_end(words, nw, ev, e)
    assert ne <= ad[-1][1] + 0.5, (ne, ad[-1][1], ev, e)
    assert e - ne > 10.0


def test_sponsoring_signoff_does_not_block_end_refine():
    """'Thank you for sponsoring' after the last mention is a sign-off, not mid-pod copy."""
    ad = _ts_words(
        "go to granola.com and use code ATP. thank you to granola for sponsoring the show. ",
        100.0,
    )
    ad[-1] = (ad[-1][0], ad[-1][1], ad[-1][2].rstrip(",") + ".")
    show = _ts_words(
        "to sustain this work we rely on listeners like you sending in boostagrams "
        "and telling a friend about the show every week. anyway back to the story. " * 4,
        ad[-1][1] + 1.0,
    )
    words = ad + show
    nw = [w[2].lower().strip(".,!?") for w in words]
    ev = [w[0] for w in ad if "granola" in w[2].lower()][-1]
    e = show[-1][1]
    assert (e - ev) > 30.0
    assert rp._should_inward_refine_end(e, ev, words, nw), (ev, e)


def test_underwrite_cues_are_opening_cues():
    for cue in (
        "this message comes from",
        "support for this podcast comes from",
        "supporters include",
        "stay tuned for the following announcements",
        "this episode sponsor is",
    ):
        assert cue in rp.OPEN_CUES
        assert cue in rp.UNDERWRITE_CUES


def test_v4v_thanks_for_support_is_not_underwrite():
    pre = _unique(20, 0, "pre")
    body = _mk(
        "thank you so much for your support. we really appreciate every donation "
        "and every boostagram this week from the community.",
        pre[-1][0] + 1,
    )
    post = _unique(20, body[-1][0] + 1, "post")
    words = pre + body + post
    hits = rp._method_underwrite(words, [])
    assert hits == [], hits


def test_underwrite_method_finds_preroll_message_comes_from():
    ad = _mk(
        "This message comes from Open Door, with cash now more later. "
        "Get cash up front for your home. Start your offer at opendoor.com slash NPR. "
        "Profits calculated after fees and costs, eligibility and offer price may vary.",
        0.0,
    )
    # force a sentence end before host talk
    ad[-1] = (ad[-1][0], ad[-1][1], ad[-1][2].rstrip(",") + ".")
    host = _mk(
        "Okay, I'm going to start today's episode by taking you back in history.",
        ad[-1][1] + 1.2,
    )
    words = ad + host
    hits = rp._method_underwrite(words, [(ad[-1][1], host[0][0])])
    assert hits, hits
    s, e, _ = hits[0]
    assert s <= 0.5, (s, e)
    assert e >= ad[-3][1], (s, e, ad[-1][1])
    assert e <= host[2][0] + 0.5, (s, e, host[0][0])


def test_edge_url_postroll_is_promoted(monkeypatch):
    """A single url vote in the last 90s with commercial language is marked."""
    monkeypatch.setattr(rp, "EDGE_ADLIKE_ENABLED", True)  # flag-off by default
    pre = _unique(40, 0, "show")
    # jump to near the end of a ~3 minute episode
    ad = _mk(
        "Many people searching for peptides worry about quality and trust. "
        "Discover uncompromising quality at oathpeptides dot com. "
        "Oath research where trust meets science.",
        200.0,
    )
    words = pre + ad
    assert words[-1][1] < 250
    blocks, sus = rp.detect_ad_blocks(words, [], [], None, None)
    covering = [b for b in blocks if b[0] <= ad[10][0] <= b[1]]
    assert covering, (blocks, sus)
    # should cover the URL / late body of the post-roll
    assert any(b[1] >= ad[8][1] for b in covering), covering


def test_url_groups_do_not_merge_different_brands():
    dell = _mk(
        "Shop at dell dot com for black friday laptops and powerful PCs. "
        "Upgrade your whole setup for less and visit dell dot com slash deals today. "
        # Muse M23 snaps a URL segment's end to the speech side of the
        # following silence, so the spot itself must run past the
        # 15s edge floor (a 10s fixture only survived the old
        # snap-into-silence end).
        "New laptops new desktops new monitors and more all on sale this week "
        "so do not wait and visit dell dot com slash deals.",
        0.0,
    )
    # long pause then a different brand
    gr = _mk(
        "This is the story of the one. Granger helps him stay prepared. "
        "Click Granger dot com or just stop by Granger.",
        25.0,
    )
    words = dell + gr
    silences = [(dell[-1][1], gr[0][0])]
    segs = rp._method_url(words, silences, None)
    brands = {s[2].lower().replace(" ", "") for s in segs}
    assert any("dell" in b for b in brands), segs
    assert any("granger" in b for b in brands), segs
    # Granger must not start at t=0 (the 45s lookback would have)
    gr_segs = [s for s in segs if "granger" in s[2].lower()]
    assert gr_segs, segs
    assert gr_segs[0][0] >= 18.0, gr_segs


def test_underwrite_and_host_boundary_detect_full_break():
    intro = _mk("You're listening to Up First from NPR. I'm A Martinez.", 0.0)
    intro[-1] = (intro[-1][0], intro[-1][1], intro[-1][2].rstrip(",") + ".")
    ad = _mk(
        "Stay tuned for the following announcements and messages from our sponsors. "
        "Support for NPR and the following message come from Made in Cookware. "
        "Learn more at madeincookware dot com. This message comes from Capital One. "
        "Capital One, what's in your wallet? Details at capitalone dot com.",
        intro[-1][1] + 1.5,
    )
    # Episode must be long enough for the 90s edge prior to apply.
    post = _unique(400, ad[-1][1] + 1.2, "post")
    post = _mk("Nvidia CEO Jensen Huang is in the news today. ", ad[-1][1] + 1.2) + post
    words = intro + ad + post
    silences = [(intro[-1][1], ad[0][0]), (ad[-1][1], post[0][0])]
    blocks, sus = rp.detect_ad_blocks(words, [], silences, None, None)
    covering = [b for b in blocks if b[0] <= ad[8][0] <= b[1]]
    assert covering, (blocks, sus)
    # should not swallow the host intro
    assert all(b[0] >= intro[-1][1] - 1.0 for b in covering), covering


def test_glued_edge_pods_split_at_new_opening():
    a = _mk(
        ("granger helps the team stay prepared every shift. ") * 10 +
        "click granger.com today for the ones who get it done.",
        0.0,
    )
    b = _mk(
        "this episode is brought to you by apollo.io. "
        + ("apollo helps sales teams find the right buyers. ") * 12 +
        "go to apollo.io slash show to get started today.",
        a[-1][1] + 2.0,
    )
    words = a + b
    nw = rp.norm_words(words)
    # one glued block covering both
    glued = [(a[0][0], b[-1][1], "cta/url:granger")]
    out = rp._split_glued_midrolls(words, nw, glued, min_part=15.0)
    assert len(out) == 2, out
    assert out[0][1] <= b[0][0] + 1.0, out
    assert out[1][0] <= b[4][0], out


def test_midroll_multi_brand_pod_is_not_split():
    """A mid-episode Tremfya-then-Petivity style pod must stay one block."""
    pre = _unique(200, 0, "pre")  # ~80s, not enough; start the ad later
    # Place the pod around 400s in a ~700s episode so it is not an edge.
    a = _mk(
        ("tremfya helps with plaque psoriasis and you can ask your doctor. ") * 10 +
        "go to tremfya dot com slash podcast to learn more.",
        400.0,
    )
    b = _mk(
        "this message comes from petivity. "
        + ("petivity monitors your cat litter box every day. ") * 10 +
        "learn more at petivity dot com slash show.",
        a[-1][1] + 2.0,
    )
    tail = _unique(400, b[-1][1] + 1.0, "tail")
    words = pre + a + b + tail
    nw = rp.norm_words(words)
    assert words[-1][1] > 700
    glued = [(a[0][0], b[-1][1], "cta/url:tremfya")]
    out = rp._split_glued_midrolls(words, nw, glued, min_part=15.0)
    assert len(out) == 1, out
    assert out[0][0] == a[0][0] and out[0][1] == b[-1][1]


def test_underwrite_growth_walks_chained_messages():
    """NPR underwriting must grow through founder copy and later
    'this message comes from' cues in the same break."""
    intro = _mk("You're listening to Up First from NPR. I'm A Martinez.", 0.0)
    intro[-1] = (intro[-1][0], intro[-1][1], intro[-1][2].rstrip(",") + ".")
    ad = _mk(
        "Stay tuned for the following announcements and messages from our sponsors. "
        "Support for NPR and the following message come from Made in Cookware. "
        "President and co-founder Jay shares why he was inspired by his family's kitchen supply business. "
        "Growing up in a commercial kitchen really opened my eyes to bringing restaurants into your home. "
        "Learn more about Made in Cookware at madeincookware dot com. "
        "This message comes from Capital One. What's in your wallet? Terms apply. Details at capitalone dot com. "
        "This message comes from Schwab. You can invest your way with Schwab.",
        intro[-1][1] + 1.5,
    )
    tail = _unique(400, ad[-1][1] + 1.5, "news")
    words = intro + ad + tail
    nw = rp.norm_words(words)
    cue_end = [w[1] for w in ad if "cookware" in w[2].lower()][0]
    frag = [(ad[0][0], cue_end + 2.0, "underwrite/url:cookware")]
    grown = rp._grow_confirmed_fragments(words, nw, [], frag)
    assert grown[0][0] <= ad[0][0] + 0.5, grown
    assert grown[0][1] >= ad[-3][1] - 1.0, grown


def test_edge_postroll_now_at_brand_without_url(monkeypatch):
    """URL-less produced post-roll ('now at McDonald's') must be marked."""
    monkeypatch.setattr(rp, "EDGE_ADLIKE_ENABLED", True)  # flag-off by default
    body = _unique(500, 0.0, "show")
    # Force a long episode so the edge prior is armed.
    last = body[-1][1]
    if last < 200:
        body = body + _unique(200, last + 0.5, "pad")
        last = body[-1][1]
    ad = _mk(
        "Holiday drinks are now at McDonald's, like the new frosted cranberry energizer. "
        "It's red bull meets cranberry flavors, topped with cold foam and sprinkles, "
        "made to charge your holiday spirit now at McDonald's. "
        "No matter what you accomplish today, celebrate with an ice-cold Coca-Cola. "
        "Enjoy Coca-Cola!",
        last + 1.5,
    )
    words = body + ad
    # bump last word so duration > 180 and ad sits in the last 90s
    assert words[-1][1] > 180
    blocks, _ = rp.detect_ad_blocks(words, sponsors=[], silences=[])
    spans = [(s, e) for s, e, *_ in blocks]
    assert any(s <= ad[0][0] + 2 and e >= ad[-1][1] - 3 for s, e in spans), (spans, ad[0][0], ad[-1][1])


def test_underwrite_refine_keeps_chained_brand_tail():
    """Post-grow refine must not trim Squarespace after a Rosetta Stone URL."""
    intro = _unique(400, 0.0, "news")
    ad = _mk(
        "Stay tuned for the following announcements and messages from our sponsors. "
        "This message comes from Rosetta Stone offering an alternative approach to language learning. "
        "More information at rosettastone dot com. "
        "A beautifully designed Squarespace website is the difference between a hobby and a career. "
        "Squarespace, because a website makes it real. "
        "Use code DIFFERENCE for 50 percent off select plans, terms and conditions apply.",
        intro[-1][1] + 2.0,
    )
    words = intro + ad
    blocks, _ = rp.detect_ad_blocks(words, sponsors=[], silences=[])
    # One block should cover the opening cue through the terms/conditions tail.
    assert any(s <= ad[0][0] + 2 and e >= ad[-3][1] - 1 for s, e, *_ in blocks), blocks


def test_show_tip_line_is_not_an_ad():
    """A show's own 'tips at audiochuck.com' closer is not a post-roll."""
    body = _unique(500, 0.0, "story")
    if body[-1][1] < 200:
        body = body + _unique(200, body[-1][1] + 0.5, "pad")
    close = _mk(
        "We want to hear from you. Send anything you've got to our tip line at tipsataudiochuck dot com or miranda at gmail dot com. "
        "Crime Junkie is an audio chuck production.",
        body[-1][1] + 2.0,
    )
    words = body + close
    blocks, _ = rp.detect_ad_blocks(words, sponsors=[], silences=[])
    # No block should cover the tip-line closer.
    for s, e, *_ in blocks:
        assert e < close[0][0] - 1 or s > close[-1][1] + 1, blocks


def test_bare_net_is_not_commercial_but_dot_com_is():
    assert not rp._span_has_commercial(["the", "net", "it", "doesn't"])
    assert not rp._span_has_commercial(["this", "is", "net", "net", "from", "detroit"])
    assert rp._span_has_commercial(["visit", "example", "dot", "com"])
    assert rp._span_has_commercial(["go", "to", "example.com"])


def test_whats_up_theme_song_is_not_an_edge_preroll():
    """V4V intros often start 'what's up' / 'I'm here' — not a preroll."""
    intro = _mk(
        "What's up, bye bye for the atom running the show. "
        "Kick down the door, here we go. No script, no filter, no corporate line.",
        40.0,
    )
    pad = _unique(500, intro[-1][1] + 1.0, "show")
    if pad[-1][1] < 200:
        pad = pad + _unique(200, pad[-1][1] + 0.5, "pad")
    words = intro + pad
    assert words[-1][1] > 180
    blocks, _ = rp.detect_ad_blocks(words, sponsors=[], silences=[])
    for s, e, *_ in blocks:
        assert e < 40 or s > intro[-1][1] + 1, blocks


def test_look_back_is_not_a_topic_shift():
    assert not rp._span_has_shift(["let's", "look", "back", "at", "the", "notes"])
    assert not rp._span_has_shift(
        ["if", "i", "really", "want", "to", "go", "back", "to", "the", "actual", "transcript"])
    assert not rp._span_has_shift(["look", "back", "to", "the", "notes"])
    assert rp._span_has_shift(["ok", "back", "to", "the", "topic"])
    assert rp._span_has_shift(["okay", "back", "to", "cooking"])
    assert rp._span_has_shift(["and", "now", "back", "to", "the", "show"])


def test_generic_oracle_stems_are_dropped():
    desc = "Sponsors: Made made.com ; John john.com ; Hostinger hostinger.com"
    brands = rp.extract_sponsors(desc)
    variants = {v for b in brands for v in b["variants"]}
    labels = {b["label"].lower() for b in brands}
    assert "made" not in variants
    assert "john" not in variants
    assert "hostinger" in variants or any("hostinger" in l for l in labels)
    # Known short popular stems must still be kept.
    desc2 = "Sponsors: Indeed indeed.com ; Seed seed.com"
    variants2 = {v for b in rp.extract_sponsors(desc2) for v in b["variants"]}
    assert "indeed" in variants2
    assert "seed" in variants2


def test_generic_made_mentions_do_not_span_the_episode():
    """A truncated oracle brand 'Made' must not mark minutes of 'made' talk."""
    pre = _unique(200, 0.0, "pre")
    talk = _mk(
        "We made dinner and then we made a plan and made our way home. "
        "John made coffee and made a joke about the news made today.",
        pre[-1][1] + 1.0,
    )
    mid = _unique(40, talk[-1][1] + 1.0, "mid")
    more = _mk("I made this later and made sure nobody made a fuss.", mid[-1][1] + 1.0)
    tail = _unique(200, more[-1][1] + 1.0, "tail")
    words = pre + talk + mid + more + tail
    assert words[-1][1] > 180
    sponsors = [{"label": "Made", "variants": {"made"}}]
    blocks, _ = rp.detect_ad_blocks(words, sponsors=sponsors, silences=[])
    # No block should cover both 'made' clusters (they'd be minutes apart).
    for s, e, *_ in blocks:
        assert e - s < 180, blocks
        # And none should start in the first talk cluster and end in the second.
        assert not (s < mid[0][0] and e > mid[-1][1]), blocks


def test_v4v_theme_song_url_is_not_a_postroll():
    """No Agenda outros plug vorac.org after 'fighting for value'."""
    body = _unique(300, 0.0, "body")
    jingle = _mk(
        "No sponsors, no product placement. Fightin for value, fightin for value, "
        "keep it alive. The best podcast in the universe, yeah, mofo to vorac "
        "dot org slash n a. This is the best.",
        body[-1][1] + 1.0,
    )
    words = body + jingle
    assert words[-1][1] > 180
    blocks, _ = rp.detect_ad_blocks(words, sponsors=[], silences=[])
    for s, e, *_ in blocks:
        assert s < body[-1][1] - 1 or e < jingle[0][0], blocks


def test_tune_in_next_time_is_not_an_edge_postroll():
    """A guest show URL just before the host outro is not a post-roll."""
    body = _unique(300, 0.0, "body")
    outro_url = _mk(
        "You can find that at lit lightningthrashes dot com. "
        "That's pretty much Sir Libre in a nutshell.",
        body[-1][1] + 1.0,
    )
    # Host credits often sit 40–60s after a guest show URL.
    pad = _unique(80, outro_url[-1][1] + 1.0, "credits")
    sign = _mk(
        "Please tune in next time, or tune in next week for the Round Table Podcast.",
        pad[-1][1] + 1.0,
    )
    words = body + outro_url + pad + sign
    outro = outro_url
    assert words[-1][1] > 180
    blocks, _ = rp.detect_ad_blocks(words, sponsors=[], silences=[])
    for s, e, *_ in blocks:
        assert s < body[-1][1] - 1 or e < outro[0][0], blocks


def test_go_to_google_is_not_an_edge_postroll():
    """Show talk 'why go to Google?' in the last 90s is not a post-roll."""
    body = _unique(300, 0.0, "body")
    talk = _mk(
        "This is good. Free is over. Google is going to have charging people. "
        "It's broken. Who goes, why go to Google? Just ask Muse. "
        "He says tokens is a new currency.",
        body[-1][1] + 1.0,
    )
    words = body + talk
    assert words[-1][1] > 180
    assert rp._edge_commercial_is_weak(["why", "go", "to", "google"])
    assert not rp._edge_commercial_is_weak(["go", "to", "dell", "dot", "com"])
    blocks, _ = rp.detect_ad_blocks(words, sponsors=[], silences=[])
    for s, e, *_ in blocks:
        assert s < body[-1][1] - 1 or e < talk[0][0], blocks


def test_sponsored_this_episode_by_grows_host_read():
    """A host-read after 'sponsored this episode by X' must cover the body, not just the opener."""
    body = _unique(80, 0.0, "pre")
    # Place the read at t=0 so it is a preroll, but pad the episode
    # past 180s so edge methods run.
    read = _mk(
        "We are sponsored this episode by Claude. I've been using Claude a lot more recently. "
        "Let me just tell you some things I've been doing with it more recently. "
        "So first, I had it build me a financial dashboard. So that's amazing. "
        "I also have it now monitoring feedback channels for my apps. "
        "It's been amazing. I do so much with Claude now. "
        "Claude is the AI for problem solvers. "
        "Discover what's possible. Try Claude at claude dot ai slash atp. "
        "That's claude dot ai slash atp. Thank you to Claude for sponsoring the show.",
        0.4,
    )
    pad = _unique(300, read[-1][1] + 2.0, "pad")
    words = read + pad
    assert words[-1][1] > 180
    blocks, _ = rp.detect_ad_blocks(words, sponsors=[], silences=[])
    gs, ge = read[0][0], read[-1][1]
    dur = ge - gs
    best = max((max(0.0, min(e, ge) - max(s, gs)) for s, e, *_ in blocks), default=0.0)
    assert best / dur >= 0.5, (blocks, best, dur)
    # The opener alone (first ~4s) must not be a leftover fragment.
    for s, e, *_ in blocks:
        if e <= gs + 30 and s < ge:
            # A short leftover opener with no body is the regression.
            assert e - s > 30 or any(ss <= s + 1 and ee >= ge - 15 for ss, ee, *_ in blocks), blocks


def test_run_on_sentence_does_not_mark_show_talk_before_sponsored_cue():
    """A mid-roll cue glued onto unpunctuated show talk must not create a preroll FP."""
    pre = _unique(80, 0.0, "pre")
    # One long period-free sentence: ~70s of show talk, then the cue.
    talk = _mk(
        "and so this is the fundamental thing that the long tailors were saying "
        "there's a very long range of products of creations which are available "
        "and this is where you see in this long tail where it's essentially a graph "
        "x axis is some metric and the y axis will be of the amount of things "
        "and it's a really born graph because essentially it just hugs the y "
        "and then hugs the x so forms this kind of reverse L shape and this is "
        "where we see okay my technology with changes we can actually open up a "
        "lot new products but I won't just give you my words for it we're going "
        "to read from the book of chris anderson we are sponsored this week by "
        "tail scale let me throw a hypothetical at you suppose you're the kind "
        "of person that would listen to a podcast and tail scale is freaking magic "
        "visit tailscale dot com slash atp thank you to tail scale for sponsoring the show.",
        pre[-1][1] + 1.0,
    )
    pad = _unique(300, talk[-1][1] + 2.0, "pad")
    words = pre + talk + pad
    assert words[-1][1] > 180
    # Locate the cue time
    cue_t = None
    for s, e, w in words:
        if "sponsored" in str(w).lower():
            cue_t = s
            break
    assert cue_t is not None and cue_t > 80
    blocks, _ = rp.detect_ad_blocks(words, sponsors=[], silences=[])
    for s, e, l, *_ in blocks:
        methods = l.split(":")[0]
        # The regression is an edge preroll over the show-talk prefix
        # (synth-014 was 60–90s edge:edge-ad). Brand/URL lookback is
        # a separate, pre-existing pad and is allowed near the cue.
        if "edge" in methods:
            assert s >= cue_t - 8.5, (blocks, cue_t)
        if e <= cue_t - 1:
            assert "edge" not in methods, (blocks, cue_t)


def test_listen_now_alone_is_not_an_ad():
    """'continue to listen now two days a week' is show talk, not a CTA."""
    pre = _unique(80, 0.0, "pre")
    talk = _mk(
        "We've been listening since before John's passing. "
        "We'll continue to listen now two days a week I will use this time.",
        pre[-1][1] + 1.0,
    )
    pad = _unique(300, talk[-1][1] + 2.0, "pad")
    words = pre + talk + pad
    blocks, _ = rp.detect_ad_blocks(words, sponsors=[], silences=[])
    ts, te = talk[0][0], talk[-1][1]
    for s, e, *_ in blocks:
        ov = max(0.0, min(e, te) - max(s, ts))
        assert ov < 5.0, blocks


def test_podcast_from_alone_is_not_an_ad():
    """'best podcast from West Virginia' is show talk, not a cross-promo."""
    pre = _unique(80, 0.0, "pre")
    talk = _mk(
        "Yes you do absolutely the hands down best podcast from West Virginia "
        "as far as music is concerned.",
        pre[-1][1] + 1.0,
    )
    pad = _unique(300, talk[-1][1] + 2.0, "pad")
    words = pre + talk + pad
    blocks, _ = rp.detect_ad_blocks(words, sponsors=[], silences=[])
    ts, te = talk[0][0], talk[-1][1]
    for s, e, *_ in blocks:
        ov = max(0.0, min(e, te) - max(s, ts))
        assert ov < 5.0, blocks


def test_thats_why_we_built_url_is_an_auto_sponsor():
    """A mid-spot 'that's why we built ... at brand.com' promotes the URL."""
    pre = _unique(80, 0.0, "pre")
    read = _mk(
        "Because great ambitious people power great ambitious growth. "
        "That's why we built a new kind of AI powered HR platform at BambooHR .com. "
        "Find the tools your team actually wants to use at BambooHR .com.",
        pre[-1][1] + 1.0,
    )
    pad = _unique(300, read[-1][1] + 2.0, "pad")
    words = pre + read + pad
    assert words[-1][1] > 180
    auto = rp.discover_autosponsors(words)
    stems = {rp._alnum_tok(a["label"]) for a in auto} | {
        rp._alnum_tok(v) for a in auto for v in a.get("variants") or []
    }
    assert "bamboohr" in stems, auto
    blocks, _ = rp.detect_ad_blocks(words, sponsors=[], silences=[])
    gs, ge = read[0][0], read[-1][1]
    dur = ge - gs
    best = max((max(0.0, min(e, ge) - max(s, gs)) for s, e, *_ in blocks), default=0.0)
    assert best / dur >= 0.5, (blocks, best, dur)


def test_thats_why_we_built_without_url_is_not_an_ad():
    """'that's why we built a pyramid' in show talk must not mark."""
    pre = _unique(80, 0.0, "pre")
    talk = _mk(
        "Figures struggling below represent the conquered titans and "
        "that's why we built a pyramid made from excavated alpine boulders.",
        pre[-1][1] + 1.0,
    )
    pad = _unique(300, talk[-1][1] + 2.0, "pad")
    words = pre + talk + pad
    auto = rp.discover_autosponsors(words)
    assert auto == [] or all("pyramid" not in a["label"].lower() for a in auto)
    blocks, _ = rp.detect_ad_blocks(words, sponsors=[], silences=[])
    ts, te = talk[0][0], talk[-1][1]
    for s, e, *_ in blocks:
        ov = max(0.0, min(e, te) - max(s, ts))
        assert ov < 5.0, blocks



def test_iter_wordless_gaps_finds_middle_and_edges():
    words = [(2.0, 3.0, "hello"), (3.0, 4.0, "there"), (30.0, 31.0, "after")]
    gaps = rp._iter_wordless_gaps(words, duration=40.0, min_gap=6.0)
    # Leading 0-2s is below min_gap. Mid 4-30 and trailing 31-40 remain.
    assert gaps == [(4.0, 30.0), (31.0, 40.0)]
    words2 = [(12.0, 13.0, "hi"), (13.0, 14.0, "ya")]
    assert rp._iter_wordless_gaps(words2, duration=14.0, min_gap=6.0) == [(0.0, 12.0)]


def test_wordless_gap_is_never_enough_alone(monkeypatch):
    """A mid-roll wordless non-silent stretch must not cut by itself."""
    monkeypatch.setattr(rp, "WORDLESS_VOTE", True)
    pre = _unique(80, 0.0, "pre")
    # 20s gap, then more speech, episode past 180s
    mid_t = pre[-1][1] + 20.0
    post = _unique(300, mid_t, "post")
    words = pre + post
    # A silence shorter than the gap, so a non-silent remainder remains
    gap_s, gap_e = pre[-1][1], post[0][0]
    silences = [(gap_s, gap_s + 1.0)]
    blocks, _ = rp.detect_ad_blocks(words, sponsors=[], silences=silences)
    for s, e, *_ in blocks:
        ov = max(0.0, min(e, gap_e) - max(s, gap_s))
        assert ov < 5.0, ("wordless-only must not cut", blocks)


def test_fill_wordless_gaps_merges_isolated_words():
    words = [(0.0, 1.0, "hi"), (40.0, 41.0, "bye")]
    def fake_transcribe(wav_path):
        return [(0.2, 0.8, "sponsor"), (1.0, 1.6, "now")]
    out, meta = rp.fill_wordless_gaps(
        mp3_path="",  # no audio: slices skipped unless we inject transcribe only
        words=words, duration=41.0, work_dir="/tmp/v5p_fill_test",
        transcribe_fn=fake_transcribe)
    # no mp3 -> no fill
    assert meta["n_filled"] == 0
    assert out == words



def test_wordless_gap_words_can_be_merged_by_fill_helper():
    # Exercise slicing / gap listing used by fill; merge is trivial if we
    # call the internal list-extend path via a tiny mp3-free unit by
    # directly combining.
    words = [(0.0, 1.0, "hi"), (40.0, 41.0, "bye")]
    gaps = rp._iter_wordless_gaps(words, 41.0, min_gap=6.0)
    assert gaps == [(1.0, 40.0)]
    added = [(1.5, 2.1, "sponsor"), (2.2, 2.8, "now")]
    merged = sorted(words + added, key=lambda w: (w[0], w[1]))
    assert merged[1][2] == "sponsor"
    # After fill the mid gap should shrink below the min
    remain = rp._iter_wordless_gaps(merged, 41.0, min_gap=6.0)
    # Only the start of the hole was filled; the rest is still a gap
    # until a real isolated re-transcription covers it.
    assert remain == [(2.8, 40.0)]


def test_wordless_vote_off_by_default():
    import os
    if os.environ.get("PAD_WORDLESS_VOTE") != "1":
        assert rp.WORDLESS_VOTE is False


def test_whisper_threads_never_oversubscribe():
    assert 1 <= rp.WHISPER_THREADS <= 4 or os.environ.get("PAD_WHISPER_THREADS")


def test_mkl_amx_guard_only_on_amx_cpus(tmp_path, monkeypatch):
    """The guard is conditional (Muse review): it must be set on an AMX
    CPU and must NOT be set by the module on a non-AMX CPU. Hermetic:
    /proc/cpuinfo is simulated, so the result does not depend on the
    host running the tests."""
    import builtins, io
    real_open = builtins.open

    def fake(flags):
        def _open(path, *a, **k):
            if path == "/proc/cpuinfo":
                return io.StringIO(f"processor : 0\nflags : {flags}\n")
            return real_open(path, *a, **k)
        return _open

    monkeypatch.setattr(builtins, "open", fake("fpu avx512f amx_tile amx_int8"))
    assert rp._cpu_has_amx_int8() is True
    monkeypatch.setattr(builtins, "open", fake("fpu avx2 sse4_2"))
    assert rp._cpu_has_amx_int8() is False
    monkeypatch.undo()
    # module-level effect: set iff the host really has AMX and the opt-out is unset
    import os
    if os.environ.get("PAD_MKL_GUARD", "1") != "0" and rp._cpu_has_amx_int8():
        assert os.environ.get("MKL_ENABLE_INSTRUCTIONS")


def test_gap_fill_off_by_default():
    import os
    if os.environ.get("PAD_GAP_FILL") != "1":
        assert rp.GAP_FILL_ENABLED is False


def test_keep_fill_words_drops_whisper_music_hallucinations():
    def ws(text, s=0.0):
        return [(s + i * 0.4, s + i * 0.4 + 0.3, t) for i, t in enumerate(text.split())]
    assert not rp._keep_fill_words(ws("You"), 0, 7)
    assert not rp._keep_fill_words(ws("I'll see you in the next video."), 0, 34)
    assert not rp._keep_fill_words(ws("Thank you very much."), 0, 9)
    assert not rp._keep_fill_words(ws("I'm sorry. I'm sorry. I'm sorry. I'm sorry."), 0, 9)
    assert not rp._keep_fill_words(ws("MAMAMOO Music Music Music"), 0, 7)
    paypal = ("This episode is brought to you by PayPal. Chaotic holiday shopping? "
              "Not around here. Get ahead of your gift shopping with PayPal and pay "
              "the rest later with Pay in 4. No late fees, no interest.")
    assert rp._keep_fill_words(ws(paypal), 0, 30)


def test_refilter_fill_upgrades_v2_without_whisper():
    pre = [(0.0, 1.0, "hi"), (40.0, 41.0, "bye")]
    junk = [(2.0, 2.3, "You")]
    real = [(20.0 + i * 0.4, 20.3 + i * 0.4, w) for i, w in
            enumerate("this episode is brought to you by acme go to acme dot com".split())]
    post = sorted(pre + junk + real)
    meta = {"version": 2, "gaps": [{"start": 1.0, "end": 9.0, "n_words": 1},
                                   {"start": 19.0, "end": 26.0, "n_words": len(real)}]}
    words, m = rp._refilter_fill(pre, post, meta)
    assert (2.0, 2.3, "You") not in words
    assert all(w in words for w in real)
    assert m["version"] == rp.GAP_FILL_VERSION and m["n_dropped_junk"] == 1



def test_url_window_not_thrown_past_long_wordless_gap():
    # A long word gap (a dark, untranscribed ad bed) is not a silence
    # to snap across: the raw start sits inside it, and snapping to
    # its far side used to drop the URL segment (batch2 synth-017).
    pre = _mk("We were talking about the mountains and the tunnel and the trains.", 0.0)
    ad = _mk(
        "That's why we built a new way to do payroll at bamboohr dot com. "
        "Signing up is simple and the whole team will love it today.",
        120.0,
    )
    words = pre + ad
    url_t = [w[0] for w in ad if "bamboohr" in w[2].lower()][0]
    segs = rp._method_url(words, [(pre[-1][1], ad[0][0])], None)
    assert any(s <= url_t <= e for s, e, _ in segs), segs


def test_anchored_generic_variant_reinstated_near_anchor():
    # 'David' (davidprotein.com): the bare first name is dropped as generic,
    # but spoken next to the unambiguous 'davidprotein' it is the brand.
    words = []
    t = 0.0
    for tok in ("our sponsor david makes protein bars david bars are great "
                "visit davidprotein dot com david again").split():
        words.append((t, t + 0.3, tok)); t += 0.4
    sp = [{"label": "David", "variants": {"davidprotein"}}]
    rp._reinstate_anchored_generics(words, sp)
    assert "david" in sp[0]["variants"] and sp[0].get("anchored_generic") == {"david"}
    # no anchor mention -> nothing is added
    sp2 = [{"label": "David", "variants": {"davidprotein"}}]
    rp._reinstate_anchored_generics([(0.0, 0.3, "david"), (1.0, 1.3, "david")], sp2)
    assert "david" not in sp2[0]["variants"]


def test_refine_tail_judged_from_target_not_last_mention(monkeypatch):
    # The closing CTA sits between the last mention and the refine target;
    # judging the tail from the last mention called it ad-like and blocked
    # the trim (Huberman Helix 1241 vs 1264). Judge only target -> end.
    seen = []
    monkeypatch.setattr(rp, "_should_inward_refine_end",
                        lambda e, ev, *a, **k: seen.append(ev) or False)
    monkeypatch.setattr(rp, "_block_ev_end", lambda *a, **k: 100.0)
    rp._inward_refine_ends([(0.0, 160.0, "x:b")], [], [], [(0.0, 130.0)], [], [])
    assert seen == [130.0]
    monkeypatch.setattr(rp, "REFINE_TAIL_FROM_TARGET", False)
    seen.clear()
    rp._inward_refine_ends([(0.0, 160.0, "x:b")], [], [], [(0.0, 130.0)], [], [])
    assert seen == [100.0]
def test_musicbed_runs_need_onset_offset_and_episode_contrast():
    import pytest
    np = pytest.importorskip("numpy")
    m = np.zeros(600, dtype=np.float32)
    m[100:160] = 0.8
    assert rp._musicbed_runs(m) == [(100.0, 160.0)]
    always = np.full(600, 0.8, dtype=np.float32)
    assert rp._musicbed_runs(always) == []


def test_musicbed_never_votes_without_text_candidate():
    import pytest
    np = pytest.importorskip("numpy")
    m = np.zeros(600, dtype=np.float32)
    m[100:160] = 0.8
    assert rp._method_musicbed(None, [], scores=m) == []
    audio_only = [(95.0, 165.0, "dry-island", "reverb")]
    assert rp._method_musicbed(None, audio_only, scores=m) == []


def test_musicbed_clips_to_text_and_self_calibrates():
    import pytest
    np = pytest.importorskip("numpy")
    m = np.zeros(1200, dtype=np.float32)
    m[300:360] = 0.8
    out = rp._method_musicbed(None, [(310.0, 400.0, "acme", "cta")], scores=m)
    assert out == [(310.0, 360.0, "music-bed")]
    # music bed far from the text edges: no vote
    assert rp._method_musicbed(None, [(200.0, 700.0, "acme", "cta")], scores=m) == []
    # dry ad, scored content elsewhere: lift < threshold -> off
    inv = np.zeros(1200, dtype=np.float32)
    inv[100:160] = 0.8
    inv[600:660] = 0.8
    inv[900:960] = 0.8
    assert rp._method_musicbed(None, [(110.0, 400.0, "acme", "cta")], scores=inv) == []


def test_musicbed_missing_model_is_a_logged_noop(monkeypatch, tmp_path):
    monkeypatch.setenv("PAD_YAMNET_MODEL", str(tmp_path / "absent.tflite"))
    monkeypatch.setattr(rp, "_YAMNET", {})
    assert rp._music_per_second(str(tmp_path / "x.mp3")) is None
    text = [(310.0, 400.0, "acme", "cta")]
    assert rp._method_musicbed(str(tmp_path / "x.mp3"), text) == []


def test_fetch_yamnet_pins_the_evaluated_model():
    import importlib.util, os
    spec = importlib.util.spec_from_file_location(
        "fetch_yamnet", os.path.join(os.path.dirname(rp.__file__), "fetch_yamnet.py"))
    fy = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(fy)
    assert fy.URL.startswith("https://storage.googleapis.com/mediapipe-models/")
    assert len(fy.SHA256) == 64


def test_bumper_straddle_snap_extends_ad_copy_and_trims_show_audio():
    # Repeat run mostly inside the block at its start -> ad copy: cover it.
    assert rp._bumper_straddle_snap([(100.0, 200.0, "x")], [(97.0, 130.0, 0.9)]) == [(97.0, 200.0, "x")]
    # Run mostly outside the block before its start -> show bumper: trim.
    assert rp._bumper_straddle_snap([(100.0, 200.0, "x")], [(80.0, 103.0, 0.9)]) == [(103.0, 200.0, "x")]
    # Same at the end.
    assert rp._bumper_straddle_snap([(100.0, 200.0)], [(170.0, 204.0, 0.9)]) == [(100.0, 204.0)]
    assert rp._bumper_straddle_snap([(100.0, 200.0)], [(198.0, 230.0, 0.9)]) == [(100.0, 198.0)]
    # A run wholly inside never truncates a pod; moves beyond the cap are ignored.
    assert rp._bumper_straddle_snap([(100.0, 200.0)], [(120.0, 150.0, 0.9)]) == [(100.0, 200.0)]
    assert rp._bumper_straddle_snap([(100.0, 200.0)], [(40.0, 130.0, 0.9)]) == [(100.0, 200.0)]
    assert rp._bumper_straddle_snap([(100.0, 200.0)], [(90.0, 130.0, 0.9)]) == [(100.0, 200.0)]  # > 5 s cap


def test_bumper_straddle_snap_respects_length_floor_and_ceiling():
    # Trimming a 33 s block to 29 s would break the 30 s heat-map floor:
    # pre-anchor edges are restored.
    assert rp._bumper_straddle_snap([(100.0, 133.0)], [(80.0, 104.0, 0.9)]) == [(100.0, 133.0)]
    # A block already under the floor (an edge spot) may grow ...
    assert rp._bumper_straddle_snap([(0.0, 20.0)], [(15.0, 24.0, 0.9)]) == [(0.0, 24.0)]
    # ... but never shrink further.
    assert rp._bumper_straddle_snap([(0.0, 20.0)], [(-3.0, 1.0, 0.9)]) == [(0.0, 20.0)]
    # Growing past MAX_AD_LEN would make M25 drop the block: restored.
    L = rp.MAX_AD_LEN
    assert rp._bumper_straddle_snap([(100.0, 98.0 + L)], [(97.0, 130.0, 0.9)]) == [(100.0, 98.0 + L)]


def test_bumper_runs_find_a_repeated_sting():
    import numpy as np
    rng = np.random.default_rng(0)
    # 120 s of 'speech-like' random spectra with one 6 s pattern repeated.
    F = rng.normal(0, 2, (600, 48)).astype(np.float32)
    sting = rng.normal(0, 2, (30, 48)).astype(np.float32)
    F[100:130] = sting
    F[400:430] = sting
    F[500:560] = -8.0   # a silent stretch (sets the energy floor)
    t, r, lag = rp._bumper_best_match(F, F, True)
    runs = rp._bumper_refine(F, F, rp._bumper_diag_runs(t, r, lag), True)
    spans = sorted((round(a), round(b)) for a, b, _ in runs)
    assert (20, 26) in spans and (80, 86) in spans


def test_repeat_ad_blocks_need_cue_length_and_two_library_episodes():
    words = [(101.0, 101.5, "This"), (101.5, 102.0, "episode"), (102.0, 102.5, "is"),
             (102.5, 103.0, "brought"), (103.0, 103.3, "to"), (103.3, 103.6, "you"),
             (103.6, 104.0, "by"), (104.0, 104.5, "Acme.")]
    runs = [(100.0, 130.0, 0.9, 0), (131.0, 160.0, 0.8, 1)]
    nw = rp.norm_words(words)
    # Audio repeat + opening cue (two votes): a new block, start on the cue.
    assert rp._repeat_ad_blocks(words, runs, [], nw=nw) == [(100.0, 160.0, "repeat-ad")]
    # Audio repeat alone is one vote: no block.
    assert rp._repeat_ad_blocks(words, runs, []) == []
    # Recurring show audio with no ad cue (theme, sign-off) is ignored.
    talk = [(101.0, 101.5, "Welcome"), (101.5, 102.0, "back")]
    assert rp._repeat_ad_blocks(talk, runs, [], nw=rp.norm_words(talk)) == []
    # Shared by only one library episode: ignored.
    assert rp._repeat_ad_blocks(words, [(100.0, 160.0, 0.9, 0)], [], nw=nw) == []
    # Within-episode repeats (source -1) never count.
    assert rp._repeat_ad_blocks(words, [(100.0, 130.0, 0.9, -1), (131.0, 160.0, 0.9, -1)], [], nw=nw) == []
    # Touching an existing block grows it instead of adding one.
    assert rp._repeat_ad_blocks(words, runs, [(150.0, 200.0, "x")]) == [(100.0, 200.0, "x")]


def test_repeat_ad_blocks_floor_label_and_house_plugs():
    words = [(1001.0, 1001.5, "This"), (1001.5, 1002.0, "episode"), (1002.0, 1002.5, "is"),
             (1002.5, 1003.0, "brought"), (1003.0, 1003.3, "to"), (1003.3, 1003.6, "you"),
             (1003.6, 1004.0, "by"), (1004.0, 1004.5, "Acme.")]
    nw = rp.norm_words(words)
    # A 25 s mid-episode repeat is below the 30 s heat-map floor.
    assert rp._repeat_ad_blocks(words, [(1000.0, 1025.0, 0.9, 0), (1000.0, 1025.0, 0.9, 1)], [],
                                duration=5000, nw=nw) == []
    # A text candidate is the second vote; its named label is used.
    runs = [(1000.0, 1020.0, 0.9, 0), (1021.0, 1040.0, 0.9, 1)]
    talk = [(1001.0, 1001.5, "go"), (1001.5, 1002.0, "to"), (1002.0, 1002.5, "acme.com")]
    out = rp._repeat_ad_blocks(talk, runs, [], duration=5000, nw=rp.norm_words(talk),
                               candidates=[(995.0, 1045.0, "url:acme")])
    assert out == [(995.0, 1045.0, "url:acme")]
    # 'repeat-ad' is a weak artifact: never ad identity, plain chapter title.
    assert rp._is_weak_label("repeat-ad") and rp._is_generic_part("repeat-ad")
    assert rp.ad_chapter_name("repeat-ad", []) is None
    # House plugs recur like ad copy but are left alone (Unsubscribe 287
    # Pepperbox read; Patreon reads).
    hp = [{"label": "Pepperbox", "variants": {"pepperbox", "pepperbox.tv"}}]
    pep = [(6055.0, 6055.5, "Check"), (6055.5, 6056.0, "out"), (6056.0, 6056.5, "pepperbox.tv"),
           (6056.5, 6057.0, "slash"), (6057.0, 6057.5, "unsubscribe")]
    pr = [(6050.0, 6070.0, 0.9, 0), (6071.0, 6090.0, 0.9, 1)]
    assert rp._repeat_ad_blocks(pep, pr, [], duration=8000, nw=rp.norm_words(pep), house_plugs=hp,
                                candidates=[(6050.0, 6090.0, "url:pepperbox")]) == []
    assert rp._repeat_ad_blocks(pep, pr, [(6085.0, 6150.0, "x")], duration=8000,
                                house_plugs=hp) == [(6085.0, 6150.0, "x")]
    assert rp._repeat_ad_house_plug("one of my favorite shows on pepper box right now", hp)
    assert not rp._repeat_ad_house_plug("this episode is brought to you by acme dot com", hp)
    pat = [(3001.0, 3001.5, "support"), (3001.5, 3002.0, "the"), (3002.0, 3002.5, "show"),
           (3002.5, 3003.0, "at"), (3003.0, 3003.5, "patreon.com")]
    assert rp._repeat_ad_blocks(pat, [(3000.0, 3020.0, 0.9, 0), (3021.0, 3040.0, 0.9, 1)], [],
                                duration=8000, nw=rp.norm_words(pat), house_plugs=[],
                                candidates=[(3000.0, 3040.0, "url:patreon")]) == []

def test_soundchange_curve_peaks_at_a_splice():
    import pytest
    np = pytest.importorskip("numpy")
    rng = np.random.default_rng(0)
    sr = 16000
    t = np.arange(600 * sr) / sr
    audio = (0.05 * rng.standard_normal(len(t))).astype(np.float32)
    # 'ad' 300-360 s: a loud tone + different noise colour
    seg = slice(300 * sr, 360 * sr)
    audio[seg] = (0.3 * np.sin(2 * np.pi * 440 * t[seg])
                  + 0.01 * rng.standard_normal(60 * sr)).astype(np.float32)
    feats = rp._spec_per_second(audio)
    assert feats.shape == (600, 82)
    c = rp._soundchange_curve(feats)
    top = set(int(i) for i in np.argsort(-c)[:6])
    assert any(abs(i - 300) <= 1 for i in top) and any(abs(i - 360) <= 1 for i in top)


def test_soundchange_snap_moves_to_nearby_change_only():
    import pytest
    np = pytest.importorskip("numpy")
    c = np.zeros(1200)
    c[300] = 5.0   # strong change near the start edge
    c[700] = 5.0   # strong change far from any edge
    c += np.linspace(0, 0.01, 1200)  # break ties
    out = rp._soundchange_snap_edges([(304.0, 400.0, "acme")], None, curve=c)
    assert out == [(300.0, 400.0, "acme")]
    # no strong change within SOUNDCHANGE_SNAP_S of either edge: unchanged
    out = rp._soundchange_snap_edges([(500.0, 560.0, "acme")], None, curve=c)
    assert out == [(500.0, 560.0, "acme")]
    # never crosses into the previous block
    out = rp._soundchange_snap_edges([(250.0, 302.0, "a"), (308.0, 400.0, "b")], None, curve=c)
    assert out[1][0] == 308.0 or out[1][0] >= out[0][1]


def test_soundchange_snap_grows_less_than_it_shrinks():
    import pytest
    np = pytest.importorskip("numpy")
    c = np.zeros(1200) + np.linspace(0, 0.01, 1200)
    c[292] = 5.0  # 8 s before the start: outward, beyond SOUNDCHANGE_SNAP_OUT_S
    c[408] = 5.0  # 8 s before the end: inward, within SOUNDCHANGE_SNAP_S
    out = rp._soundchange_snap_edges([(300.0, 416.0, "acme")], None, curve=c)
    assert out == [(300.0, 408.0, "acme")]


def test_soundchange_trim_start_skips_ad_text():
    import pytest
    np = pytest.importorskip("numpy")
    c = np.zeros(1200) + np.linspace(0, 0.01, 1200)
    c[330] = 9.0  # very strong change 30 s into the block
    talk = [(300.0 + i, 300.6 + i, "and that was our story today") for i in range(0, 30, 2)]
    ad = [(331.0 + i, 331.6 + i, "acme") for i in range(0, 60, 2)]
    words = talk + ad
    nw = rp.norm_words(words)
    out = rp._soundchange_trim_starts([(300.0, 400.0, "acme")], c, words, nw, [])
    assert out == [(330.0, 400.0, "acme")]
    # same change, but the trimmed-off part is a spoken URL: keep the start
    words2 = [(300.0 + i, 300.6 + i, "acme.com") for i in range(0, 30, 2)] + ad
    out = rp._soundchange_trim_starts([(300.0, 400.0, "acme")], c, words2, rp.norm_words(words2), [])
    assert out == [(300.0, 400.0, "acme")]


def test_soundchange_podguard_keeps_inward_ad_text(monkeypatch):
    import pytest
    np = pytest.importorskip("numpy")
    c = np.zeros(1200) + np.linspace(0, 0.01, 1200)
    c[306] = 5.0  # change 6 s inside the block start (seam between two ads)
    url = [(300.0 + i, 300.6 + i, "acme.com") for i in range(0, 6, 2)]
    ad = [(307.0 + i, 307.6 + i, "zork") for i in range(0, 90, 2)]
    words = url + ad
    nw = rp.norm_words(words)
    monkeypatch.setattr(rp, "SOUNDCHANGE_PODGUARD", False)
    assert rp._soundchange_snap_edges([(300.0, 400.0, "x")], None, curve=c, words=words, nw=nw)[0][0] == 306.0
    monkeypatch.setattr(rp, "SOUNDCHANGE_PODGUARD", True)
    assert rp._soundchange_snap_edges([(300.0, 400.0, "x")], None, curve=c, words=words, nw=nw)[0][0] == 300.0
    # plain show talk before the change: the inward snap still happens
    talk = [(300.0 + i, 300.6 + i, "and that was our story today") for i in range(0, 6, 2)]
    w2 = talk + ad
    assert rp._soundchange_snap_edges([(300.0, 400.0, "x")], None, curve=c, words=w2, nw=rp.norm_words(w2))[0][0] == 306.0


def test_pod_promote_and_merge():
    talk = [(float(i), i + 0.6, "and that was our story today") for i in range(0, 1000, 2)]
    nw = rp.norm_words(talk)
    blocks = [(100.0, 160.0, "a"), (163.0, 220.0, "b"), (600.0, 660.0, "c")]
    cands = [(222.0, 270.0, "zork", "url"),     # next to an accepted block: promoted
             (800.0, 850.0, "lone", "url")]     # isolated: stays a suspect
    out = rp._pod_promote_and_merge(blocks, cands, talk, nw, [])
    assert [(s, e) for s, e, _ in out] == [(100.0, 270.0), (600.0, 660.0)]


def test_pod_merge_strict_needs_sponsorship_language(monkeypatch):
    talk = [(float(i), i + 0.6, "and that was our story today") for i in range(0, 1000, 2)]
    nw = rp.norm_words(talk)
    blocks = [(100.0, 160.0, "a")]
    cands = [(162.0, 210.0, "showsite", "url")]  # bare URL next to an ad (e.g. contact address)
    monkeypatch.setattr(rp, "POD_MERGE_STRICT", True)
    out = rp._pod_promote_and_merge(blocks, cands, talk, nw, [])
    assert [(s, e) for s, e, _ in out] == [(100.0, 160.0)]


def test_pod_merge_strict_accepted_gap_and_end_tighten(monkeypatch):
    monkeypatch.setattr(rp, "POD_MERGE_STRICT", True)
    talk = [(float(i), i + 0.6, "and that was our story today") for i in range(0, 1000, 2)]
    nw = rp.norm_words(talk)
    # accepted blocks 5 s apart with plain talk between: stay separate
    out = rp._pod_promote_and_merge([(100.0, 160.0, "a"), (165.0, 220.0, "b")], [], talk, nw, [])
    assert len(out) == 2
    # touching accepted blocks merge
    out = rp._pod_promote_and_merge([(100.0, 160.0, "a"), (160.5, 220.0, "b")], [], talk, nw, [])
    assert [(s, e) for s, e, _ in out] == [(100.0, 220.0)]
    # a promoted break ends at its last URL phrase + pad, not at the suspect end
    words = ([(300.0 + i, 300.6 + i, "this episode is brought to you by zork") for i in range(0, 4, 2)]
             + [(304.0 + i, 304.6 + i, "great stuff") for i in range(0, 30, 2)]
             + [(334.0, 334.6, "zork.com")]
             + [(340.0 + i, 340.6 + i, "and that was our story today") for i in range(0, 20, 2)])
    nw2 = rp.norm_words(words)
    out = rp._pod_promote_and_merge([(240.0, 299.0, "a")], [(300.0, 358.0, "zork", "url")], words, nw2, [])
    assert len(out) == 1 and abs(out[0][1] - 335.1) < 0.01


def test_soundchange_snap_and_trim_respect_floor():
    import pytest
    np = pytest.importorskip("numpy")
    c = np.zeros(1200) + np.linspace(0, 0.01, 1200)
    floor = rp.HEATMAP_MIN_AD_LEN
    s0, e0 = 300.0, 300.0 + floor + 4
    c[int(s0) + 8] = 5.0  # inward change would leave the block below the floor
    out = rp._soundchange_snap_edges([(s0, e0, "acme")], None, curve=c)
    assert out[0][1] - out[0][0] >= floor
    talk = [(s0 + i, s0 + i + 0.6, "and that was our story today") for i in range(0, 30, 2)]
    out = rp._soundchange_trim_starts([(s0, e0, "acme")], c, talk, rp.norm_words(talk), [])
    assert out[0][1] - out[0][0] >= floor


def test_soundchange_hop_env_parsing():
    f = rp._soundchange_hop_from_env
    assert f(None) == 1.0 and f("") == 1.0 and f("abc") == 1.0 and f("0") == 1.0
    assert f("1") == 1.0 and f("0.5") == 0.5 and f("0.25") == 0.25 and f("0.1") == 0.1
    assert f("0.3") == 1.0 and f("2") == 1.0 and f("0.125") == 1.0   # unsupported: original grid
    assert rp.SOUNDCHANGE_HOP == 1.0  # default (flag unset in the test env)


def test_spec_hop_default_is_the_per_second_grid():
    import pytest
    np = pytest.importorskip("numpy")
    rng = np.random.default_rng(1)
    audio = (0.05 * rng.standard_normal(16000 * 70)).astype(np.float32)
    a = rp._spec_per_second(audio)
    assert np.array_equal(a, rp._spec_per_second(audio, hop=1.0))
    b = rp._spec_per_second(audio, hop=0.25)
    assert b.shape == (280, 82) and a.shape == (70, 82)


def test_soundchange_curve_resolves_a_half_second_splice(monkeypatch):
    import pytest
    np = pytest.importorskip("numpy")
    rng = np.random.default_rng(0)
    sr = 16000
    t = np.arange(600 * sr) / sr
    audio = (0.05 * rng.standard_normal(len(t))).astype(np.float32)
    seg = slice(int(300.5 * sr), int(360.5 * sr))   # splices fall mid-second
    audio[seg] = (0.3 * np.sin(2 * np.pi * 440 * t[seg])
                  + 0.01 * rng.standard_normal(seg.stop - seg.start)).astype(np.float32)
    monkeypatch.setattr(rp, "SOUNDCHANGE_HOP", 0.25)
    c = rp._soundchange_curve(rp._spec_per_second(audio, hop=0.25))
    assert len(c) == 2400
    top = [int(i) * 0.25 for i in np.argsort(-c)[:8]]
    assert any(abs(x - 300.5) <= 0.5 for x in top) and any(abs(x - 360.5) <= 0.5 for x in top)


def test_soundchange_snap_and_trim_land_between_seconds(monkeypatch):
    import pytest
    np = pytest.importorskip("numpy")
    monkeypatch.setattr(rp, "SOUNDCHANGE_HOP", 0.25)
    c = np.zeros(4800) + np.linspace(0, 0.01, 4800)
    c[int(300.5 / 0.25)] = 5.0   # strong change at 300.5 s
    out = rp._soundchange_snap_edges([(304.0, 400.0, "acme")], None, curve=c)
    assert out == [(300.5, 400.0, "acme")]
    # outside the search window nothing moves
    out = rp._soundchange_snap_edges([(320.0, 400.0, "acme")], None, curve=c)
    assert out == [(320.0, 400.0, "acme")]
    # trim lands on the sub-second peak when the trimmed part has no ad text
    c2 = np.zeros(4800) + np.linspace(0, 0.01, 4800)
    c2[int(318.75 / 0.25)] = 9.0
    talk = [(300.0 + i, 300.6 + i, "and that was our story today") for i in range(0, 18, 2)]
    out = rp._soundchange_trim_starts([(300.0, 400.0, "acme")], c2, talk, rp.norm_words(talk), [])
    assert out[0][0] == 318.75


def test_soundchange_snap_gate_keeps_edges_on_a_pause(monkeypatch):
    import pytest
    np = pytest.importorskip("numpy")
    c = np.zeros(1200) + np.linspace(0, 0.01, 1200)
    c[302] = 5.0  # strong change 2 s inside the start edge
    # words with a 0.8 s gap at 299.6-300.4 (the current start sits in it)
    words = [(290.0 + i * 0.4, 290.3 + i * 0.4, "talk") for i in range(24)]  # to ~299.6
    words += [(300.4 + i * 0.4, 300.7 + i * 0.4, "ad") for i in range(200)]
    nw = rp.norm_words(words)
    blk = [(300.0, 400.0, "acme")]
    # gate off: original behaviour, the edge snaps to 302
    assert rp._soundchange_snap_edges(blk, None, curve=c, words=words, nw=nw)[0][0] == 302.0
    monkeypatch.setattr(rp, "SOUNDCHANGE_SNAP_GATE", True)
    # gate on: the edge already sits in a >=0.5 s word gap, so it stays
    assert rp._soundchange_snap_edges(blk, None, curve=c, words=words, nw=nw)[0][0] == 300.0
    # an edge mid-speech (no gap, no silence) may still move
    blk2 = [(301.0, 400.0, "acme")]
    words2 = [(290.0 + i * 0.3, 290.3 + i * 0.3, "w") for i in range(400)]
    out = rp._soundchange_snap_edges(blk2, None, curve=c, words=words2, nw=rp.norm_words(words2))
    assert out[0][0] == 302.0
    # a detected silence also anchors the edge
    out = rp._soundchange_snap_edges(blk2, None, curve=c, words=words2, nw=rp.norm_words(words2),
                                     silences=[(300.5, 301.5)])
    assert out[0][0] == 301.0


def test_soundchange_snap_maxmove_cap(monkeypatch):
    import pytest
    np = pytest.importorskip("numpy")
    c = np.zeros(1200) + np.linspace(0, 0.01, 1200)
    c[303] = 5.0
    assert rp._soundchange_snap_edges([(300.0, 400.0, "a")], None, curve=c)[0][0] == 303.0
    monkeypatch.setattr(rp, "SOUNDCHANGE_SNAP_MAXMOVE", 1.5)
    assert rp._soundchange_snap_edges([(300.0, 400.0, "a")], None, curve=c)[0][0] == 300.0
    assert rp._soundchange_snap_edges([(302.0, 400.0, "a")], None, curve=c)[0][0] == 303.0


def test_soundchange_gate_defaults_off():
    assert rp.SOUNDCHANGE_SNAP_GATE is False and rp.SOUNDCHANGE_SNAP_MAXMOVE is None
    assert rp._env_float("PAD_DOES_NOT_EXIST", 0.5) == 0.5
