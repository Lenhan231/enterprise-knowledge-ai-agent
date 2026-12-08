"""Compute per-query metrics, strata, paired tests and method selection."""

from __future__ import annotations

import math
from collections import Counter
from itertools import combinations
from statistics import mean
from typing import Any

from config import (
    HYBRID_RERANK_CANDIDATE_K, HYBRID_RERANK_METHOD, METHODS, RERANKER_METHOD,
    SEED, TOP_K,
)


BOOTSTRAP_RESAMPLES = 2000
MERGED_METRICS = ("full_evidence@5", "recall@5", "mrr@5", "ndcg@5", *(f"hit@{k}" for k in range(1, TOP_K + 1)))


def query_metrics(ranked: list[str], relevant: set[str], evidence_sets: list[set[str]]) -> dict[str, float]:
    top = ranked[:TOP_K]
    top_set = set(top)
    recall = sum(cid in relevant for cid in top) / len(relevant) if relevant else 0.0
    first_rank = next((rank for rank, cid in enumerate(top, start=1) if cid in relevant), None)
    mrr = 1.0 / first_rank if first_rank is not None else 0.0
    dcg = sum(1.0 / math.log2(rank + 1) for rank, cid in enumerate(top, start=1) if cid in relevant)
    ideal_hits = min(len(relevant), TOP_K)
    ideal = sum(1.0 / math.log2(rank + 1) for rank in range(1, ideal_hits + 1))
    ndcg = dcg / ideal if ideal else 0.0
    full = any(evidence <= top_set for evidence in evidence_sets)
    budget = min(len(evidence) for evidence in evidence_sets)
    budget_complete = any(evidence <= set(ranked[:budget]) for evidence in evidence_sets)
    return {"recall@5": recall, "mrr@5": mrr, "ndcg@5": ndcg,
            "full_evidence@5": float(full), "evidence_complete@budget": float(budget_complete)}


def summarize_split(rankings: dict[str, dict[str, list[str]]], data: dict[str, Any], split: str,
                    candidate_pools: dict[str, list[str]], candidate_sufficiency: dict[str, float],
                    include_strata: bool = True,
                    hybrid_candidate_pools: dict[str, list[str]] | None = None,
                    hybrid_candidate_sufficiency: dict[str, float] | None = None) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    if hybrid_candidate_pools is None or hybrid_candidate_sufficiency is None:
        raise ValueError("hybrid reranker candidate pools are required for the seven-method summary")
    rows = data["split_queries"][split]
    groups = {"all": rows}
    if include_strata:
        groups.update({
            "single_chunk": [row for row in rows if not any(len(bundle) > 1 for bundle in data["evidence"][row["query_id"]])],
            "multi_chunk": [row for row in rows if any(len(bundle) > 1 for bundle in data["evidence"][row["query_id"]])],
        })
    summaries: dict[str, Any] = {}
    predictions: list[dict[str, Any]] = []
    for method in METHODS:
        summaries[method] = {}
        for group_name, group_rows in groups.items():
            per_query = [query_metrics(rankings[method][row["query_id"]], data["qrels"][row["query_id"]], data["evidence"][row["query_id"]]) for row in group_rows]
            summaries[method][group_name] = {"n": len(group_rows)}
            for metric in ("recall@5", "mrr@5", "ndcg@5", "full_evidence@5"):
                summaries[method][group_name][metric] = mean(row[metric] for row in per_query) if per_query else None
            if method == RERANKER_METHOD:
                summaries[method][group_name]["candidate_full_evidence@20"] = (
                    mean(candidate_sufficiency[row["query_id"]] for row in group_rows) if group_rows else None
                )
            if method == HYBRID_RERANK_METHOD:
                summaries[method][group_name][f"candidate_full_evidence@{HYBRID_RERANK_CANDIDATE_K}"] = (
                    mean(hybrid_candidate_sufficiency[row["query_id"]] for row in group_rows) if group_rows else None
                )
        for row in rows:
            qid = row["query_id"]
            multi = any(len(bundle) > 1 for bundle in data["evidence"][qid])
            prediction = {
                "run_id": "",  # filled after the run ID is allocated
                "split": split,
                "method": method,
                "query_id": qid,
                "group_id": row.get("group_id"),
                "evidence_pattern": "multi_chunk" if multi else "single_chunk",
                "sufficient_evidence_sets": [sorted(bundle) for bundle in data["evidence"][qid]],
                "top5_chunk_ids": rankings[method][qid][:TOP_K],
                "metrics": query_metrics(rankings[method][qid], data["qrels"][qid], data["evidence"][qid]),
            }
            if method == RERANKER_METHOD:
                prediction["candidate_top20_chunk_ids"] = candidate_pools[qid]
                prediction["candidate_full_evidence@20"] = candidate_sufficiency[qid]
            if method == HYBRID_RERANK_METHOD:
                prediction[f"candidate_top{HYBRID_RERANK_CANDIDATE_K}_chunk_ids"] = hybrid_candidate_pools[qid]
                prediction[f"candidate_full_evidence@{HYBRID_RERANK_CANDIDATE_K}"] = hybrid_candidate_sufficiency[qid]
            predictions.append(prediction)
    return summaries, predictions


