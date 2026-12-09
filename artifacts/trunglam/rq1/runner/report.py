"""Measure diagnostics and write metrics, Markdown and provenance artifacts."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean
from typing import Any

from config import (
    ADDITIONAL_METHOD, HYBRID_RERANK_CANDIDATE_K, HYBRID_RERANK_METHOD, METHODS, RERANKER_CANDIDATE_K,
    RERANKER_METHOD, SEED, TOP_K,
)
from data import sha256
from scoring import (
    BOOTSTRAP_RESAMPLES, evidence_size_group, mcnemar_holm, merged_groups, query_strata, score_merged,
    select_by_full_evidence, summarize_merged,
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
    sources, sizes = query_strata(data["queries"])
    for source in ("all", *sources):
        summary[source] = {
            method: {size: {cause: 0 for cause in FAILURE_CAUSES} for size in sizes}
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


def write_results(output_dir, config, started, data, rankings, scores, stage_seconds, warnings, model_load_seconds):
    run_id = config["run_id"]
    predictions = score_merged(data, rankings, scores, run_id)
    queries = data["queries"]
    sources, sizes = query_strata(queries)
    groups = merged_groups(queries, sources, sizes)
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
    candidate_sufficiency = {
        method: {source: mean(row["candidate_contains_sufficient_bundle"] for row in diagnostics
                              if row["method"] == method and (source == "all" or row["source_set"] == source))
                 for source in ("all", *sources)}
        for method in RERANK_INPUTS
    }
    metrics = {
        "run_id": run_id, "status": "completed", "started_at_utc": started, "completed_at_utc": now(),
        "benchmark_n": n, "methods": METHODS, "selected_method": selected, "selection": config["selection"],
        "primary_results": headline, "runtime": config["runtime"],
        "by_source_set": {source: summaries[source] for source in sources},
        "by_evidence_size": {size: summaries[size] for size in sizes},
        "evidence_size_rule": "number of chunks in the smallest sufficient set",
        "bootstrap": {"method": "query-level percentile", "resamples": BOOTSTRAP_RESAMPLES, "seed": SEED,
                      "confidence_level": 0.95},
        "mcnemar": {"endpoint": "full_evidence@5", "method": "two-sided exact with Holm per stratum",
                    "all": mcnemar_holm(predictions, groups["all"]),
                    **{source: mcnemar_holm(predictions, groups[source]) for source in sources if source != "v5"}},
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
        "configuration": {"top_k": TOP_K, "method_matrix_sha256": config["method_matrix_sha256"],
                          "fixed_configurations": config["predeclared_method_configs"],
                          "method_latency": "benchmark stage wall time per question, excluding model load",
                          "reranker_model_load_seconds_excluded": model_load_seconds,
                          "exact_score_tie_policy": "deterministic top-5 membership; MRR and nDCG use average shared rank"},
        "integrity": {"file_sha256": data["file_hashes"], **data["validation_counts"]},
    }
    for name, rows in (("predictions.jsonl", predictions), ("diagnostics.jsonl", diagnostics)):
        write_jsonl(output_dir / name, rows)
    write_json(output_dir / "warnings.json", warnings)
    write_json(output_dir / "metrics.json", metrics)
    names = ("run_config.json", "predictions.jsonl", "diagnostics.jsonl", "warnings.json", "metrics.json")
    write_json(output_dir / "run_manifest.json", {
        "run_id": run_id, "status": "completed", "started_at_utc": started,
        "completed_at_utc": metrics["completed_at_utc"], "integrity": metrics["integrity"],
        "method_matrix_sha256": config["method_matrix_sha256"], "selected_method": selected,
        "output_sha256": {name: sha256(output_dir / name) for name in names},
    })
    emit_stage("write_metrics")
    print("RUN_COMPLETED " + json.dumps({"run_id": run_id, "status": "completed", "selected_method": selected,
                                        "run_manifest_sha256": sha256(output_dir / "run_manifest.json")}), flush=True)
