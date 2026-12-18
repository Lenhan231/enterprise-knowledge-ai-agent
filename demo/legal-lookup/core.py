"""Pipeline of the chosen thesis config (aiteam MaxP -> top 30 -> reranker MaxP), copied from the frozen experiment code
so the demo does not pull in the RQ1 dependency chain:
  dense windows: artifacts/zalo-legal/rq4/scripts/rq4_fix.py (510 tokens, stride 256, score = max over windows)
  rerank MaxP:   artifacts/zalo-legal/rq3/rerank.py score_question (half-overlapping windows, raw logits)."""
import numpy as np

WIN, STRIDE, CANDIDATE_K = 510, 256, 30


def window_starts(n_tokens, size=WIN, stride=STRIDE):
    return [0] if n_tokens <= size else list(range(0, n_tokens - size, stride)) + [n_tokens - size]


def split_windows(texts, tok, size=WIN):
    """Returns (window texts, owner index per window), same rule as rq4_fix.py."""
    wins, owner = [], []
    for i, text in enumerate(texts):
        ids = tok(text, add_special_tokens=False)["input_ids"]
        starts = window_starts(len(ids), size)
        for s in starts:
            wins.append(text if len(starts) == 1 else tok.decode(ids[s: s + size]))
            owner.append(i)
    return wins, np.asarray(owner)


def maxp_dense(win_vecs, owner, n_docs, qvec):
    """Score of each article = best window cosine (vectors are normalized)."""
    firsts = np.searchsorted(owner, np.arange(n_docs))
    return np.maximum.reduceat(win_vecs @ qvec, firsts)


def rerank_maxp(ce, query, passages, max_len=512):
    """Raw-logit score per passage, max over windows overlapping by half (rq3/rerank.py)."""
    tok = ce.tokenizer
    budget = max_len - len(tok(query, add_special_tokens=False)["input_ids"]) - 4  # 4 = <s> </s></s> </s>
    pairs, owner, h = [], [], budget // 2
    for j, p in enumerate(passages):
        ids = tok(p, add_special_tokens=False)["input_ids"]
        for s in range(0, len(ids) - budget + h, h) if len(ids) > budget else [0]:
            pairs.append((query, tok.decode(ids[s:s + budget]) if len(ids) > budget else p))
            owner.append(j)
    raw = ce.predict(pairs, batch_size=32, show_progress_bar=False)
    best = [float("-inf")] * len(passages)
    for j, v in zip(owner, raw):
        best[j] = max(best[j], float(v))
    return best
