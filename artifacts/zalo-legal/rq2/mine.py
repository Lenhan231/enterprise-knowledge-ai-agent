#!/usr/bin/env python3
"""Mine hard negatives for the train questions (README.md, "Đào hard negative"). Writes ids only.
Identical-text copies of a gold article (../dups.py) are never negatives: they count as gold, as in rq3/train.py.

  python mine.py --model bgem3 --train-root /tmp/zalo-train --out negatives.jsonl --cache /tmp/rq2-cache
"""
from __future__ import annotations

import argparse
import random
import sys
from itertools import zip_longest
from pathlib import Path
from time import perf_counter

import common as C
import numpy as np

sys.path.append(str(C.ZL))
from dups import canonical  # noqa: E402


def pick(dense, lexical, positives, sim, pos_sim, n=C.N_NEG, margin=C.MARGIN, skip=C.SKIP_TOP):
    """Interleave dense and BM25 candidates (dense first), skip positives, repeats and any candidate whose base-model
    cosine to the query exceeds margin * the lowest positive cosine. skip: the first `skip` non-gold candidates of each
    list are never negatives (likely unlabeled positives; like rq3 --skip-top). Returns (negatives, n_dropped_by_margin)."""
    top = [c for lst in (dense, lexical) for c in [c for c in lst if c not in positives][:skip]]
    out, seen, dropped = [], set(positives) | set(top), 0  # skip=0 gives exactly the first run's negatives
    for pair in zip_longest(dense, lexical):
        for c in pair:
            if c is None or c in seen:
                continue
            seen.add(c)
            if sim(c) > margin * pos_sim:
                dropped += 1
                continue
            out.append(c)
            if len(out) == n:
                return out, dropped
    return out, dropped


def run(cfg, train_root: Path, out: Path, cache: Path | None, device: str, emb_cache: Path | None = None,
        skip_top: int = C.SKIP_TOP):
    data = C.load(train_root)
    docs, queries, qrels = data["docs"], data["queries"], data["qrels"]
    ids = [d["_id"] for d in docs]
    index = {d: i for i, d in enumerate(ids)}
    canon, members = canonical(docs), {}
    for d in ids:
        members.setdefault(canon[d], []).append(d)
    t0 = perf_counter()
    bm, _ = C.bm25(docs, queries, cache / "bm25_train.pkl" if cache else None, keep=C.POOL)
    bm25_secs = perf_counter() - t0
    model = C.load_model(cfg, device)
    dv, corpus_secs = C.corpus_embeddings(model, cfg, docs, C.emb_file(emb_cache, cfg, data))
    qv = C.encode(model, [q["text"] for q in queries], cfg["qp"])
    del model
    rng = random.Random(C.SEED)
    rows, dropped, filled, from_dense, copies_in_pool, q_with_copy = [], 0, 0, 0, 0, 0
    for i, q in enumerate(queries):
        qid = q["query_id"]
        s = dv @ qv[i]
        k = min(C.POOL, len(ids))
        top = np.argpartition(-s, k - 1)[:k]
        dense = [ids[j] for j in top[np.argsort(-s[top], kind="stable")]]
        pos = sorted(qrels[qid])
        copies = [c for p in pos for c in members[canon[p]] if c not in qrels[qid]]  # unlabeled identical-text gold
        n_in = len(set(copies) & (set(dense) | set(bm[qid])))
        copies_in_pool, q_with_copy = copies_in_pool + n_in, q_with_copy + (n_in > 0)
        negs, d = pick(dense, bm[qid], pos + copies, lambda c: float(s[index[c]]), min(float(s[index[p]]) for p in pos),
                       skip=skip_top)
        dropped += d
        from_dense += sum(c in dense for c in negs)
        while len(negs) < C.N_NEG:  # rare: pools exhausted by positives/margin
            c = ids[rng.randrange(len(ids))]
            if c not in qrels[qid] and c not in copies and c not in negs:
                negs.append(c)
                filled += 1
        rows += [{"query_id": qid, "positive_id": p, "negative_ids": negs} for p in pos]
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(C.json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    stats = {"model": cfg["name"], "revision": cfg["revision"], "queries": len(queries), "rows": len(rows),
             "n_neg": C.N_NEG, "pool": C.POOL, "margin": C.MARGIN, "skip_top": skip_top, "dropped_by_margin": dropped,
             "filled_random": filled, "negatives_from_dense_pool": from_dense,
             "gold_copies_excluded": copies_in_pool, "questions_with_gold_copy_in_pool": q_with_copy,
             "negatives_total": C.N_NEG * len(queries), "bm25_seconds": round(bm25_secs, 1),
             "corpus_encode_seconds": None if corpus_secs is None else round(corpus_secs, 1),
             "seconds": round(perf_counter() - t0, 1), "peak_gpu_mb": C.peak_mb()}
    C.write_json(out.with_name("mine_stats.json"), stats)
    print("mine", stats, flush=True)
    return stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", choices=sorted(C.MODELS), required=True)
    ap.add_argument("--train-root", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--cache", type=Path, help="folder for the BM25 train pickle")
    ap.add_argument("--emb-cache", type=Path, help="folder for the base corpus vectors (reused by evaluate.py)")
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--skip-top", type=int, default=C.SKIP_TOP, help="first N non-gold candidates of each list skipped")
    a = ap.parse_args()
    run(C.MODELS[a.model], a.train_root, a.out, a.cache, a.device, a.emb_cache, a.skip_top)


if __name__ == "__main__":
    main()
