"""Measure diagnostics and write metrics, Markdown and provenance artifacts."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean
from typing import Any

from config import (
    ADDITIONAL_METHOD, BASELINE_METHODS, BM25_B, BM25_K1, HYBRID_RERANK_CANDIDATE_K,
    HYBRID_RERANK_METHOD, MATRIX_PATH, MAX_SEQ_LENGTH, METHODS, MODEL_NAME,
    MODEL_REVISION, RERANKER_BATCH_SIZE, RERANKER_CANDIDATE_K, RERANKER_MAX_LENGTH,
    RERANKER_METHOD, RERANKER_MODEL, RERANKER_REVISION, RRF_K, SEED, TOP_K,
)
from data import MERGED_SIZES, MERGED_SOURCE_COUNTS
from package import MULTICHUNK, sha256
from scoring import (
    BOOTSTRAP_RESAMPLES, evidence_size_group, mcnemar_holm, merged_groups, score_merged,
    score_single_benchmark, select_by_full_evidence, shared_tie_metrics, summarize_merged,
)


SHORT_CHUNK_CHARS = 100
RERANK_INPUTS = {RERANKER_METHOD: ("tfidf", RERANKER_CANDIDATE_K),
                 HYBRID_RERANK_METHOD: ("hybrid_bm25_dense_rrf", HYBRID_RERANK_CANDIDATE_K)}
FAILURE_CAUSES = ("pool_miss", "gold_demoted_by_reranker", "short_chunk", "other")


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def emit_stage(name: str, revision: str | None = None) -> None:
    suffix = f" revision={revision}" if revision else ""
    print(f"RQ1_STAGE {name}{suffix}", flush=True)


def write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")


def method_latency_ms_per_query(stage_seconds: dict[str, float], query_count: int) -> dict[str, float]:
    if query_count < 1:
        return {method: 0.0 for method in METHODS}
    per_query_ms = lambda seconds: round(seconds * 1000 / query_count, 3)
    bm25, tfidf, dense = (stage_seconds[name] for name in ("bm25", "tfidf", "dense"))
    return {
        "bm25": per_query_ms(bm25),
        "tfidf": per_query_ms(tfidf),
        "dense": per_query_ms(dense),
        "hybrid_bm25_dense_rrf": per_query_ms(bm25 + dense + stage_seconds["hybrid_fusion"]),
        ADDITIONAL_METHOD: per_query_ms(bm25 + tfidf + dense + stage_seconds["three_way_fusion"]),
        RERANKER_METHOD: per_query_ms(tfidf + stage_seconds["cross_encoder_rerank"]),
        HYBRID_RERANK_METHOD: per_query_ms(bm25 + dense + stage_seconds["hybrid_fusion"]
                                           + stage_seconds["hybrid_cross_encoder_rerank"]),
    }


def diagnose_merged(data, predictions, rankings, scores):
    doc_lengths = {doc["_id"]: len(doc["text"]) for doc in data["docs"]}
    successes = {(row["query_id"], row["method"]): bool(row["metrics"]["full_evidence@5"]) for row in predictions}
    summary = {}
    for source in ("all", *MERGED_SOURCE_COUNTS):
        summary[source] = {
            method: {size: {cause: 0 for cause in FAILURE_CAUSES} for size in MERGED_SIZES}
            for method in RERANK_INPUTS
        }
    diagnostics = []
    for row in predictions:
        qid, method = row["query_id"], row["method"]
        ranked = rankings[method][qid]
        first_method, candidate_k = RERANK_INPUTS.get(method, (method, None))
        first_stage = rankings[first_method][qid]
        first_positions = {chunk: i for i, chunk in enumerate(first_stage, 1)}
        final_positions = {chunk: i for i, chunk in enumerate(ranked, 1)}
        top, first_top = set(ranked[:TOP_K]), set(first_stage[:TOP_K])
        qrels, bundles = data["qrels"][qid], data["evidence"][qid]
        pool = set(first_stage[:candidate_k]) if candidate_k else set()
        reachable = [bundle for bundle in bundles if bundle <= pool]
        first_full = any(bundle <= first_top for bundle in bundles)
        lexical_winners = [base for base in ("bm25", "tfidf") if successes[qid, base]]
        missing = qrels - top
        cause = None
        if candidate_k and lexical_winners and not successes[qid, method]:
            if not reachable:
                cause = "pool_miss"
            elif first_full:
                cause = "gold_demoted_by_reranker"
            elif all(any(doc_lengths[chunk] < SHORT_CHUNK_CHARS for chunk in bundle - top) for bundle in reachable):
                cause = "short_chunk"
            else:
                cause = "other"
            for source in ("all", row["source_set"]):
                summary[source][method][evidence_size_group(row["evidence_size"])][cause] += 1
        diagnostics.append({
            "run_id": row["run_id"], "query_id": qid, "method": method, "source_set": row["source_set"],
            "evidence_size": row["evidence_size"], "gold_chunk_ids": sorted(qrels),
            "sufficient_evidence_sets": [sorted(bundle) for bundle in bundles],
            "first_stage_method": first_method, "first_stage_full_evidence@5": first_full,
            "candidate_k": candidate_k, "candidate_contains_all_gold": qrels <= pool if candidate_k else None,
            "candidate_contains_sufficient_bundle": bool(reachable) if candidate_k else None,
            "gold_chunks": {
                chunk: {"first_stage_rank": first_positions.get(chunk), "final_rank": final_positions.get(chunk),
                        "reranker_rank": final_positions.get(chunk) if chunk in pool else None,
                        "reranker_score": scores[method][qid].get(chunk) if chunk in pool else None,
                        "char_length": doc_lengths[chunk]}
                for chunk in sorted(qrels)
            },
            "first_missing_gold_rank": min((final_positions[chunk] for chunk in missing if chunk in final_positions), default=None),
            "full_evidence@5": successes[qid, method], "lexical_methods_succeeding": lexical_winners, "failure_cause": cause,
        })
    return diagnostics, summary


def compare_cpu_reference(predictions, reference, provenance):
    counts = {method: {"compared": 0, "top5_order_changed": 0, "top5_membership_changed": 0,
                      "full_evidence_lost": 0, "full_evidence_gained": 0} for method in METHODS}
    changes = []
    for row in predictions:
        if row["source_set"] != "v5":
            continue
        method, qid = row["method"], row["query_id"]
        before = reference[qid, method]
        cpu_top, current_top = before["top5_chunk_ids"], row["top5_chunk_ids"]
        cpu_full, current_full = before["full_evidence@5"], row["metrics"]["full_evidence@5"]
        counts[method]["compared"] += 1
        counts[method]["top5_order_changed"] += int(cpu_top != current_top)
        counts[method]["top5_membership_changed"] += int(set(cpu_top) != set(current_top))
        counts[method]["full_evidence_lost"] += int(cpu_full > current_full)
        counts[method]["full_evidence_gained"] += int(cpu_full < current_full)
        if cpu_top != current_top or cpu_full != current_full:
            changes.append({"query_id": qid, "method": method, "cpu_top5": cpu_top, "current_top5": current_top,
                            "cpu_full_evidence@5": cpu_full, "current_full_evidence@5": current_full,
                            "full_evidence_flipped": cpu_full != current_full})
    return {"reference": provenance, "by_method": counts, "changes": changes}


def render_v2_report(rows: list[dict[str, Any]], selected: str, run_id: str, protocol_text: str | None = None) -> list[str]:
    benchmark_n = rows[0].get("benchmark_n") if rows else 0
    if len(rows) != len(METHODS) or not isinstance(benchmark_n, int) or benchmark_n < 1 or any(row.get("benchmark_n") != benchmark_n for row in rows):
        raise ValueError("primary report must contain one row per fixed method with one verified benchmark denominator")
    lines = ["# Trung Lâm RQ1 retrieval benchmark", "", f"Run ID: `{run_id}`", "",
             protocol_text or f"All {benchmark_n} verified scored question IDs were evaluated together as one benchmark. Historical split fields are retained only as provenance and were not used for selection, scheduling, stratification, or reporting. No independent test claim is made.", "",
             f"Selected method by full-evidence@5: `{selected}`. Methods with the same integer full-evidence pass count share a rank; fixed method order breaks a selection tie.", "",
             f"| Method | Benchmark n | Full-evidence@5 (k / {benchmark_n}, %) | Recall@5 | MRR@5 | nDCG@5 | Latency ms/query | Rank |",
             "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for row in rows:
        lines.append(f"| {row['method']} | {benchmark_n} | {row['full_evidence@5_display']} | {row['recall@5']:.4f} | {row['mrr@5']:.4f} | {row['ndcg@5']:.4f} | {row['latency_ms_per_query']:.3f} | {row['rank']} |")
    if len([line for line in lines if line.startswith("| ")]) != len(METHODS) + 1:
        raise ValueError("primary markdown report must contain a header plus one row per fixed method")
    return lines


def write_merged_results(output_dir, config, started, data, rankings, scores, stage_seconds, warnings, model_load_seconds):
    run_id = config["run_id"]
    predictions = score_merged(data, rankings, scores, run_id)
    queries = data["queries"]
    groups = merged_groups(queries, MERGED_SOURCE_COUNTS, MERGED_SIZES)
    summaries = summarize_merged(predictions, groups)
    headline = summaries["all"]
    n = len(queries)
    latency = method_latency_ms_per_query(stage_seconds, n)
    for row in headline:
        count = row["full_evidence_questions"]
        row["benchmark_n"] = n
        row["full_evidence@5_display"] = f"{count} / {n} ({count / n:.2%})"
        row["latency_ms_per_query"] = latency[row["method"]]
    selected = select_by_full_evidence(headline)
    diagnostics, causes = diagnose_merged(data, predictions, rankings, scores)
    drift = compare_cpu_reference(predictions, data["cpu_reference"], data["manifest"]["cpu_reference"])
    candidate_sufficiency = {
        method: {source: mean(row["candidate_contains_sufficient_bundle"] for row in diagnostics
                              if row["method"] == method and (source == "all" or row["source_set"] == source))
                 for source in ("all", *MERGED_SOURCE_COUNTS)}
        for method in RERANK_INPUTS
    }
    metrics = {
        "run_id": run_id, "status": "completed", "started_at_utc": started, "completed_at_utc": now(),
        "benchmark_n": n, "methods": METHODS, "selected_method": selected, "selection": config["selection"],
        "primary_results": headline, "runtime": config["runtime"],
        "by_source_set": {source: summaries[source] for source in MERGED_SOURCE_COUNTS},
        "by_evidence_size": {size: summaries[size] for size in MERGED_SIZES},
        "evidence_size_rule": "number of chunks in the smallest sufficient set",
        "bootstrap": {"method": "query-level percentile", "resamples": BOOTSTRAP_RESAMPLES, "seed": SEED,
                      "confidence_level": 0.95},
        "mcnemar": {"endpoint": "full_evidence@5", "method": "two-sided exact with Holm per stratum",
                    "all": mcnemar_holm(predictions, groups["all"]),
                    MULTICHUNK: mcnemar_holm(predictions, groups[MULTICHUNK])},
        "candidate_pool_full_evidence": candidate_sufficiency,
        "reranker_failure_causes": {
            "scope": "reranker fails full_evidence@5 and at least one of BM25 or TF-IDF succeeds",
            "precedence": list(FAILURE_CAUSES),
            "short_chunk_char_threshold_exclusive": SHORT_CHUNK_CHARS,
            "definitions": {
                "pool_miss": "no sufficient evidence set fits in the first-stage candidate pool",
                "gold_demoted_by_reranker": "first-stage top 5 had a sufficient set and reranked top 5 does not",
                "short_chunk": "first-stage top 5 was insufficient and every achievable set has a missing gold chunk below the length threshold; descriptive flag",
                "other": "pool contains a sufficient set, first-stage top 5 was insufficient, and the short-chunk rule did not apply",
            },
            "by_source_set_and_size": causes,
        },
        "cpu_drift": {"reference": drift["reference"], "by_method": drift["by_method"], "details_file": "drift_report.json"},
        "configuration": {"top_k": TOP_K, "method_matrix_sha256": config["method_matrix_sha256"],
                          "fixed_configurations": config["predeclared_method_configs"],
                          "method_latency": "benchmark stage wall time per question, excluding model load",
                          "reranker_model_load_seconds_excluded": model_load_seconds,
                          "exact_score_tie_policy": "deterministic top-5 membership; MRR and nDCG use average shared rank"},
        "integrity": {"dataset_ref": config["dataset_ref"], "dataset_version": config["dataset_version"],
                      "dataset_manifest_sha256": config["dataset_manifest_sha256"], "file_sha256": data["file_hashes"],
                      **data["validation_counts"]},
    }
    for name, rows in (("predictions.jsonl", predictions), ("diagnostics.jsonl", diagnostics)):
        write_jsonl(output_dir / name, rows)
    write_json(output_dir / "drift_report.json", drift)
    write_json(output_dir / "warnings.json", warnings)
    write_json(output_dir / "metrics.json", metrics)
    lines = render_v2_report(headline, selected, run_id,
                             "The merged population is evaluated as one diagnostic benchmark with no independent holdout.")
    lines.extend(["", "Source-set and evidence-size strata, bootstrap intervals and paired exact tests are in "
                  "`metrics.json`. Per-query evidence diagnostics and CPU drift are in `diagnostics.jsonl` and `drift_report.json`."])
    (output_dir / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    names = ("run_config.json", "run_started.json", "predictions.jsonl", "diagnostics.jsonl", "drift_report.json",
             "warnings.json", "metrics.json", "report.md")
    write_json(output_dir / "run_manifest.json", {
        "run_id": run_id, "status": "completed", "started_at_utc": started,
        "completed_at_utc": metrics["completed_at_utc"], "integrity": metrics["integrity"],
        "method_matrix_sha256": config["method_matrix_sha256"], "selected_method": selected,
        "output_sha256": {name: sha256(output_dir / name) for name in names},
    })
    emit_stage("write_metrics")
    print("RUN_COMPLETED " + json.dumps({"run_id": run_id, "status": "completed", "selected_method": selected,
                                        "run_manifest_sha256": sha256(output_dir / "run_manifest.json")}), flush=True)


def run_v2_benchmark_report(args: Any, package: dict[str, Any], data: dict[str, Any],
                           output_dir: Path, run_id: str, started: str, raw_metrics: dict[str, Any],
                           predictions: list[dict[str, Any]], rankings: dict[str, dict[str, list[str]]],
                           score_maps: dict[str, dict[str, dict[str, float]]], reranker_scores: dict[str, dict[str, float]],
                           stage_seconds: dict[str, float], warnings: list[dict[str, Any]],
                           model_load_seconds: float, method_config: dict[str, Any], runtime: dict[str, Any],
                           multichunk_results: dict[str, Any] | None = None) -> None:
    queries = data["split_queries"]["benchmark"]
    benchmark_n, rows = score_single_benchmark(
        queries, rankings, score_maps, reranker_scores, data, predictions,
        method_latency_ms_per_query(stage_seconds, len(queries)),
    )
    selected = select_by_full_evidence(rows)
    for row in predictions:
        row.pop("split", None)
        if package["manifest"].get("package_id") == "trunglam-rq1-kaggle-private-v3":
            row.pop("group_id", None)
            row.pop("evidence_pattern", None)
        row["metrics"] = shared_tie_metrics(
            rankings[row["method"]][row["query_id"]],
            reranker_scores[row["query_id"]] if row["method"] == RERANKER_METHOD else score_maps[row["method"]][row["query_id"]],
            data["qrels"][row["query_id"]], data["evidence"][row["query_id"]],
        )
    for row in predictions: row["run_id"] = run_id
    (output_dir / "predictions.jsonl").write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in predictions), encoding="utf-8")
    write_json(output_dir / "warnings.json", warnings)
    metrics = {
        "run_id": run_id, "status": "completed", "started_at_utc": started, "completed_at_utc": now(),
        "benchmark_n": benchmark_n, "methods": METHODS, "method_ranks_shared_on_equal_full_evidence_question_count": True,
        "runtime": runtime,
        "selected_method": selected, "selection_metric": "macro full_evidence@5 on all verified scored IDs",
        "method_selection_tie_break": "fixed predeclared method order", "primary_results": rows,
        "configuration": {
            "predeclared_method_matrix_sha256": sha256(MATRIX_PATH),
            "fixed_configurations": method_config["control_methods"] + method_config["additional_methods"],
            "top_k": TOP_K,
            "exact_score_tie_policy": "deterministic chunk-ID/candidate-order top-5 membership; MRR and nDCG use average shared rank for exact equal scores",
            "latency_definition": "per-method total benchmark stage wall time divided by the verified scored-question count; model loading excluded",
        },
        "integrity": {"dataset_ref": args.expected_dataset_ref, "dataset_version": args.expected_dataset_version,
                      "dataset_manifest_sha256": package["manifest_sha256"], "file_sha256": data["file_hashes"],
                      "scored_ids": benchmark_n, "corpus_chunks_indexed": len(data["docs"]), "qrel_pairs": len(data["qrel_rows"])},
        "warnings": {"lexical_zero_score_warnings": len(warnings), "runtime_errors": 0},
        "reranker_model_load_seconds_excluded": round(model_load_seconds, 3),
        "candidate_pool_full_evidence": {
            RERANKER_METHOD: {"candidate_k": RERANKER_CANDIDATE_K,
                              "rate": raw_metrics[RERANKER_METHOD]["all"]["candidate_full_evidence@20"]},
            HYBRID_RERANK_METHOD: {"candidate_k": HYBRID_RERANK_CANDIDATE_K,
                                   "rate": raw_metrics[HYBRID_RERANK_METHOD]["all"][f"candidate_full_evidence@{HYBRID_RERANK_CANDIDATE_K}"]},
            "definition": "macro rate of questions whose pre-rerank candidate pool contains at least one complete OR evidence bundle (all AND chunks present)",
        },
    }
    if multichunk_results is not None:
        metrics[MULTICHUNK] = multichunk_results
    write_json(output_dir / "metrics.json", metrics)
    report_protocol = ("The clean v3/v4 input contains one scored question set and no split or hold fields; all verified scored IDs were evaluated together. No independent test claim is made."
                       if package["manifest"].get("package_id") in {"trunglam-rq1-kaggle-private-v3", "trunglam-rq1-kaggle-private-v4", "trunglam-rq1-kaggle-private-v5"}
                       else f"All {benchmark_n} verified scored question IDs were evaluated together as one benchmark. Historical split fields are retained only as provenance and were not used for selection, scheduling, stratification, or reporting. No independent test claim is made.")
    lines = render_v2_report(rows, selected, run_id, report_protocol)
    (output_dir / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    names = ["run_config.json", "run_started.json", "predictions.jsonl", "warnings.json", "metrics.json", "report.md"]
    manifest = {"run_id": run_id, "status": "completed", "started_at_utc": started,
                "completed_at_utc": metrics["completed_at_utc"], "dataset_ref": args.expected_dataset_ref,
                "dataset_version": args.expected_dataset_version, "dataset_manifest_sha256": package["manifest_sha256"],
                "method_matrix_sha256": sha256(MATRIX_PATH), "input_sha256": data["file_hashes"],
                "output_sha256": {name: sha256(output_dir / name) for name in names},
                "counts": data["validation_counts"], "selected_method": selected,
                "protocol": "single benchmark over all verified scored IDs", "model_loaded_local_or_downloaded_by_name_revision": True}
    if multichunk_results is not None:
        manifest[MULTICHUNK] = multichunk_results["integrity"]
    write_json(output_dir / "run_manifest.json", manifest)
    emit_stage("write_metrics")
    print("RUN_COMPLETED " + json.dumps({"run_id": run_id, "status": "completed",
          "selected_method": selected, "run_manifest_sha256": sha256(output_dir / "run_manifest.json")}), flush=True)


def write_report(path: Path, metrics: dict[str, Any]) -> None:
    lines = [
        "# Trung Lâm RQ1 expanded retrieval run",
        "",
        f"Run ID: `{metrics['run_id']}`",
        "",
        "Test72 is a previously viewed test set and is reported as a seen-test diagnostic. It was not used to select a configuration.",
        "",
        "| Split | Method | n | Recall@5 | MRR@5 | nDCG@5 | Full-evidence@5 | Candidate full evidence (@20 TF-IDF / @30 RRF) | Latency ms/query |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for split in ("dev", "test"):
        for method in METHODS:
            row = metrics["splits"][split][method]["all"]
            candidate_rate = row.get("candidate_full_evidence@20", row.get(f"candidate_full_evidence@{HYBRID_RERANK_CANDIDATE_K}"))
            candidate_cell = f"{candidate_rate:.4f}" if candidate_rate is not None else "—"
            latency = metrics["latency_ms_per_query"][split][method]
            lines.append(f"| {split} | {method} | {row['n']} | {row['recall@5']:.4f} | {row['mrr@5']:.4f} | {row['ndcg@5']:.4f} | {row['full_evidence@5']:.4f} | {candidate_cell} | {latency:.3f} |")
    lines.extend(["", f"Selected on dev only: `{metrics['selected_on_dev']}`.", "", "Candidate full evidence is the rate whose TF-IDF top-20 (or BM25+dense RRF top-30) candidate pool contains at least one complete OR evidence bundle (all AND chunks present). Latency is split-stage wall time/query, amortizes shared index/encoding work, and excludes model loading.", "", "Test multi-chunk rows: 7; reported descriptively, not used for selection.", ""])
    path.write_text("\n".join(lines), encoding="utf-8")


def write_split_results(args, package, data, method_config, output_dir, run_id, started, runtime,
                        selected, dev_metrics, test_metrics, predictions, timings_by_split,
                        warnings, reranker_model_load_seconds):
    device = runtime["device"]
    (output_dir / "predictions.jsonl").write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in predictions), encoding="utf-8")
    write_json(output_dir / "warnings.json", warnings)

    comparison = None
    if "baseline_metrics" in data:
        baseline_metrics = data["baseline_metrics"]["splits"]
        comparison = {split: {method: {
            metric: round(results[method]["all"][metric] - baseline_metrics[split][method]["all"][metric], 12)
            for metric in ("recall@5", "mrr@5", "ndcg@5", "full_evidence@5")
        } for method in BASELINE_METHODS} for split, results in (("dev", dev_metrics), ("test", test_metrics))}

    multi_test_ids = sorted(row["query_id"] for row in data["split_queries"]["test"]
                            if any(len(bundle) > 1 for bundle in data["evidence"][row["query_id"]]))
    metrics = {
        "run_id": run_id,
        "status": "completed",
        "started_at_utc": started,
        "completed_at_utc": now(),
        "methods": METHODS,
        "runtime": runtime,
        "selected_on_dev": selected,
        "selection_metric": "macro full_evidence@5; tie-break macro nDCG@5 then MRR@5 then fixed method order",
        "split_counts": {"dev": 274, "test": 72},
        "test_status": "seen_test_diagnostic",
        "test_used_for_selection": False,
        "test_multi_chunk_ids": multi_test_ids,
        "splits": {"dev": dev_metrics, "test": test_metrics},
        "latency_ms_per_query": {
            split: method_latency_ms_per_query(timings_by_split[split], len(data["split_queries"][split]))
            for split in ("dev", "test")
        },
        "timings_seconds_by_split": timings_by_split,
        "reranker_model_load_seconds_excluded_from_retrieval_latency": round(reranker_model_load_seconds, 3),
        "latency_definition": "Per-method split-stage wall time divided by query count; shared index/encode work is amortized; model loading excluded. TF-IDF reranker includes the TF-IDF stage plus candidate assembly and CrossEncoder scoring; the hybrid reranker includes BM25, dense, RRF fusion, candidate assembly and CrossEncoder scoring.",
        "run01_control_deltas": comparison,
        "configuration": {
            "chunker": method_config["shared"]["chunker"],
            "top_k": TOP_K,
            "bm25": {"k1": BM25_K1, "b": BM25_B},
            "tfidf": {"ngram_range": [1, 2], "sublinear_tf": True, "norm": "l2", "fit_on": "corpus chunks only"},
            "dense": {"model": MODEL_NAME, "revision": MODEL_REVISION, "device": device,
                      "max_sequence_length": MAX_SEQ_LENGTH, "normalize_embeddings": True, "batch_size": 8,
                      "similarity": "dot product on normalized embeddings"},
            "hybrid_bm25_dense_rrf": {"rrf_k": RRF_K, "inputs": "positive BM25 plus full dense", "weights": [1, 1]},
            ADDITIONAL_METHOD: {"rrf_k": RRF_K, "inputs": "positive BM25, positive TF-IDF, full dense", "weights": [1, 1, 1]},
            RERANKER_METHOD: {"candidate_retriever": "TF-IDF", "candidate_k": RERANKER_CANDIDATE_K,
                              "model": RERANKER_MODEL, "revision": RERANKER_REVISION,
                              "max_pair_tokens": RERANKER_MAX_LENGTH, "device": device,
                              "batch_size": RERANKER_BATCH_SIZE, "tie_break": "preserve TF-IDF candidate order",
                              "latency_excludes_model_load": True},
            HYBRID_RERANK_METHOD: {"candidate_retriever": "hybrid_bm25_dense_rrf (equal-weight RRF, positive BM25 plus full dense)",
                                   "rrf_k": RRF_K, "candidate_k": HYBRID_RERANK_CANDIDATE_K,
                                   "model": RERANKER_MODEL, "revision": RERANKER_REVISION,
                                   "max_pair_tokens": RERANKER_MAX_LENGTH, "device": device,
                                   "batch_size": RERANKER_BATCH_SIZE, "tie_break": "preserve RRF candidate order",
                                   "latency_excludes_model_load": True},
        },
        "warnings": {"lexical_zero_score_warnings": len(warnings), "runtime_errors": 0},
        "integrity": {"dataset_ref": args.expected_dataset_ref, "dataset_version": args.expected_dataset_version,
                      "dataset_manifest_sha256": package["manifest_sha256"], "file_sha256": data["file_hashes"]},
    }
    if len(multi_test_ids) != 7:
        raise ValueError("test multi-chunk count changed; refusing to report results")
    emit_stage("write_metrics")
    write_json(output_dir / "metrics.json", metrics)
    write_report(output_dir / "report.md", metrics)
    output_names = ["run_config.json", "run_started.json", "dev_selection.json", "predictions.jsonl",
                    "warnings.json", "metrics.json", "report.md"]
    run_manifest = {
        "run_id": run_id,
        "status": "completed",
        "started_at_utc": started,
        "completed_at_utc": metrics["completed_at_utc"],
        "dataset_ref": args.expected_dataset_ref,
        "dataset_version": args.expected_dataset_version,
        "dataset_manifest_sha256": package["manifest_sha256"],
        "method_matrix_sha256": sha256(MATRIX_PATH),
        "input_sha256": data["file_hashes"],
        "output_sha256": {name: sha256(output_dir / name) for name in output_names},
        "counts": data["validation_counts"],
        "selected_on_dev": selected,
        "test_status": "seen_test_diagnostic",
        "test_used_for_selection": False,
        "model_loaded_local_or_downloaded_by_name_revision": True,
    }
    write_json(output_dir / "run_manifest.json", run_manifest)
    print("RUN_COMPLETED " + json.dumps({
        "run_id": run_id,
        "status": "completed",
        "selected_on_dev": selected,
        "test_status": "seen_test_diagnostic",
        "dev": {m: dev_metrics[m]["all"] for m in METHODS},
        "test": {m: test_metrics[m]["all"] for m in METHODS},
        "test_multi_chunk_count": len(multi_test_ids),
        "warnings": len(warnings),
        "run_manifest_sha256": sha256(output_dir / "run_manifest.json"),
    }, ensure_ascii=False), flush=True)
