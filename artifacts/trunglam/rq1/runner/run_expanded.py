#!/usr/bin/env python3
"""Run the seven fixed RQ1 retrieval configurations."""

from __future__ import annotations

import argparse
import gc
import json
import os
import re
import sys
import traceback
import uuid
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from typing import Any

from config import (
    ADDITIONAL_METHOD, HYBRID_RERANK_METHOD, MATRIX_PATH, METHODS, RERANKER_METHOD,
    RERANKER_REVISION, TOP_K,
)
from data import load_and_validate, load_multichunk
from package import MERGED_PACKAGE_ID, MULTICHUNK, PROVENANCE_PACKAGES, sha256, verify_package
from report import emit_stage, now, run_v2_benchmark_report, write_json, write_merged_results, write_split_results
from scoring import score_multichunk, select_on_dev, summarize_split


def import_retrieval():
    emit_stage("import_dependencies")
    try:
        import retrieval  # noqa: E402
    except ModuleNotFoundError as exc:
        missing_module = exc.name if isinstance(exc.name, str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]*", exc.name) else "unknown"
        exception_class = type(exc).__name__
        print(f"RQ1_IMPORT_FAILURE missing_module={missing_module} exception={exception_class}", flush=True)
        traceback.print_exc(file=sys.stderr)
        raise SystemExit(1) from None
    return retrieval


def run_probe(device: str) -> None:
    try:
        retrieval = import_retrieval()
        retrieval.probe_models(device)
    except SystemExit:
        raise
    except Exception as exc:
        exception_class = type(exc).__name__
        missing_module = getattr(exc, "name", None) if isinstance(exc, ModuleNotFoundError) else None
        if not isinstance(missing_module, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]*", missing_module):
            missing_module = "unknown" if isinstance(exc, ModuleNotFoundError) else None
        suffix = f" missing_module={missing_module}" if missing_module else ""
        print(f"RQ1_PROBE_FAILURE exception={exception_class}{suffix}", flush=True)
        traceback.print_exc(file=sys.stderr)
        raise SystemExit(1) from None
    print("RQ1_PROBE_OK", flush=True)


def run_seen_test(retrieval, model, dense_doc_vectors, reranker, data):
    # The test split was already scored in run01; this pass is explicitly diagnostic.
    queries = data["split_queries"]["test"]
    stage_timings = {}
    emit_stage("bm25_test")
    stage_started = perf_counter()
    bm25, _, bm25_positive = retrieval.bm25_rank(data["docs"], queries)
    stage_timings["bm25"] = perf_counter() - stage_started
    emit_stage("tfidf_test")
    stage_started = perf_counter()
    tfidf, _, tfidf_positive, _ = retrieval.tfidf_rank(data["docs"], queries)
    stage_timings["tfidf"] = perf_counter() - stage_started
    emit_stage("dense_encode_test")
    stage_started = perf_counter()
    dense, _ = retrieval.encode_dense_queries(model, data["docs"], dense_doc_vectors, queries)
    stage_timings["dense"] = perf_counter() - stage_started
    emit_stage("rrf_test")
    stage_started = perf_counter()
    hybrid, _ = retrieval.rrf_rank(bm25, bm25_positive, dense, [row["query_id"] for row in queries])
    stage_timings["hybrid_fusion"] = perf_counter() - stage_started
    stage_started = perf_counter()
    three_way, _ = retrieval.three_way_rrf(bm25, bm25_positive, tfidf, tfidf_positive, dense, [row["query_id"] for row in queries])
    stage_timings["three_way_fusion"] = perf_counter() - stage_started
    emit_stage("tfidf_rerank_test", RERANKER_REVISION)
    reranked, candidate_pools, candidate_sufficiency, stage_timings["cross_encoder_rerank"] = retrieval.rerank_tfidf_top20(
        tfidf, data["docs"], queries, data["evidence_by_query"], reranker,
    )
    (hybrid_reranked, hybrid_candidate_pools, hybrid_candidate_sufficiency,
     stage_timings["hybrid_cross_encoder_rerank"], _) = retrieval.rerank_hybrid_top30(
        hybrid, data["docs"], queries, data["evidence_by_query"], reranker, include_scores=True,
    )
    rankings = {"bm25": bm25, "tfidf": tfidf, "dense": dense,
                             "hybrid_bm25_dense_rrf": hybrid, ADDITIONAL_METHOD: three_way,
                             RERANKER_METHOD: reranked, HYBRID_RERANK_METHOD: hybrid_reranked}
    warnings = []
    for method, positive_counts in (("bm25", bm25_positive), ("tfidf", tfidf_positive)):
        for qid, count in positive_counts.items():
            if count < TOP_K:
                warnings.append({"split": "test", "method": method, "query_id": qid,
                                 "warning": "fewer_than_5_positive_score_matches; zero-score fallback remains chunk-ID ordered",
                                 "positive_score_matches": count})
    metrics, predictions = summarize_split(
        rankings, data, "test", candidate_pools, candidate_sufficiency,
        hybrid_candidate_pools=hybrid_candidate_pools,
        hybrid_candidate_sufficiency=hybrid_candidate_sufficiency,
    )
    return metrics, predictions, stage_timings, warnings


