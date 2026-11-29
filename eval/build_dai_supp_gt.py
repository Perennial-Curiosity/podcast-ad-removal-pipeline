#!/usr/bin/env python3
"""Build DAI supplemental GT (Exp 18): real ads the two-download diff cannot see.
Spans are hand-reviewed from transcripts (dai_review.txt); edges from word
timestamps, refined to a log-mel change-point peak (>= p90) in the adjacent gap."""
import pickle, json, re, sys, numpy as np
sys.path.insert(0, "/workspace/pad-novelty/pipeline"); import run_pipeline as rp
rp.log = lambda m: None
data = {e: (w, cp) for st, e, bl, ads, w, desc, cp in pickle.load(open("trim_data_sc-v3.pkl", "rb")) if st == "dai"}
def key(p): return [k for k in data if k.startswith(p)][0]
def norm(t): return re.sub(r"[^a-z0-9]", "", t.lower())
def find(ep, phrase, near, last=False):
    w = data[ep][0]; toks = [norm(x[2]) for x in w]; ph = [norm(t) for t in phrase.split()]
    best = None
    for i in range(len(w) - len(ph) + 1):
        if abs(w[i][0] - near) > 25: continue
        if toks[i:i + len(ph)] == ph:
            if best is None or abs(w[i][0] - near) < abs(w[best][0] - near): best = i
    if best is None: raise SystemExit(f"anchor not found: {ep[:20]} '{phrase}' @{near}")
    return (w[best + len(ph) - 1][1] if last else w[best][0]), best
def edge(ep, t, side):
    w, cp = data[ep]; th = np.percentile(cp, 90); n = len(cp)
    lo, hi = (t - 3, t + 0.5) if side == "start" else (t - 0.5, t + 3)
    c = [j for j in range(max(2, int(np.floor(lo))), min(n - 2, int(np.ceil(hi)) + 1)) if cp[j] >= th and cp[j] == cp[j - 2:j + 3].max()]
    if c: return float(min(c, key=lambda j: abs(j - t))), "cp"
    return round(t - 0.3 if side == "start" else t + 0.3, 2), "word"
