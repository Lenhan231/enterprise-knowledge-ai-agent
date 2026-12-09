"""Methods 6-7: re-order a candidate list with a cross-encoder."""

from __future__ import annotations

import math
from time import perf_counter
from typing import Any

from sentence_transformers import CrossEncoder

from config import (
    HYBRID_RERANK_CANDIDATE_K, RERANKER_BATCH_SIZE, RERANKER_CANDIDATE_K, RERANKER_MAX_LENGTH, RERANKER_MODEL,
    RERANKER_REVISION,
)
from tools.output import emit_stage


def rerank_tfidf_top20(tfidf_rankings: dict[str, list[str]], docs: list[dict[str, Any]],
                       queries: list[dict[str, Any]], evidence_by_query: dict[str, list[set[str]]],
                       cross_encoder: Any, include_scores: bool = False):
    return rerank_candidates(tfidf_rankings, docs, queries, evidence_by_query, cross_encoder,
                             RERANKER_CANDIDATE_K, include_scores)


def rerank_hybrid_top30(hybrid_rankings: dict[str, list[str]], docs: list[dict[str, Any]],
                        queries: list[dict[str, Any]], evidence_by_query: dict[str, list[set[str]]],
                        cross_encoder: Any, include_scores: bool = False):
    """Rerank the BM25+dense RRF top-30 (hybrid_bm25_dense_rrf ranking) with the pinned CrossEncoder."""
    return rerank_candidates(hybrid_rankings, docs, queries, evidence_by_query, cross_encoder,
                             HYBRID_RERANK_CANDIDATE_K, include_scores)


def rerank_candidates(base_rankings: dict[str, list[str]], docs: list[dict[str, Any]],
                      queries: list[dict[str, Any]], evidence_by_query: dict[str, list[set[str]]],
                      cross_encoder: Any, candidate_k: int, include_scores: bool = False):
    """Rerank the first candidate_k IDs of base_rankings; exact score ties preserve base order."""
    started = perf_counter()
    docs_by_id = {row["_id"]: row for row in docs}
    candidate_pools: dict[str, list[str]] = {}
    pairs: list[tuple[str, str]] = []
    pair_slices: dict[str, tuple[int, int]] = {}
    candidate_sufficiency: dict[str, float] = {}
    for query in queries:
        qid = query["query_id"]
        candidate_ids = base_rankings[qid][:candidate_k]
        if not candidate_ids or any(chunk_id not in docs_by_id for chunk_id in candidate_ids):
            raise ValueError("reranker candidate list is empty or contains an unknown chunk ID")
        candidate_pools[qid] = candidate_ids
        start = len(pairs)
        pairs.extend((query["text"], docs_by_id[chunk_id]["text"]) for chunk_id in candidate_ids)
        pair_slices[qid] = (start, len(pairs))
        candidate_set = set(candidate_ids)
        candidate_sufficiency[qid] = float(any(bundle <= candidate_set for bundle in evidence_by_query[qid]))

    raw_scores = cross_encoder.predict(pairs, batch_size=RERANKER_BATCH_SIZE,
                                       show_progress_bar=False, convert_to_numpy=True)
    if hasattr(raw_scores, "tolist"):
        raw_scores = raw_scores.tolist()
    if raw_scores and isinstance(raw_scores[0], list):
        if any(len(row) != 1 for row in raw_scores):
            raise ValueError("CrossEncoder must return one scalar relevance score per candidate")
        raw_scores = [row[0] for row in raw_scores]
    if len(raw_scores) != len(pairs) or not all(math.isfinite(float(score)) for score in raw_scores):
        raise ValueError("CrossEncoder returned invalid candidate scores")

    rankings: dict[str, list[str]] = {}
    reranker_scores: dict[str, dict[str, float]] = {}
    for qid, (start, end) in pair_slices.items():
        candidate_ids = candidate_pools[qid]
        candidate_scores = raw_scores[start:end]
        reranker_scores[qid] = {chunk_id: float(score) for chunk_id, score in zip(candidate_ids, candidate_scores)}
        reranked = [candidate_ids[index] for index in sorted(
            range(len(candidate_ids)), key=lambda index: (-float(candidate_scores[index]), index))
        ]
        candidate_set = set(candidate_ids)
        rankings[qid] = reranked + [chunk_id for chunk_id in base_rankings[qid] if chunk_id not in candidate_set]
    rerank_seconds = perf_counter() - started
    if include_scores:
        return rankings, candidate_pools, candidate_sufficiency, rerank_seconds, reranker_scores
    return rankings, candidate_pools, candidate_sufficiency, rerank_seconds


def probe_reranker(cross_encoder: Any) -> None:
    emit_stage("reranker_probe", RERANKER_REVISION)
    scores = cross_encoder.predict(
        [("synthetic RQ1 query probe", "synthetic RQ1 passage probe")],
        batch_size=RERANKER_BATCH_SIZE, show_progress_bar=False, convert_to_numpy=True,
    )
    if hasattr(scores, "tolist"):
        scores = scores.tolist()
    if not isinstance(scores, list) or len(scores) != 1:
        raise RuntimeError("synthetic reranker probe returned an invalid score shape")
    score = scores[0]
    if isinstance(score, (list, tuple)):
        if len(score) != 1:
            raise RuntimeError("synthetic reranker probe returned an invalid score shape")
        score = score[0]
    try:
        finite = math.isfinite(float(score))
    except (TypeError, ValueError, OverflowError):
        finite = False
    if not finite:
        raise RuntimeError("synthetic reranker probe returned a non-finite score")
    emit_stage("reranker_probe_ok", RERANKER_REVISION)


def load_reranker(device: str) -> tuple[Any, float]:
    emit_stage("load_reranker_revision", RERANKER_REVISION)
    reranker_load_started = perf_counter()
    loaded = CrossEncoder(RERANKER_MODEL, revision=RERANKER_REVISION, max_length=RERANKER_MAX_LENGTH,
                          device=device, local_files_only=False)
    loaded.model.float().eval()
    load_seconds = perf_counter() - reranker_load_started
    emit_stage("reranker_loaded", RERANKER_REVISION)
    probe_reranker(loaded)
    return loaded, load_seconds