def shared_tie_metrics(ranked: list[str], scores: dict[str, float], relevant: set[str], evidence_sets: list[set[str]]) -> dict[str, float]:
    """Use deterministic top-5 membership with shared average ranks for exact score ties."""
    top = ranked[:TOP_K]
    base = query_metrics(ranked, relevant, evidence_sets)
    positions: dict[str, float] = {}
    for chunk_id in top:
        score = scores.get(chunk_id, 0.0)
        tied = [other for other in top if scores.get(other, 0.0) == score]
        positions[chunk_id] = (sum(top.index(other) + 1 for other in tied) / len(tied))
    reciprocal = [1.0 / positions[chunk_id] for chunk_id in top if chunk_id in relevant]
    dcg = sum((1.0 / math.log2(positions[chunk_id] + 1.0)) for chunk_id in top if chunk_id in relevant)
    ideal = sum(1.0 / math.log2(rank + 1) for rank in range(1, min(len(relevant), TOP_K) + 1))
    base["mrr@5"] = max(reciprocal, default=0.0)
    base["ndcg@5"] = dcg / ideal if ideal else 0.0
    return base


def score_multichunk(data: dict[str, Any], rankings: dict[str, Any], scores: dict[str, Any]) -> dict[str, Any]:
    import numpy as np

    metric_names = ["full_evidence@5", "recall@5", "mrr@5", "ndcg@5"] + [f"hit@{k}" for k in range(1, TOP_K + 1)]
    query_ids = [row["query_id"] for row in data["queries"]]
    sizes = np.array([data["evidence_sizes"][qid] for qid in query_ids])
    group_indices = {"all": np.arange(len(query_ids))}
    group_indices.update({str(size): np.flatnonzero(sizes == size) for size in (2, 3, 5)})
    bootstrap_seed, resamples = 42, 2000
    random = np.random.default_rng(bootstrap_seed)
    samples = {group: random.choice(indices, size=(resamples, len(indices)), replace=True)
               for group, indices in group_indices.items()}

    rows = []
    for method in METHODS:
        values = []
        for qid in query_ids:
            ranked = rankings[method][qid]
            relevant = data["qrels"][qid]
            metrics = shared_tie_metrics(ranked, scores[method][qid], relevant, data["evidence"][qid])
            for k in range(1, TOP_K + 1):
                metrics[f"hit@{k}"] = float(any(chunk in relevant for chunk in ranked[:k]))
            values.append([metrics[name] for name in metric_names])
        values = np.array(values)
        groups = {}
        for group, indices in group_indices.items():
            group_values = values[indices]
            lower, upper = np.percentile(values[samples[group]].mean(axis=1), [2.5, 97.5], axis=0)
            groups[group] = {"n": len(indices), "full_evidence_questions": int(group_values[:, 0].sum()),
                             **dict(zip(metric_names, group_values.mean(axis=0).tolist())),
                             "ci95": {name: [float(lo), float(hi)] for name, lo, hi in zip(metric_names, lower, upper)}}
        overall = groups.pop("all")
        rows.append({"method": method, **overall, "by_evidence_size": groups})

    # max preserves the fixed method order on ties.
    selected = max(rows, key=lambda row: row["full_evidence_questions"])["method"]
    for row in rows:
        row["rank"] = 1 + sum(other["full_evidence_questions"] > row["full_evidence_questions"] for other in rows)
    return {"integrity": data["integrity"], "benchmark_n": len(query_ids), "results": rows,
            "selected_method": selected, "selection_metric": "macro full_evidence@5",
            "method_selection_tie_break": "fixed predeclared method order",
            "evidence_size_rule": "number of chunks in the smallest sufficient set",
            "full_evidence_rule": "top 5 contains every chunk in at least one sufficient set",
            "bootstrap": {"method": "query-level percentile", "confidence_level": 0.95,
                          "resamples": resamples, "seed": bootstrap_seed}}


def evidence_size_group(size: int) -> str:
    return "5+" if size >= TOP_K else str(size)


def score_merged(data, rankings, scores, run_id):
    predictions = []
    for method in METHODS:
        for query in data["queries"]:
            qid = query["query_id"]
            ranked = rankings[method][qid]
            relevant = data["qrels"][qid]
            metrics = shared_tie_metrics(ranked, scores[method][qid], relevant, data["evidence"][qid])
            for k in range(1, TOP_K + 1):
                metrics[f"hit@{k}"] = float(any(chunk in relevant for chunk in ranked[:k]))
            predictions.append({"run_id": run_id, "method": method, "query_id": qid,
                                "source_set": query["source_set"], "evidence_size": query["evidence_size"],
                                "top5_chunk_ids": ranked[:TOP_K], "metrics": metrics})
    return predictions