def run_benchmark(args, package, data, matrix, multichunk, merged, is_v2_benchmark) -> None:
    package_id = package["manifest"]["package_id"]
    retrieval = import_retrieval()
    from sentence_transformers import SentenceTransformer  # noqa: E402
    emit_stage("import_torch")
    runtime = retrieval.setup_inference(args.device)
    device = runtime["device"]
    method_config = json.loads(MATRIX_PATH.read_text(encoding="utf-8"))
    fixed_configs = method_config["control_methods"] + method_config["additional_methods"]
    for method in fixed_configs:
        if "device" in method["config"]:
            method["config"]["device"] = device

    run_id = "trunglam-rq1-kaggle-expanded-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
    output_dir = args.output_root.expanduser().resolve() / run_id
    output_dir.mkdir(parents=True, exist_ok=False)
    config = {
        "run_id": run_id,
        "profile": ("rq1-merged-v7" if merged else
                    "rq1-clean-single-benchmark-v3" if package_id == "trunglam-rq1-kaggle-private-v3" else
                    "rq1-single-verified-population-benchmark-v2" if is_v2_benchmark else matrix["run_profile"]),
        "source_run_id": matrix["source_run_id"],
        "dataset_ref": args.expected_dataset_ref,
        "dataset_version": args.expected_dataset_version,
        "dataset_manifest_sha256": package["manifest_sha256"],
        "source_snapshot": package["manifest"].get("source_snapshot", {}),
        "methods": METHODS,
        "predeclared_method_configs": fixed_configs,
        "runtime": runtime,
        "method_matrix_sha256": sha256(MATRIX_PATH),
        "chunker": matrix["shared"]["chunker"],
        "top_k": TOP_K,
        "selection": ({"benchmark": "all verified scored IDs", "primary": "full_evidence@5",
                       "method_tie_break": "fixed predeclared method order"} if is_v2_benchmark else matrix["shared"]["selection"]),
        "test_status": (None if is_v2_benchmark else "seen_test_diagnostic"),
        "test_was_used_for_selection": None if merged else False,
        "protocol": ("single benchmark over all verified scored IDs; historical split metadata used only for integrity provenance" if is_v2_benchmark else "legacy dev/test"),
    }
    if multichunk:
        config[MULTICHUNK] = multichunk["integrity"]
    write_json(output_dir / "run_config.json", config)
    started = now()
    write_json(output_dir / "run_started.json", {"run_id": run_id, "status": "running", "started_at_utc": started})

    emit_stage("load_encoder_revision", retrieval.MODEL_REVISION)
    model = SentenceTransformer(retrieval.MODEL_NAME, revision=retrieval.MODEL_REVISION,
                                device=device, local_files_only=False).float().eval()
    model.max_seq_length = retrieval.MAX_SEQ_LENGTH
    emit_stage("encoder_loaded", retrieval.MODEL_REVISION)
    retrieval.probe_encoder(model)

    # Sequential model residency for the single-benchmark path: the encoder is only needed for
    # dense encoding, so it is freed before the CrossEncoder is loaded. The legacy dev/test path
    # re-encodes test queries later and therefore keeps both models resident as before.
    reranker = None
    reranker_model_load_seconds = 0.0
    if not is_v2_benchmark:
        reranker, reranker_model_load_seconds = retrieval.load_reranker(device)

    all_rankings: dict[str, dict[str, dict[str, list[str]]]] = {}
    all_scores: dict[str, dict[str, dict[str, dict[str, float]]]] = {}
    candidate_pools_by_split: dict[str, dict[str, list[str]]] = {}
    candidate_sufficiency_by_split: dict[str, dict[str, float]] = {}
    hybrid_candidate_pools_by_split: dict[str, dict[str, list[str]]] = {}
    hybrid_candidate_sufficiency_by_split: dict[str, dict[str, float]] = {}
    timings_by_split: dict[str, dict[str, float]] = {}
    dense_doc_vectors = None
    warnings: list[dict[str, Any]] = []
    splits = ("benchmark",) if is_v2_benchmark else ("dev",)
    multichunk_results = None
    if multichunk:
        splits += (MULTICHUNK,)
    for split in splits:
        is_multichunk = split == MULTICHUNK
        queries = multichunk["queries"] if is_multichunk else data["split_queries"][split]
        evidence = multichunk["evidence"] if is_multichunk else data["evidence_by_query"]
        stage_timings: dict[str, float] = {}
        if not is_v2_benchmark: emit_stage("bm25_dev")
        stage_started = perf_counter()
        bm25, bm25_scores, bm25_positive = retrieval.bm25_rank(data["docs"], queries, deterministic_terms=merged)
        stage_timings["bm25"] = perf_counter() - stage_started
        if not is_v2_benchmark: emit_stage("tfidf_dev")
        stage_started = perf_counter()
        tfidf, tfidf_scores, tfidf_positive, _ = retrieval.tfidf_rank(data["docs"], queries)
        stage_timings["tfidf"] = perf_counter() - stage_started
        if not is_v2_benchmark: emit_stage("dense_encode_dev")
        stage_started = perf_counter()
        if is_multichunk:
            dense, dense_scores = multichunk_dense
        else:
            dense, dense_scores, dense_doc_vectors, _ = retrieval.encode_dense(model, data["docs"], queries)
            stage_timings["dense"] = perf_counter() - stage_started
            if multichunk:
                # Preserve v5 encoder batches and reuse its corpus embeddings.
                multichunk_dense = retrieval.encode_dense_queries(model, data["docs"], dense_doc_vectors, multichunk["queries"])
        if not is_v2_benchmark: emit_stage("rrf_dev")
        stage_started = perf_counter()
        hybrid, hybrid_scores = retrieval.rrf_rank(bm25, bm25_positive, dense, [row["query_id"] for row in queries])
        stage_timings["hybrid_fusion"] = perf_counter() - stage_started
        stage_started = perf_counter()
        three_way, three_way_scores = retrieval.three_way_rrf(bm25, bm25_positive, tfidf, tfidf_positive, dense, [row["query_id"] for row in queries])
        stage_timings["three_way_fusion"] = perf_counter() - stage_started
        if reranker is None:
            # Dense rankings and document vectors are already in memory; drop the encoder first.
            model = None
            gc.collect()
            reranker, reranker_model_load_seconds = retrieval.load_reranker(device)
        if not is_v2_benchmark: emit_stage("tfidf_rerank_dev", RERANKER_REVISION)
        rerank_result = retrieval.rerank_tfidf_top20(
            tfidf, data["docs"], queries, evidence, reranker, include_scores=is_v2_benchmark,
        )
        if is_v2_benchmark:
            reranked, candidate_pools, candidate_sufficiency, stage_timings["cross_encoder_rerank"], reranker_scores = rerank_result
        else:
            reranked, candidate_pools, candidate_sufficiency, stage_timings["cross_encoder_rerank"] = rerank_result
        (hybrid_reranked, hybrid_candidate_pools, hybrid_candidate_sufficiency,
         stage_timings["hybrid_cross_encoder_rerank"], hybrid_reranker_scores) = retrieval.rerank_hybrid_top30(
            hybrid, data["docs"], queries, evidence, reranker, include_scores=True,
        )
        all_rankings[split] = {
            "bm25": bm25, "tfidf": tfidf, "dense": dense,
            "hybrid_bm25_dense_rrf": hybrid, ADDITIONAL_METHOD: three_way, RERANKER_METHOD: reranked,
            HYBRID_RERANK_METHOD: hybrid_reranked,
        }
        all_scores[split] = {
            "bm25": bm25_scores, "tfidf": tfidf_scores, "dense": dense_scores,
            "hybrid_bm25_dense_rrf": hybrid_scores, ADDITIONAL_METHOD: three_way_scores,
            HYBRID_RERANK_METHOD: hybrid_reranker_scores,
        }
        if is_v2_benchmark:
            all_scores[split][RERANKER_METHOD] = reranker_scores
        if is_multichunk:
            multichunk_results = score_multichunk(multichunk, all_rankings[split], all_scores[split])
            continue
        candidate_pools_by_split[split] = candidate_pools
        candidate_sufficiency_by_split[split] = candidate_sufficiency
        hybrid_candidate_pools_by_split[split] = hybrid_candidate_pools
        hybrid_candidate_sufficiency_by_split[split] = hybrid_candidate_sufficiency
        timings_by_split[split] = stage_timings
        for method, positive_counts in (("bm25", bm25_positive), ("tfidf", tfidf_positive)):
            for qid, count in positive_counts.items():
                if count < TOP_K:
                    warnings.append({"split": split, "method": method, "query_id": qid,
                                     "warning": "fewer_than_5_positive_score_matches; zero-score fallback remains chunk-ID ordered",
                                     "positive_score_matches": count})
    if merged:
        write_merged_results(output_dir, config, started, data, all_rankings["benchmark"], all_scores["benchmark"],
                             timings_by_split["benchmark"], warnings, reranker_model_load_seconds)
        return
    metric_bucket = "benchmark" if is_v2_benchmark else "dev"
    dev_metrics, dev_predictions = summarize_split(
        all_rankings[metric_bucket], data, metric_bucket, candidate_pools_by_split[metric_bucket],
        candidate_sufficiency_by_split[metric_bucket], include_strata=not is_v2_benchmark,
        hybrid_candidate_pools=hybrid_candidate_pools_by_split[metric_bucket],
        hybrid_candidate_sufficiency=hybrid_candidate_sufficiency_by_split[metric_bucket],
    )
    if is_v2_benchmark:
        run_v2_benchmark_report(args, package, data, output_dir, run_id, started,
                                dev_metrics, dev_predictions, all_rankings["benchmark"],
                                all_scores["benchmark"], all_scores["benchmark"][RERANKER_METHOD], timings_by_split["benchmark"],
                                warnings, reranker_model_load_seconds, method_config, runtime, multichunk_results)
        return
    emit_stage("dev_selection_lock")
    selected = select_on_dev(dev_metrics)
    selection_lock = {
        "run_id": run_id,
        "selected_on_dev": selected,
        "selection_metric": "macro full_evidence@5",
        "tie_break": ["macro ndcg@5", "macro mrr@5", "fixed method order"],
        "dev_metrics": dev_metrics,
        "locked_at_utc": now(),
        "test_status": "seen_test_diagnostic; not used for selection",
    }
    write_json(output_dir / "dev_selection.json", selection_lock)
    print("DEV_SELECTION_LOCKED " + json.dumps({"run_id": run_id, "selected_on_dev": selected}, ensure_ascii=False), flush=True)

    test_metrics, test_predictions, timings_by_split["test"], test_warnings = run_seen_test(
        retrieval, model, dense_doc_vectors, reranker, data,
    )
    warnings.extend(test_warnings)
    predictions = dev_predictions + test_predictions
    for row in predictions:
        row["run_id"] = run_id
    write_split_results(args, package, data, method_config, output_dir, run_id, started, runtime,
                        selected, dev_metrics, test_metrics, predictions, timings_by_split,
                        warnings, reranker_model_load_seconds)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--smoke", action="store_true", help="import retrieval dependencies and exercise seven-method plumbing on synthetic rows")
    parser.add_argument("--probe-only", action="store_true", help="load pinned models and validate synthetic inputs before any dataset access")
    parser.add_argument("--dataset-root", type=Path)
    parser.add_argument("--expected-dataset-ref")
    parser.add_argument("--expected-dataset-version", type=int)
    parser.add_argument("--expected-manifest-sha256")
    parser.add_argument("--preflight-only", action="store_true", help="verify the pinned private package and exit before retrieval/model loading")
    parser.add_argument("--output-root", type=Path, default=Path("/kaggle/working/trunglam-rq1-runs"))
    parser.add_argument("--device", choices=("auto", "cuda", "cpu"), default="auto",
                        help="model inference device; auto selects available CUDA, else CPU")
    args = parser.parse_args()
    os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")
    if args.probe_only:
        run_probe(args.device)
        return

    if args.smoke:
        import_retrieval()
        from smoke_checks import run_smoke

        run_smoke()
        return
    if not all((args.dataset_root, args.expected_dataset_ref, args.expected_dataset_version, args.expected_manifest_sha256)):
        parser.error("full mode requires dataset root, exact dataset ref, version, and manifest SHA-256; there is no dataset fallback")

    matrix = json.loads(MATRIX_PATH.read_text(encoding="utf-8"))
    if METHODS != [row["id"] for row in matrix["control_methods"] + matrix["additional_methods"]]:
        raise ValueError("method matrix and implementation order differ")
    emit_stage("package_preflight")
    package = verify_package(args.dataset_root, args.expected_dataset_ref, args.expected_dataset_version, args.expected_manifest_sha256)
    data = load_and_validate(package, matrix)
    multichunk = load_multichunk(package["root"], data) if package["with_multichunk"] else None
    package_id = package["manifest"]["package_id"]
    merged = package_id == MERGED_PACKAGE_ID
    is_v2_benchmark = package_id in PROVENANCE_PACKAGES | {"trunglam-rq1-kaggle-private-v2", "trunglam-rq1-kaggle-private-v3"}
    preflight = {**data["validation_counts"], "manifest_sha256": package["manifest_sha256"]}
    if multichunk:
        preflight[MULTICHUNK] = multichunk["integrity"]
    print("PREFLIGHT_OK " + json.dumps(preflight), flush=True)
    if args.preflight_only:
        print(json.dumps({"status": "preflight_ok", "retrieval_started": False, "model_loaded": False}), flush=True)
        return
    run_benchmark(args, package, data, matrix, multichunk, merged, is_v2_benchmark)


if __name__ == "__main__":
    main()
