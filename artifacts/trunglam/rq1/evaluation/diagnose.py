"""Explain why a reranker missed evidence that BM25 or TF-IDF found."""

from __future__ import annotations

from config import HYBRID_RERANK_CANDIDATE_K, HYBRID_RERANK_METHOD, RERANKER_CANDIDATE_K, RERANKER_METHOD, SHORT_CHUNK_CHARS, TOP_K
from evaluation.metrics import evidence_size_group, query_strata

RERANK_INPUTS = {RERANKER_METHOD: ("tfidf", RERANKER_CANDIDATE_K),
                 HYBRID_RERANK_METHOD: ("hybrid_bm25_dense_rrf", HYBRID_RERANK_CANDIDATE_K)}
FAILURE_CAUSES = ("pool_miss", "gold_demoted_by_reranker", "short_chunk", "other")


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
