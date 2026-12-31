"""Shared retrieval dispatch, embedding lifecycle, and ranked-result mapping."""

from __future__ import annotations

import os
from time import perf_counter
from typing import Literal

from core.database.document_chunks_repository import DocumentChunkRepository
from core.database import search_settings
from core.latency import measure
from core.embeddings import EmbeddingService
from core.retrieval.amounts import normalize_amounts
from core.retrieval.methods import hybrid, parent, translated_hybrid
from core.retrieval.retrieval import (
    RankedChunk, RetrievalRequest, RetrievalResponse, SourceLocation, make_chunk_id,
)

# Dense search's best passages always reach the reranker, on top of the fused candidates (#54).
RERANK_DENSE_EXTRA = 10


def _parent_key(chunk):
    """Windows of one article share its title (MaxP groups them); other chunks stand alone."""
    title = chunk.metadata.get("article_title")
    return (chunk.document_id, title) if title else (chunk.document_id, "chunk", chunk.chunk_index)


def _join_chunks(texts: list[str]) -> str:
    """Join consecutive chunks, writing the text they share (the chunk overlap) only once."""
    joined = texts[0]
    for previous, text in zip(texts, texts[1:]):
        # Shorter matches are chance (a shared letter or word), not the overlap.
        shared = next((size for size in range(min(len(previous), len(text)), 19, -1) if previous.endswith(text[:size])), 0)
        joined += text[shared:] if shared else "\n" + text
    return joined


def _expand_neighbours(repository, chunks, radius, company, roles):
    """Attach same-page/section neighbours to reranked chunks; ACL is rechecked by the repository.

    A chunk already inside a higher-ranked window is dropped, and windows never repeat a chunk,
    so the answer prompt does not see the same text twice.
    """
    windows = repository.expand_parent_contexts(chunks, company=company, roles=roles, radius=radius)
    kept, contexts, covered = [], {}, set()
    for chunk in chunks:
        key = (chunk.document_id, chunk.chunk_index)
        if key in covered:
            continue
        window = windows.get(key)
        if window:
            fresh = [i for i in window["chunk_indices"] if (chunk.document_id, i) not in covered]
            texts = dict(zip(window["chunk_indices"], window.get("texts") or []))
            if texts:
                window = {**window, "text": _join_chunks([texts[i] for i in fresh]), "chunk_indices": fresh,
                          "parent_chunk_count": len(fresh)}
            contexts[key] = window
            covered.update((chunk.document_id, i) for i in window["chunk_indices"])
        covered.add(key)
        kept.append(chunk)
    return kept, contexts


