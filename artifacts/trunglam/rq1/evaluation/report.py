"""Grade every method and write metrics.json, predictions.jsonl and the other result files."""

from __future__ import annotations

import json
from statistics import mean

from config import (
    ADDITIONAL_METHOD, BOOTSTRAP_RESAMPLES, HYBRID_RERANK_METHOD, METHODS, RERANKER_METHOD, SEED,
    SHORT_CHUNK_CHARS, TOP_K,
)
from evaluation.diagnose import FAILURE_CAUSES, RERANK_INPUTS, diagnose_merged
from evaluation.metrics import (
    mcnemar_holm, merged_groups, query_strata, score_merged, select_by_full_evidence, summarize_merged,
)
from tools.data import sha256
from tools.output import emit_stage, now, write_json, write_jsonl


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
        "configuration": {"top_k": TOP_K, "config_sha256": config["config_sha256"],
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
        "config_sha256": config["config_sha256"], "selected_method": selected,
        "output_sha256": {name: sha256(output_dir / name) for name in names},
    })
    emit_stage("write_metrics")
    print("RUN_COMPLETED " + json.dumps({"run_id": run_id, "status": "completed", "selected_method": selected,
                                        "run_manifest_sha256": sha256(output_dir / "run_manifest.json")}), flush=True)
