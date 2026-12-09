#!/usr/bin/env python3
"""Run the seven fixed RQ1 retrieval configurations on one dataset folder."""

from __future__ import annotations

import argparse
import copy
import gc
import json
import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter

from config import (
    ADDITIONAL_METHOD, HYBRID_RERANK_METHOD, MAX_SEQ_LENGTH, METHOD_CONFIGS, MODEL_NAME, MODEL_REVISION,
    RERANKER_METHOD, SELECTION, TOP_K,
)
from evaluation.report import write_results
from tools.data import load, sha256
from tools.output import emit_stage, now, write_json


def run_benchmark(data: dict, output_root: Path, requested_device: str) -> None:
    from sentence_transformers import SentenceTransformer

    from methods import dense as dense_method, fusion, lexical, rerank  # imported here so --check-only needs no torch
    from tools.runtime import setup_inference

    runtime = setup_inference(requested_device)
    device = runtime["device"]
    configs = copy.deepcopy(METHOD_CONFIGS)
    for row in configs:
        if "device" in row["config"]:
            row["config"]["device"] = device

    run_id = "trunglam-rq1-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
    output_dir = output_root.expanduser().resolve() / run_id
    output_dir.mkdir(parents=True, exist_ok=False)
    config = {"run_id": run_id, "runtime": runtime, "config_sha256": sha256(Path(__file__).with_name("config.py")),
              "predeclared_method_configs": configs, "top_k": TOP_K, "dataset_file_sha256": data["file_hashes"],
              "selection": SELECTION}
    write_json(output_dir / "run_config.json", config)
    started = now()

    emit_stage("load_encoder_revision", MODEL_REVISION)
    model = SentenceTransformer(MODEL_NAME, revision=MODEL_REVISION,
                                device=device, local_files_only=False).float().eval()
    model.max_seq_length = MAX_SEQ_LENGTH
    dense_method.probe_encoder(model)

    # Steps 1-5: the five methods that need no reranker (methods/).
    docs, queries, evidence = data["docs"], data["queries"], data["evidence"]
    qids = [row["query_id"] for row in queries]
    seconds: dict[str, float] = {}

    def timed(name, call):
        start = perf_counter()
        result = call()
        seconds[name] = perf_counter() - start
        return result

    bm25, bm25_scores, bm25_positive = timed("bm25", lambda: lexical.bm25_rank(docs, queries, deterministic_terms=True))
    tfidf, tfidf_scores, tfidf_positive = timed("tfidf", lambda: lexical.tfidf_rank(docs, queries))
    dense, dense_scores, _ = timed("dense", lambda: dense_method.encode_dense(model, docs, queries))
    hybrid, hybrid_scores = timed("hybrid_fusion", lambda: fusion.rrf_rank(bm25, bm25_positive, dense, qids))
    three_way, three_way_scores = timed("three_way_fusion", lambda: fusion.three_way_rrf(
        bm25, bm25_positive, tfidf, tfidf_positive, dense, qids))

    # Steps 6-7: rerank two candidate lists with the cross-encoder. Free the encoder first.
    model = None
    gc.collect()
    reranker, reranker_load_seconds = rerank.load_reranker(device)
    reranked, _, _, seconds["cross_encoder_rerank"], reranked_scores = rerank.rerank_tfidf_top20(
        tfidf, docs, queries, evidence, reranker, include_scores=True)
    hybrid_reranked, _, _, seconds["hybrid_cross_encoder_rerank"], hybrid_reranked_scores = rerank.rerank_hybrid_top30(
        hybrid, docs, queries, evidence, reranker, include_scores=True)

    rankings = {"bm25": bm25, "tfidf": tfidf, "dense": dense, "hybrid_bm25_dense_rrf": hybrid,
                ADDITIONAL_METHOD: three_way, RERANKER_METHOD: reranked, HYBRID_RERANK_METHOD: hybrid_reranked}
    scores = {"bm25": bm25_scores, "tfidf": tfidf_scores, "dense": dense_scores, "hybrid_bm25_dense_rrf": hybrid_scores,
              ADDITIONAL_METHOD: three_way_scores, RERANKER_METHOD: reranked_scores,
              HYBRID_RERANK_METHOD: hybrid_reranked_scores}
    warnings = [{"method": method, "query_id": qid, "positive_score_matches": count,
                 "warning": "fewer_than_5_positive_score_matches; zero-score fallback remains chunk-ID ordered"}
                for method, positive in (("bm25", bm25_positive), ("tfidf", tfidf_positive))
                for qid, count in positive.items() if count < TOP_K]
    write_results(output_dir, config, started, data, rankings, scores, seconds, warnings, reranker_load_seconds)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset-root", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, default=Path("/kaggle/working/runs"))
    parser.add_argument("--device", choices=("auto", "cuda", "cpu"), default="auto")
    parser.add_argument("--check-only", action="store_true", help="check the data files and stop before loading models")
    args = parser.parse_args()
    os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")
    data = load(args.dataset_root)
    print("DATA_OK " + json.dumps(data["validation_counts"]), flush=True)
    if not args.check_only:
        run_benchmark(data, args.output_root, args.device)


if __name__ == "__main__":
    main()
