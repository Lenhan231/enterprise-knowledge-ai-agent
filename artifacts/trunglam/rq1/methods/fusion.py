"""Methods 4-5: merge several rankings by reciprocal rank fusion (RRF)."""

from __future__ import annotations

from config import RRF_K, TOP_K


def rrf_rank(bm25: dict[str, list[str]], bm25_positive: dict[str, int],
             dense: dict[str, list[str]], qids: list[str]) -> tuple[dict[str, list[str]], dict[str, dict[str, float]]]:
    rankings, top_scores = {}, {}
    for qid in qids:
        scores: dict[str, float] = {}
        for rank, doc_id in enumerate(bm25[qid][:bm25_positive[qid]], start=1):
            scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (RRF_K + rank)
        for rank, doc_id in enumerate(dense[qid], start=1):
            scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (RRF_K + rank)
        ranked = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
        rankings[qid] = [doc_id for doc_id, _ in ranked]
        top_scores[qid] = {doc_id: float(score) for doc_id, score in ranked[:TOP_K]}
    return rankings, top_scores


def three_way_rrf(bm25: dict[str, list[str]], bm25_positive: dict[str, int],
                  tfidf: dict[str, list[str]], tfidf_positive: dict[str, int],
                  dense: dict[str, list[str]], qids: list[str]) -> tuple[dict[str, list[str]], dict[str, dict[str, float]]]:
    rankings: dict[str, list[str]] = {}
    score_maps: dict[str, dict[str, float]] = {}
    for qid in qids:
        scores: dict[str, float] = {}
        for ranked, positive_count in ((bm25[qid], bm25_positive[qid]), (tfidf[qid], tfidf_positive[qid])):
            for rank, chunk_id in enumerate(ranked[:positive_count], start=1):
                scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (RRF_K + rank)
        for rank, chunk_id in enumerate(dense[qid], start=1):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (RRF_K + rank)
        ranked = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
        rankings[qid] = [chunk_id for chunk_id, _ in ranked]
        score_maps[qid] = {chunk_id: float(score) for chunk_id, score in ranked[:TOP_K]}
    return rankings, score_maps