def summarize_merged(predictions, groups):
    import numpy as np

    per_method = {method: {} for method in METHODS}
    for row in predictions:
        per_method[row["method"]][row["query_id"]] = row["metrics"]
    rng = np.random.default_rng(SEED)
    summaries = {}
    for group, qids in groups.items():
        n = len(qids)
        if not n:
            summaries[group] = []
            continue
        # Common resampled query indices across all methods within the stratum.
        samples = rng.integers(n, size=(BOOTSTRAP_RESAMPLES, n))
        summaries[group] = []
        for method in METHODS:
            values = np.array([[per_method[method][qid][name] for name in MERGED_METRICS] for qid in qids])
            low, high = np.percentile(values[samples].mean(axis=1), [2.5, 97.5], axis=0)
            summaries[group].append({
                "method": method, "n": n, "full_evidence_questions": int(values[:, 0].sum()),
                **dict(zip(MERGED_METRICS, values.mean(axis=0).tolist())),
                "ci95": {name: [float(lo), float(hi)] for name, lo, hi in zip(MERGED_METRICS, low, high)},
            })
    return summaries


def mcnemar_holm(predictions, qids):
    by_method = {method: set() for method in METHODS}
    qids = set(qids)
    for row in predictions:
        if row["query_id"] in qids and row["metrics"]["full_evidence@5"]:
            by_method[row["method"]].add(row["query_id"])
    pairs = []
    for a, b in combinations(METHODS, 2):
        a_only = len(by_method[a] - by_method[b])
        b_only = len(by_method[b] - by_method[a])
        discordant = a_only + b_only
        p = min(1.0, 2 * sum(math.comb(discordant, i) for i in range(min(a_only, b_only) + 1)) / 2**discordant)
        pairs.append({"method_a": a, "method_b": b, "n": len(qids), "a_only": a_only, "b_only": b_only,
                      "both_pass": len(by_method[a] & by_method[b]), "both_fail": len(qids - by_method[a] - by_method[b]),
                      "p_exact": p})
    adjusted = 0.0
    for index, row in enumerate(sorted(pairs, key=lambda row: row["p_exact"])):
        adjusted = max(adjusted, min(1.0, (len(pairs) - index) * row["p_exact"]))
        row["p_holm"] = adjusted
    return pairs


def query_strata(queries):
    """Count questions per source set and evidence size, read from the queries themselves."""
    sources = dict(Counter(query["source_set"] for query in queries))
    sizes = dict(Counter(evidence_size_group(query["evidence_size"])
                         for query in sorted(queries, key=lambda query: query["evidence_size"])))
    return sources, sizes


def merged_groups(queries, source_sets, sizes):
    groups = {"all": [query["query_id"] for query in queries]}
    for source in source_sets:
        groups[source] = [query["query_id"] for query in queries if query["source_set"] == source]
    for size in sizes:
        groups[size] = [query["query_id"] for query in queries if evidence_size_group(query["evidence_size"]) == size]
    return groups


def select_by_full_evidence(rows):
    for row in rows:
        row["rank"] = 1 + sum(other["full_evidence_questions"] > row["full_evidence_questions"] for other in rows)
    return max(rows, key=lambda row: row["full_evidence_questions"])["method"]


def select_on_dev(dev_metrics):
    selection_order = {method: index for index, method in enumerate(METHODS)}
    selected = sorted(METHODS, key=lambda method: (
        -dev_metrics[method]["all"]["full_evidence@5"],
        -dev_metrics[method]["all"]["ndcg@5"],
        -dev_metrics[method]["all"]["mrr@5"],
        selection_order[method],
    ))[0]
    return selected


def score_single_benchmark(queries, rankings, score_maps, reranker_scores, data, predictions, latency):
    benchmark_n = len({row["query_id"] for row in queries})
    if not queries or benchmark_n != len(queries):
        raise ValueError("v2 report requires a nonempty unique verified benchmark population")
    rows = []
    for method in METHODS:
        values = []
        for query in queries:
            qid = query["query_id"]
            scores = reranker_scores[qid] if method == RERANKER_METHOD else score_maps[method][qid]
            values.append(shared_tie_metrics(rankings[method][qid], scores, data["qrels"][qid], data["evidence"][qid]))
        full_evidence_questions = sum(
            1 for prediction in predictions
            if prediction["method"] == method and prediction["metrics"]["full_evidence@5"] == 1.0
        )
        rows.append({
            "method": method, "benchmark_n": len(values),
            "full_evidence_questions": full_evidence_questions,
            "full_evidence@5_display": f"{full_evidence_questions} / {benchmark_n} ({100.0 * full_evidence_questions / benchmark_n:.2f}%)",
            "full_evidence@5": full_evidence_questions / benchmark_n,
            "recall@5": mean(item["recall@5"] for item in values),
            "mrr@5": mean(item["mrr@5"] for item in values),
            "ndcg@5": mean(item["ndcg@5"] for item in values),
            "latency_ms_per_query": latency[method],
        })
    if len(rows) != len(METHODS) or any(row["benchmark_n"] != benchmark_n for row in rows):
        raise ValueError("primary report must have exactly one row per fixed method and the verified denominator")
    return benchmark_n, rows