class RetrievalService:
    def __init__(
        self,
        embedding_service: EmbeddingService | None = None,
        repository: DocumentChunkRepository | None = None,
        query_translator=None,
        reranker=None,
    ) -> None:
        self.embedding_service = embedding_service
        self._own_embeddings = embedding_service is None
        self.repository = repository or DocumentChunkRepository()
        self.query_translator = query_translator
        self.reranker = reranker
        self._translation_llm = None

    def _get_translator(self):
        if self.query_translator is None:
            from core.llm.groq_provider import GroqProvider
            from core.retrieval.query_translator import QueryTranslator
            self._translation_llm = GroqProvider()
            self.query_translator = QueryTranslator(self._translation_llm)
        return self.query_translator

    @measure("retrieval_total")
    def retrieve(
        self, request: RetrievalRequest, company: str | None = None,
        roles: list[str] | None = None,
        method: Literal["dense", "bm25", "hybrid", "parent", "translated_hybrid", "translated_hybrid_rerank", "dense_rerank"] = "dense_rerank",
        dense_weight: float = 1.0, bm25_weight: float = 2.0, rrf_k: int = 60,
        document_ids: list[str] | None = None,
        metadata_filter: dict | None = None,
        query_language: str = "auto",
        document_languages: dict[str, str] | None = None,
        candidates: int | None = None,  # how many first-stage hits the reranker sees (default 30)
        embedding_model: str | None = None,  # the model of the stored vectors, when the caller knows it
        bm25_share: int | None = None,  # percent; dense and dense_rerank then search with BM25 too (hybrid)
        trace: bool = False,  # also return how every passage found was ranked, for the administrator's trial question
    ) -> RetrievalResponse:
        """Run one selected retrieval method and map its chunks to the public contract."""
        if not isinstance(request, RetrievalRequest):
            raise TypeError("request must be a RetrievalRequest")
        if method not in {"dense", "bm25", "hybrid", "parent", "translated_hybrid", "translated_hybrid_rerank", "dense_rerank"}:
            raise ValueError("method must be dense, bm25, hybrid, parent, translated_hybrid, translated_hybrid_rerank, or dense_rerank")
        if bm25_share is not None and (method not in {"dense", "dense_rerank"} or not 0 < bm25_share < 100):
            raise ValueError("bm25_share needs method dense or dense_rerank and a percent from 1 to 99")
        # Only the search query changes; answer generation and the claim check keep the user's own question.
        original_query = request.query
        search_query = normalize_amounts(request.query)
        if search_query != request.query:
            request = request.model_copy(update={"query": search_query})
        started = perf_counter()
        query_embedding = None
        if method != "bm25":
            with measure("embedding"):
                if getattr(self, "_own_embeddings", False):
                    model = embedding_model or search_settings.embedding_model()
                    if getattr(self.embedding_service, "model_name", None) != model:
                        self.embedding_service = EmbeddingService(model)
                query_embedding = self.embedding_service.embed_query(request.query)

        options = {"company": company, "roles": roles}
        if metadata_filter:
            options["metadata_filter"] = metadata_filter
        if document_ids is not None:
            if not isinstance(document_ids, list) or any(
                not isinstance(value, str) or not value.strip() for value in document_ids
            ):
                raise ValueError("document_ids must be a list of non-empty document IDs")
            options["document_ids"] = document_ids
        parent_contexts = {}
        retrieval_details = {}
        if method in {"translated_hybrid", "translated_hybrid_rerank"}:
            candidate_request = (
                request.model_copy(update={"top_k": max(candidates or 30, request.top_k)})
                if method == "translated_hybrid_rerank" else request
            )
            chunks, retrieval_details = translated_hybrid.search(
                self.repository, query_embedding, candidate_request, self._get_translator,
                query_language=query_language, document_languages=document_languages,
                dense_weight=dense_weight, bm25_weight=bm25_weight, rrf_k=rrf_k, **options,
                embed=self.embedding_service.embed_query if self.embedding_service is not None else None,
                dense_extra=RERANK_DENSE_EXTRA if method == "translated_hybrid_rerank" else 0,
            )
        elif method == "dense_rerank":
            # Benchmarked RQ4 pipeline: dense pool of 100 chunks -> top-30 articles (MaxP) -> rerank -> top-k.
            pool = (
                hybrid.fused_pool(self.repository, query_embedding, 100, bm25_share, query=request.query, **options)
                if bm25_share else self.repository.similarity_search(
                    query_embedding, 100, query=request.query, method="dense", **options))
            seen = {}
            for chunk in pool:
                seen.setdefault(_parent_key(chunk), []).append(chunk)
            groups = list(seen.values())[:max(candidates or 30, request.top_k)]
            chunks = [chunk for group in groups for chunk in group]
            retrieval_details = {"effective_method": "dense_rerank", "candidate_method": "dense",
                                 "candidate_parents": len(groups), "candidate_chunks": len(chunks),
                                 "normalized_query": request.query}
        elif bm25_share:
            chunks = hybrid.fused_pool(
                self.repository, query_embedding, 100, bm25_share, query=request.query, **options)[:request.top_k]
        elif method == "parent":
            chunks, parent_contexts = parent.search(
                self.repository, query_embedding, request, **options,
            )
        else:
            fusion_options = (
                {"dense_weight": dense_weight, "bm25_weight": bm25_weight, "rrf_k": rrf_k}
                if method == "translated_hybrid_rerank" else {}
            )
            chunks = self.repository.similarity_search(
                query_embedding, request.top_k, query=request.query, method=method,
                **fusion_options, **options,
            )

        found = chunks
        ranked = None
        if method in {"translated_hybrid_rerank", "dense_rerank"}:
            from core.retrieval.reranker import CHAT_PASSAGES, MAX_PASSAGES, BGEReranker
            reranker_name = search_settings.reranker()
            # Only chat says how many passages it wants, and only chat waits long enough for a slow model.
            chunks = chunks[:(CHAT_PASSAGES if candidates else MAX_PASSAGES).get(reranker_name)]
            if self.reranker is None:
                self.reranker = BGEReranker()
            retrieval_details["candidate_method"] = retrieval_details["effective_method"]
            rerank_query = retrieval_details.get("normalized_query") or request.query
            chunks, rerank_details = self.reranker.rerank(
                rerank_query, chunks, len(chunks) if method == "dense_rerank" else request.top_k,
                **({"maxp": True} if method == "dense_rerank" else {}),
                **({"model_name": reranker_name} if reranker_name else {}))
            retrieval_details.update(rerank_details)
            ranked = chunks
            if method == "dense_rerank":
                best = {}
                for chunk in chunks:  # reranked best-first: MaxP keeps each article's best passage
                    best.setdefault(_parent_key(chunk), chunk)
                chunks = list(best.values())[:request.top_k]
            else:
                retrieval_details["effective_method"] = (
                    "dense_rerank" if retrieval_details.get("dense_fallback") else method
                )
            radius = int(os.getenv("KNOWLEDGE_CONTEXT_RADIUS", "0"))
            if radius and chunks:
                chunks, parent_contexts = _expand_neighbours(self.repository, chunks, radius, company, roles)
                retrieval_details["context_radius"] = radius

        # Recorded for every search that embedded the question, reranked or not.
        if query_embedding is not None:
            retrieval_details.setdefault("embedding_model", getattr(self.embedding_service, "model_name", None))

        if bm25_share:
            retrieval_details["bm25_share"] = bm25_share

        if trace:
            scores = {(chunk.document_id, chunk.chunk_index): chunk.retrieval_score for chunk in ranked or []}
            retrieval_details["trace"] = {
                "vector": [round(float(value), 3) for value in (query_embedding or [])[:10]],
                **({"bm25_share": bm25_share} if bm25_share else {}),
                "passages": [{  # in the order Search found them
                    "document_id": chunk.document_id, "chunk_index": chunk.chunk_index,
                    "page": chunk.metadata.get("page_number"), "similarity": round(chunk.retrieval_score, 4),
                    "score": scores.get((chunk.document_id, chunk.chunk_index)), "text": chunk.content[:240],
                } for chunk in found],
            }

        results = []
        for rank, chunk in enumerate(chunks, start=1):
            context = parent_contexts.get((chunk.document_id, chunk.chunk_index), {})
            metadata = dict(chunk.metadata)
            if method == "parent" or context:
                indices = context.get("chunk_indices", [chunk.chunk_index])
                metadata.update({
                    "parent_id": f"{chunk.document_id}::parent::{indices[0]}-{indices[-1]}",
                    "parent_chunk_indices": indices,
                    "parent_chunk_count": context.get("parent_chunk_count", len(indices)),
                    "parent_context_type": context.get("parent_context_type", "page_window"),
                })
            results.append(RankedChunk(
                rank=rank,
                chunk_id=make_chunk_id(chunk.document_id, chunk.chunk_index),
                document_id=chunk.document_id,
                text=context.get("text", chunk.content),
                score=chunk.retrieval_score,
                source=chunk.document_name,
                location=SourceLocation(
                    chunk_index=chunk.chunk_index,
                    page_number=chunk.metadata.get("page_number"),
                    section_title=chunk.metadata.get("section_title") or chunk.metadata.get("article_title"),
                ),
                metadata=metadata,
                retrieval_method=method,
            ))
        if search_query != original_query:
            retrieval_details["amount_normalized_query"] = search_query
        return RetrievalResponse(
            query=original_query,
            latency_ms=(perf_counter() - started) * 1000,
            results=results,
            method=method,
            retrieval_details=retrieval_details,
        )

    def close(self) -> None:
        try:
            self.repository.close()
        finally:
            if self._translation_llm is not None:
                self._translation_llm.close()
