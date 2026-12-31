"""Dense + BM25 candidate ranking combined with reciprocal-rank fusion."""

from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from typing import TYPE_CHECKING

from core.latency import measure
from core.retrieval.methods.bm25 import BM25_CTES
from core.retrieval.methods.common import eligible_cte, fetch_ranked, lexical_tsquery
from core.retrieval.methods.translated_hybrid import fuse
from core.retrieval.retrieval import RetrievedChunk, make_chunk_id

if TYPE_CHECKING:
    from core.database.document_chunks_repository import DocumentChunkRepository


def search(
    repository: DocumentChunkRepository,
    query_embedding: list[float] | None,
    limit: int,
    *, query: str | None = None, company: str | None = None,
    roles: list[str] | None = None, dense_weight: float = 1.0,
    bm25_weight: float = 2.0, rrf_k: int = 60,
    document_ids: list[str] | None = None,
    metadata_filter: dict | None = None,
) -> list[RetrievedChunk]:
    eligible, parameters = eligible_cte(
        query_embedding, query, company, roles,
        include_vector=True, include_lexical=True, document_ids=document_ids,
        metadata_filter=metadata_filter,
    )
    parameters.append(lexical_tsquery(query))
    parameters.extend((limit * 10, limit * 10, dense_weight, rrf_k, bm25_weight, rrf_k, limit))
    sql = "WITH " + eligible + "," + BM25_CTES + """,
        vector_candidates AS (
            SELECT id, similarity_score, vector_distance, year_match,
                   row_number() OVER (ORDER BY year_match DESC, vector_distance, id) AS candidate_rank
            FROM eligible
            ORDER BY year_match DESC, vector_distance, id
            LIMIT %s
        ),
        bm25_candidates AS (
            SELECT id, bm25_score,
                   row_number() OVER (ORDER BY year_match DESC, bm25_score DESC, id) AS candidate_rank
            FROM bm25_scores
            ORDER BY year_match DESC, bm25_score DESC, id
            LIMIT %s
        ),
        combined AS (
            SELECT id, %s / (%s + candidate_rank) AS rrf_score FROM vector_candidates
            UNION ALL
            SELECT id, %s / (%s + candidate_rank) AS rrf_score FROM bm25_candidates
        ),
        ranked AS (
            SELECT id, sum(rrf_score) AS rrf_score FROM combined GROUP BY id
        )
        SELECT e.document_name, e.chunk_index, e.content, e.metadata,
               r.rrf_score AS retrieval_score
        FROM ranked AS r JOIN eligible AS e ON e.id = r.id
        ORDER BY r.rrf_score DESC, e.vector_distance, e.id
        LIMIT %s
    """
    return fetch_ranked(repository, sql, parameters)


def fused_pool(repository: DocumentChunkRepository, query_embedding: list[float], limit: int, bm25_share: int,
               *, query: str, **filters) -> list[RetrievedChunk]:
    """The first `limit` chunks of the dense and of the BM25 search, joined by reciprocal rank fusion (k 60).

    Only the order comes from the fusion: retrieval_score stays the embedding similarity, which is what the
    answer prompt and the page show.
    """
    def ranked(method):
        options = {"similarity_scores": True} if method == "bm25" else {}
        return repository.similarity_search(query_embedding, limit, query=query, method=method, **options, **filters)

    # Each search pays a database round trip, so they overlap.
    with measure("database_retrieval"), ThreadPoolExecutor(max_workers=2) as pool:
        rankings = [{make_chunk_id(chunk.document_id, chunk.chunk_index): chunk for chunk in chunks}
                    for chunks in pool.map(ranked, ("bm25", "dense"))]
    order, _ = fuse(rankings, [bm25_share / 100, (100 - bm25_share) / 100])
    found = {**rankings[0], **rankings[1]}
    return [found[chunk_id] for chunk_id in order[:limit]]
