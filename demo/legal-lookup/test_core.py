import numpy as np
from core import maxp_dense, split_windows, window_starts


def fake_tok(text, add_special_tokens=False):
    return {"input_ids": list(range(len(text.split())))}
fake_tok.decode = lambda ids: " ".join(map(str, ids))


def test_windows_cover_long_article():
    assert window_starts(100) == [0]
    s = window_starts(1000)
    assert s[0] == 0 and s[-1] == 1000 - 510 and all(b - a <= 256 for a, b in zip(s, s[1:]))


def test_maxp_takes_best_window_per_article():
    wins, owner = split_windows(["a " * 5, "b " * 1000], fake_tok)
    assert owner[0] == 0 and (owner[1:] == 1).all()
    vecs = np.zeros((len(wins), 2), np.float32); vecs[0] = [0.5, 0]; vecs[-1] = [0.9, 0]
    assert np.allclose(maxp_dense(vecs, owner, 2, np.array([1.0, 0.0])), [0.5, 0.9])