# (episode prefix, start anchor, ~t, end anchor (last words), ~t, label, confidence, reason)
S = [
 ("indicator", "This message comes from Google", 584, "with a Gemini", 601, "Google Workspace", "high", "sponsor read after 'Stay tuned for ... messages from our sponsors'; same fill in both downloads"),
 ("radiolab", "This episode is sponsored by BetterHelp", 887, "radio lab", 963, "BetterHelp", "high", "'This episode is sponsored by', promo code URL"),
 ("radiolab", "WNYC Studios is supported by Odoo", 963, "odo com", 994, "Odoo", "high", "'WNYC Studios is supported by', URL"),
 ("radiolab", "WNYC Studios is supported by WYS", 996, "conditions apply", 1016, "Wise", "high", "underwriting spot, 'Download the app', 'terms and conditions apply'"),
 ("radiolab", "Radio Lab is supported by Planet", 1016, "get podcasts", 1065, "Planet Visionaries (Rolex)", "high", "'Radio Lab is supported by' sponsored podcast promo"),
 ("radiolab", "WNYC is supported by Earth", 1510, "good lawyer", 1532, "Earthjustice", "high", "'WNYC is supported by', URL"),
 ("radiolab", "All new holiday drinks", 1531, "at McDonald's", 1543, "McDonald's", "high", "produced spot at episode end"),
 ("today_explained", "Support for today's", 56, "today Explained", 87, "Anthropic", "high", "'Support for today's show comes from', URL"),
 ("today_explained", "Support for the show comes from Walmart", 88, "save money", 119, "Walmart", "high", "'Support for the show comes from', URL"),
 ("today_explained", "So point for the show", 728, "seamantmobile com", 790, "Mint Mobile", "high", "'Support for the show', URL, legal tail"),
 ("today_explained", "Support for the show comes around topic", 793, "from anthropic", 824, "Anthropic", "high", "'Support for the show', URL"),
 ("today_explained", "Support for the show comes from hymns", 826, "thank you", 889, "Hims", "high", "'Support for the show', URL, Rx legal tail"),
 ("today_explained", "So what's the show comes from", 1603, "as you grow", 1660, "Quo", "high", "host-read 'support for the show', URL; runs into the DAI slot at 1665"),
 ("the-athletic", "shop at Dell", 0, "slash deals", 18, "Dell", "high", "pre-roll spot before DAI slot 20-50, URL"),
 ("the-athletic", "This episode is brought to you by Apollo", 52, "That's Apollo io", 119, "Apollo.io", "high", "'This episode is brought to you by', URL"),
 ("the-athletic", "Football season has arrived", 1336, "may apply", 1359, "U.S. Bank", "high", "card offer, URL, legal tail"),
 ("the-athletic", "And while that certainly", 1368, "slash athletic football", 1450, "Gusto", "high", "host-read Gusto ad, URL x3"),
 ("the-athletic", "Verizon knows that holiday math", 1452, "terms of play", 1482, "Verizon", "high", "produced spot"),
 ("the-athletic", "Verizon knows that holiday math", 1893, "terms of play", 1922, "Verizon", "high", "produced spot before DAI slot 1954"),
 ("the-athletic", "Hey we're Nick and Jack", 1923, "workspace with Gemini", 1954, "Google Workspace", "high", "produced spot, URL; runs into DAI slot 1954"),
 ("the-daily-show", "You're listening to a quick ad", 0, "fees may apply", 30, "Carvana", "high", "pre-roll spot"),
 ("the-daily-show", "This episode is brought to you by PayPal", 649, "910 -457", 686, "PayPal", "high", "'brought to you by', URL"),
 ("the-daily-show", "There's the person you are", 1088, "for full details", 1182, "Hims", "high", "Hims spot, URL, Rx legal tail"),
 ("the-daily-show", "This episode is brought to you by PayPal", 1181, "910457", 1212, "PayPal", "high", "'brought to you by', URL"),
 ("the-daily-show", "Now at McDonald's the new", 1915, "Now at McDonald's", 1926, "McDonald's", "high", "produced spot"),
 ("science-vs", "This episode is brought to you by Chase", 125, "terms apply", 167, "Chase Sapphire Reserve", "high", "'brought to you by', URL"),
 ("science-vs", "Are you looking for support", 166, "lily com", 262, "Zepbound", "high", "Rx spot with safety info, URL"),
 ("science-vs", "Did you know that psoriatic", 946, "trimphayaradio com", 1048, "Tremfya", "high", "Rx spot x2 with safety info, URL; runs into DAI slot 1006"),
 ("science-vs", "At P -E -T -I", 1076, "to learn more", 1110, "Petivity", "high", "'brought to you by Petivity', URL; extends past DAI slot end 1083"),
]
B = [
 ("radiolab", "Leadership support for Radio", 1488, "Sloan Foundation", 1508, "foundation credits", "borderline", "funder credits, not a commercial message"),
 ("the-athletic", "before we finish up let's take a quick break", 1313, "subscribe on YouTube", 1336, "The Athletic Live (presented by Google Gemini)", "borderline", "network self-promo with a sponsor tag"),
 ("prof-g", "What's driving the markets", 4, "Listen now", 22, "Goldman Sachs markets podcast", "borderline", "podcast promo (already inside DAI slot 0-94)"),
 ("the-daily-show", "Explore more shows from the Daily Show", 1956, "Paramount Plus", 1977, "Daily Show network promo", "borderline", "own-network promo"),
]
out = {"version": 1, "method": "hand review of A-side transcripts around DAI slots, pipeline blocks and ad-cue words (Exp 18); edges = word timestamps refined to log-mel change-point peak (p90) within 3 s in the gap", "audio_side": "A", "episodes": {}}
for lst, kind in ((S, "ads"), (B, "borderline")):
    for ep, sa, st, ea, et, lab, conf, why in lst:
        k = key(ep); s, _ = find(k, sa, st); e, _ = find(k, ea, et, last=True)
        s2, sm = edge(k, s, "start"); e2, em = edge(k, e, "end")
        out["episodes"].setdefault(k, {"ads": [], "borderline": []})[kind].append(
            {"start": s2, "end": e2, "label": lab, "confidence": conf, "reason": why, "edge_source": f"{sm}/{em}"})
for k in data: out["episodes"].setdefault(k, {"ads": [], "borderline": []})
p = "/workspace/podcast-ad-removal-pipeline/eval_work/real_audio_gt/dai/gt/gt_supplemental.json"
json.dump(out, open(p, "w"), indent=1)
for k, v in out["episodes"].items():
    print(k[:30], [(a["start"], a["end"], a["label"], a["edge_source"]) for a in v["ads"]], "| borderline", len(v["borderline"]))
