"""Compute per-query metrics, strata, paired tests and method selection."""

from __future__ import annotations

import math
from collections import Counter
from itertools import combinations

from config import (
    METHODS, SEED, TOP_K,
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
