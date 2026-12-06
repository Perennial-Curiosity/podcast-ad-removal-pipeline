"""Exp 24: PAD_SEMANTIC_EDGE (semantic sentence-level edge scan)."""
import os, sys, json, struct
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "pipeline"))
import run_pipeline as rp

def seq(text, t0, step=0.4):
    return [(round(t0 + i * step, 2), round(t0 + i * step + 0.3, 2), " " + w)
            for i, w in enumerate(text.split())]

def episode():
    """content, two ad sentences, content. Ad sentences contain the token ADX."""
    w = seq("we talked about routers today. it was fun to discuss.", 0.0)
    a1 = seq("ADX this show is brought to you by acme.", w[-1][1] + 1.2)
    a2 = seq("ADX acme makes great things for you.", a1[-1][1] + 0.5)
    a3 = seq("ADX go to acme dot com slash show.", a2[-1][1] + 0.5)
    c = seq("ok back to the router topic now. more talk here follows.", a3[-1][1] + 1.2)
    return w, a1, a2, a3, c

HEAD = {"w": [], "b": 0.0, "tau": 0.5}

def fake_probs(sents, model_dir, head):
    return np.array([0.9 if "ADX" in t else 0.05 for _, _, t in sents])

def run(blocks, words, sponsors=(), maxmove=20.0, monkeypatch=None):
    monkeypatch.setattr(rp, "_sem_probs", fake_probs)
    return rp._semantic_edges(blocks, words, list(sponsors), model_dir=os.path.dirname(__file__), head=HEAD, maxmove=maxmove)

def test_flag_default_off():
    assert os.environ.get("PAD_SEMANTIC_EDGE") is None
    assert rp.SEMANTIC_EDGE is False

def test_sentence_split():
    w, a1, a2, a3, c = episode()
    ss = rp._sem_sentences(w + a1 + a2 + a3 + c)
    assert len(ss) == 7
    assert ss[2][0] == a1[0][0] and ss[2][1] == a1[-1][1]

def test_no_head_or_model_is_noop(monkeypatch):
    w, a1, a2, a3, c = episode()
    monkeypatch.delenv("PAD_SEMANTIC_HEAD", raising=False)
    b = [(a2[0][0], a3[-1][1], "ad")]
    assert rp._semantic_edges(b, w + a1 + a2 + a3 + c, []) == b
    assert rp._semantic_edges(b, w + a1 + a2 + a3 + c, [], model_dir="/nonexistent", head=HEAD) == b

def test_extends_start_outward_through_adlike_sentences(monkeypatch):
    w, a1, a2, a3, c = episode()
    (s, e, l), = run([(a2[0][0], a3[-1][1], "ad")], w + a1 + a2 + a3 + c, monkeypatch=monkeypatch)
    assert s == a1[0][0] and e == a3[-1][1] and l == "ad"

def test_moves_start_inward_past_content(monkeypatch):
    w, a1, a2, a3, c = episode()
    (s, e, _), = run([(w[0][0], a3[-1][1], "ad")], w + a1 + a2 + a3 + c, monkeypatch=monkeypatch)
    assert s == a1[0][0]

def test_moves_end_inward_and_outward(monkeypatch):
    w, a1, a2, a3, c = episode()
    (s, e, _), = run([(a1[0][0], c[-1][1], "ad")], w + a1 + a2 + a3 + c, monkeypatch=monkeypatch)
    assert e == a3[-1][1]
    (s, e, _), = run([(a1[0][0], a2[-1][1], "ad")], w + a1 + a2 + a3 + c, monkeypatch=monkeypatch)
    assert e == a3[-1][1]

def test_inward_move_never_drops_sponsor_mention(monkeypatch):
    w, a1, a2, a3, c = episode()
    sp = [{"label": "Routers", "variants": ["routers"]}]
    (s, e, _), = run([(w[0][0], a3[-1][1], "ad")], w + a1 + a2 + a3 + c, sponsors=sp, monkeypatch=monkeypatch)
    assert s == w[0][0]

def test_maxmove_cap(monkeypatch):
    w, a1, a2, a3, c = episode()
    b = [(a2[0][0], a3[-1][1], "ad")]
    assert run(b, w + a1 + a2 + a3 + c, maxmove=1.0, monkeypatch=monkeypatch)[0][:2] == b[0][:2]

def test_never_crosses_neighbour(monkeypatch):
    w, a1, a2, a3, c = episode()
    words = w + a1 + a2 + a3 + c
    prev = (0.0, a1[2][0], "other")
    out = run([prev, (a2[0][0], a3[-1][1], "ad")], words, monkeypatch=monkeypatch)
    assert out[1][0] >= out[0][1]

def test_static_model_embed(tmp_path):
    from tokenizers import Tokenizer, models, pre_tokenizers
    vocab = {"[UNK]": 0, "[CLS]": 1, "[SEP]": 2, "hello": 3, "world": 4}
    tok = Tokenizer(models.WordLevel(vocab, unk_token="[UNK]")); tok.pre_tokenizer = pre_tokenizers.Whitespace()
    tok.save(str(tmp_path / "tokenizer.json"))
    emb = np.array([[0, 0], [9, 9], [9, 9], [1, 0], [0, 1]], np.float32)
    hdr = json.dumps({"embeddings": {"dtype": "F32", "shape": [5, 2], "data_offsets": [0, emb.nbytes]}}).encode()
    (tmp_path / "model.safetensors").write_bytes(struct.pack("<Q", len(hdr)) + hdr + emb.tobytes())
    E = rp._sem_embed(["hello world", "hello"], str(tmp_path))
    assert np.allclose(E[0], [2 ** -0.5, 2 ** -0.5], atol=1e-5) and np.allclose(E[1], [1, 0])
    X = rp._sem_features(E)
    assert X.shape == (2, 6) and np.allclose(X[0, :2], 0) and np.allclose(X[1, 4:], 0)
