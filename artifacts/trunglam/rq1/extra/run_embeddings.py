#!/usr/bin/env python3
"""Exploratory add-on to the frozen RQ1 result (NOT part of the seven frozen methods).

Asks: would a larger embedding model change the conclusion? For each model it runs dense retrieval, BM25 + dense RRF,
and BM25 + dense RRF top-30 + the same pinned cross-encoder rerank as the frozen method 7. It reuses the frozen
RQ1 code unchanged (methods/, evaluation/, tools/) and only swaps the encoder. CPU, FP32, seed 42."""
from __future__ import annotations

import argparse
import json
import os
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

RQ1 = Path(__file__).resolve().parents[1]  # the rq1/ folder that holds config.py, methods/, evaluation/, tools/
sys.path.insert(0, str(RQ1))

# Model pins. e5 models are trained with "query: " / "passage: " prefixes; bge-m3 needs none for dense retrieval.
MODELS = [
    {"name": "BAAI/bge-m3", "revision": "5617a9f61b028005a4858fdac845db406aefb181", "query_prefix": "", "passage_prefix": ""},
    {"name": "intfloat/multilingual-e5-base", "revision": "d128750597153bb5987e10b1c3493a34e5a4502a",
     "query_prefix": "query: ", "passage_prefix": "passage: "},
]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset-root", type=Path, required=True)
    ap.add_argument("--output-root", type=Path, required=True)
    ap.add_argument("--only", help="run a single model name (smoke test)")
    ap.add_argument("--limit-queries", type=int, default=0, help="smoke test only")
    args = ap.parse_args()
    os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")

    import gc
    import numpy as np
    from sentence_transformers import SentenceTransformer

    import config as cfg
    from evaluation.metrics import shared_tie_metrics
    from methods import fusion, lexical, rerank
    from methods.common import score_ordered
    from tools.data import load, sha256
    from tools.runtime import setup_inference

    data = load(args.dataset_root)
    docs, queries, evidence, qrels = data["docs"], data["queries"], data["evidence"], data["qrels"]
    if args.limit_queries:
        queries = queries[: args.limit_queries]
    qids = [q["query_id"] for q in queries]
    runtime = setup_inference("cpu")
    run_id = "rq1-extra-embeddings-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
    out = args.output_root / run_id
    out.mkdir(parents=True)

    bm25, bm25_scores, bm25_pos = lexical.bm25_rank(docs, queries, deterministic_terms=True)
    reranker, _ = rerank.load_reranker("cpu")
    doc_ids = [d["_id"] for d in docs]
    results, predictions = [], []

    def grade(model_name, method, ranked, scores, seconds):
        per_q = []
        for q in qids:
            m = shared_tie_metrics(ranked[q], scores[q], qrels[q], evidence[q])
            per_q.append(m)
            predictions.append({"model": model_name, "method": method, "query_id": q,
                                "top5_chunk_ids": ranked[q][: cfg.TOP_K], "full_evidence@5": m["full_evidence@5"]})
        full = np.array([m["full_evidence@5"] for m in per_q])
        rng = np.random.default_rng(cfg.SEED)
        idx = rng.integers(len(qids), size=(cfg.BOOTSTRAP_RESAMPLES, len(qids)))
        lo, hi = np.percentile(full[idx].mean(axis=1), [2.5, 97.5])
        results.append({"model": model_name, "method": method, "n": len(qids), "full_evidence_questions": int(full.sum()),
                        "full_evidence@5": float(full.mean()), "ci95": [float(lo), float(hi)],
                        "recall@5": float(np.mean([m["recall@5"] for m in per_q])),
                        "mrr@5": float(np.mean([m["mrr@5"] for m in per_q])),
                        "ndcg@5": float(np.mean([m["ndcg@5"] for m in per_q])),
                        "seconds_per_query": round(seconds / len(qids), 4)})
        print(model_name, method, results[-1]["full_evidence_questions"], "/", len(qids), flush=True)

    for spec in MODELS:
        if args.only and spec["name"] != args.only:
            continue
        started = perf_counter()
        model = SentenceTransformer(spec["name"], revision=spec["revision"], device="cpu").float().eval()
        model.max_seq_length = cfg.MAX_SEQ_LENGTH
        enc = lambda texts, prefix: model.encode([prefix + t for t in texts], batch_size=cfg.DENSE_BATCH_SIZE,
                                                 normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False)
        dv, qv = enc([d["text"] for d in docs], spec["passage_prefix"]), enc([q["text"] for q in queries], spec["query_prefix"])
        dense, dense_scores = {}, {}
        for i, q in enumerate(qids):
            dense[q] = score_ordered(doc_ids, dv @ qv[i], dense_scores.setdefault(q, {}))
        dense_seconds = perf_counter() - started
        del model
        gc.collect()
        hybrid, hybrid_scores = fusion.rrf_rank(bm25, bm25_pos, dense, qids)
        t = perf_counter()
        reranked, _, _, _, reranked_scores = rerank.rerank_hybrid_top30(hybrid, docs, queries, evidence, reranker, include_scores=True)
        rerank_seconds = perf_counter() - t
        grade(spec["name"], "dense", dense, dense_scores, dense_seconds)
        grade(spec["name"], "hybrid_bm25_dense_rrf", hybrid, hybrid_scores, dense_seconds)
        grade(spec["name"], "hybrid_bm25_dense_rrf30_mminilm_rerank_top5", reranked, reranked_scores, dense_seconds + rerank_seconds)

    (out / "run_config.json").write_text(json.dumps({
        "run_id": run_id, "purpose": "exploratory add-on, not part of the frozen RQ1 methods", "runtime": runtime,
        "models": MODELS, "reranker": {"model": cfg.RERANKER_MODEL, "revision": cfg.RERANKER_REVISION},
        "rq1_config_sha256": sha256(RQ1 / "config.py"), "dataset_file_sha256": data["file_hashes"],
        "top_k": cfg.TOP_K, "seed": cfg.SEED, "smoke_test_limit_queries": args.limit_queries or None}, indent=1) + "\n", encoding="utf-8")
    (out / "metrics.json").write_text(json.dumps({"run_id": run_id, "results": results}, indent=1) + "\n", encoding="utf-8")
    (out / "predictions.jsonl").write_text("".join(json.dumps(p) + "\n" for p in predictions), encoding="utf-8")
    print("DONE", out, flush=True)


if __name__ == "__main__":
    main()
