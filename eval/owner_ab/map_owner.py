"""Map owner hand-mark times (Muse's copy clock) onto our u286/u287 clock by
aligning Muse's transcript of the marked copy with ours around each edge."""
import json, re, difflib
def norm(t): return re.sub(r"[^a-z0-9]", "", t.lower())
def load(p):
    d = json.load(open(p)); return [(float(w[0]), float(w[1]), norm(w[2])) for w in d["words"] if norm(w[2])]
def map_t(src, dst, t, win=25.0):
    a = [w for w in src if t - win <= w[0] <= t + win]
    if not a: return None, 0
    # candidate region in dst: search broadly (offsets up to ±120 s)
    b = [w for w in dst if t - win - 150 <= w[0] <= t + win + 150]
    sm = difflib.SequenceMatcher(None, [x[2] for x in a], [x[2] for x in b], autojunk=False)
    pairs = [(a[m.a + k], b[m.b + k]) for m in sm.get_matching_blocks() for k in range(m.size)]
    if len(pairs) < 6: return None, len(pairs)
    # offset from the matched pairs nearest t (median of 6 closest)
    pairs.sort(key=lambda p: abs(p[0][0] - t))
    offs = sorted(p[1][0] - p[0][0] for p in pairs[:8])
    return round(t + offs[len(offs) // 2], 2), len(pairs)
if __name__ == "__main__":
    gt = {"286": json.load(open("/workspace/owner_gt/parsed/unsubscribe-286.json")),
          "287": json.load(open("/workspace/owner_gt/parsed/unsubscribe-287.json"))}
    out = {}
    for n in ("286", "287"):
        src = load(f"muse_{n}_transcript.json"); dst = load(f"u{n}_work/transcript/transcript.json")
        g = gt[n]; ads = g["ads"] if isinstance(g, dict) and "ads" in g else g
        out[n] = []
        for a in ads:
            s, e, lab = (a["start"], a["end"], a.get("label") or a.get("brand")) if isinstance(a, dict) else (a[0], a[1], a[2])
            kind = a.get("kind") or a.get("type") if isinstance(a, dict) else (a[3] if len(a) > 3 else "")
            ms, ns = map_t(src, dst, s); me, ne = map_t(src, dst, e)
            out[n].append({"label": lab, "kind": kind, "owner": [s, e], "mapped": [ms, me], "n_match": [ns, ne]})
            print(n, lab, kind, (s, e), "->", (ms, me), (ns, ne))
    json.dump(out, open("owner_mapped.json", "w"), indent=1)
