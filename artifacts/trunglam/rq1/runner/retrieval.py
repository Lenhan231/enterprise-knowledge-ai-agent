"""Rank documents and load and probe the pinned retrieval models."""

from __future__ import annotations

import gc
import math
import os
import random
import re
import sys
from collections import Counter
from pathlib import Path
from statistics import mean
from time import perf_counter
from typing import Any

import numpy as np
import torch
from sentence_transformers import CrossEncoder, SentenceTransformer
from sklearn.feature_extraction.text import TfidfVectorizer

from config import (
    BM25_B, BM25_K1, MAX_SEQ_LENGTH, MODEL_NAME, MODEL_REVISION, RERANKER_BATCH_SIZE,
    RERANKER_CANDIDATE_K, RERANKER_MAX_LENGTH, RERANKER_MODEL, RERANKER_REVISION,
    HYBRID_RERANK_CANDIDATE_K, RRF_K, SEED, TOP_K,
)
from report import emit_stage

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "src"))
from core.retrieval.lexical import lexical_tsquery  # noqa: E402


def tokenize(text: str) -> list[str]:
    return re.findall(r"[\w]+", text.casefold(), flags=re.UNICODE)


def score_ordered(doc_ids: list[str], scores: np.ndarray, top_scores_out: dict[str, float]) -> list[str]:
    order = sorted(range(len(doc_ids)), key=lambda i: (-float(scores[i]), doc_ids[i]))
    top = order[:TOP_K]
    top_scores_out.update({doc_ids[i]: float(scores[i]) for i in top})
    return [doc_ids[i] for i in order]


def bm25_rank(docs: list[dict[str, Any]], queries: list[dict[str, Any]], *,
              deterministic_terms: bool = False) -> tuple[dict[str, list[str]], dict[str, dict[str, float]], dict[str, int]]:
    tokenized = {doc["_id"]: tokenize(doc["text"]) for doc in docs}
    lengths = {qid: len(tokens) for qid, tokens in tokenized.items()}
    average_length = mean(lengths.values())
    doc_frequency: Counter[str] = Counter()
    frequencies = {}
    for doc_id, tokens in tokenized.items():
        frequencies[doc_id] = Counter(tokens)
        doc_frequency.update(set(tokens))
    doc_ids = [doc["_id"] for doc in docs]
    rankings, top_scores, positive_counts = {}, {}, {}
    for query in queries:
        terms = set(tokenize(lexical_tsquery(query["text"])))
        ordered_terms = sorted(terms) if deterministic_terms else terms
        scores = np.zeros(len(docs), dtype=np.float64)
        for i, doc in enumerate(docs):
            doc_id = doc["_id"]
            doc_len = lengths[doc_id]
            total = 0.0
            for term in ordered_terms:
                tf = frequencies[doc_id].get(term, 0)
                df = doc_frequency.get(term, 0)
                if tf and df:
                    idf = math.log(1.0 + (len(docs) - df + 0.5) / (df + 0.5))
                    total += idf * (tf * (BM25_K1 + 1.0)) / (tf + BM25_K1 * (1.0 - BM25_B + BM25_B * doc_len / average_length))
            scores[i] = total
        rankings[query["query_id"]] = score_ordered(doc_ids, scores, top_scores.setdefault(query["query_id"], {}))
        positive_counts[query["query_id"]] = int(np.count_nonzero(scores > 0))
    return rankings, top_scores, positive_counts


def tfidf_rank(docs: list[dict[str, Any]], queries: list[dict[str, Any]]) -> tuple[dict[str, list[str]], dict[str, dict[str, float]], dict[str, int], dict[str, Any]]:
    vectorizer = TfidfVectorizer(
        analyzer="word", token_pattern=r"(?u)\b\w+\b", ngram_range=(1, 2), lowercase=True,
        strip_accents=None, use_idf=True, smooth_idf=True, sublinear_tf=True, norm="l2",
    )
    doc_ids = [doc["_id"] for doc in docs]
    matrix = vectorizer.fit_transform([doc["text"] for doc in docs])
    rankings, top_scores, positive_counts = {}, {}, {}
    for query in queries:
        scores = (vectorizer.transform([query["text"]]) @ matrix.T).toarray().ravel()
        qid = query["query_id"]
        rankings[qid] = score_ordered(doc_ids, scores, top_scores.setdefault(qid, {}))
        positive_counts[qid] = int(np.count_nonzero(scores > 0))
    config = {"fit_on": "corpus chunks only", "ngram_range": [1, 2], "lowercase": True,
              "strip_accents": None, "sublinear_tf": True, "norm": "l2",
              "zero_score_tie_break": "chunk ID ascending"}
    return rankings, top_scores, positive_counts, config


def encode_dense(model: SentenceTransformer, docs: list[dict[str, Any]], queries: list[dict[str, Any]]) -> tuple[dict[str, list[str]], dict[str, dict[str, float]], np.ndarray, dict[str, Any]]:
    doc_ids = [doc["_id"] for doc in docs]
    doc_vectors = model.encode([doc["text"] for doc in docs], batch_size=8, normalize_embeddings=True,
                               convert_to_numpy=True, show_progress_bar=False)
    query_vectors = model.encode([query["text"] for query in queries], batch_size=8, normalize_embeddings=True,
                                 convert_to_numpy=True, show_progress_bar=False)
    rankings, top_scores = {}, {}
    for i, query in enumerate(queries):
        scores = doc_vectors @ query_vectors[i]
        qid = query["query_id"]
        rankings[qid] = score_ordered(doc_ids, scores, top_scores.setdefault(qid, {}))
    return rankings, top_scores, doc_vectors, {"model": MODEL_NAME, "revision": MODEL_REVISION, "device": str(model.device),
        "max_seq_length": model.max_seq_length, "normalize_embeddings": True, "batch_size": 8,
        "similarity": "dot product on L2-normalized embeddings", "local_files_only": True}


def encode_dense_queries(model: SentenceTransformer, docs: list[dict[str, Any]], doc_vectors: np.ndarray,
                         queries: list[dict[str, Any]]) -> tuple[dict[str, list[str]], dict[str, dict[str, float]]]:
    doc_ids = [doc["_id"] for doc in docs]
    query_vectors = model.encode([query["text"] for query in queries], batch_size=8, normalize_embeddings=True,
                                 convert_to_numpy=True, show_progress_bar=False)
    rankings, top_scores = {}, {}
    for i, query in enumerate(queries):
        scores = doc_vectors @ query_vectors[i]
        qid = query["query_id"]
        rankings[qid] = score_ordered(doc_ids, scores, top_scores.setdefault(qid, {}))
    return rankings, top_scores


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


def setup_inference(requested):
    cuda = torch.cuda.is_available()
    device = ("cuda" if cuda else "cpu") if requested == "auto" else requested
    if device == "cuda" and not cuda:
        raise RuntimeError("CUDA was requested and no CUDA device is available")
    random.seed(SEED)
    np.random.seed(SEED)
    torch.manual_seed(SEED)
    if cuda:
        torch.cuda.manual_seed_all(SEED)
    torch.set_num_threads(min(4, len(os.sched_getaffinity(0))) if hasattr(os, "sched_getaffinity") else min(4, os.cpu_count() or 1))
    torch.use_deterministic_algorithms(True, warn_only=True)
    torch.backends.cudnn.deterministic = True
    torch.backends.cudnn.benchmark = False
    torch.backends.cuda.matmul.allow_tf32 = False
    torch.backends.cudnn.allow_tf32 = False
    return {"requested_device": requested, "device": device,
            "device_name": torch.cuda.get_device_name(0) if device == "cuda" else None,
            "torch_version": str(torch.__version__), "cuda_version": torch.version.cuda,
            "dtype": "float32", "autocast": False, "tf32": False, "seed": SEED, "deterministic_warn_only": True,
            "cublas_workspace_config": os.environ["CUBLAS_WORKSPACE_CONFIG"]}


def probe_encoder(model: Any) -> None:
    emit_stage("encoder_probe")
    probe = model.encode(["synthetic RQ1 encoder probe"], normalize_embeddings=True,
                         convert_to_numpy=True, show_progress_bar=False)
    if probe.ndim != 2 or probe.shape[0] != 1 or probe.shape[1] == 0 or not all(
            math.isfinite(float(value)) for value in probe[0]):
        raise RuntimeError("synthetic encoder probe returned an invalid embedding")
    emit_stage("encoder_probe_ok")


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


def probe_models(requested_device: str) -> None:
    device = setup_inference(requested_device)["device"]
    model = SentenceTransformer(MODEL_NAME, revision=MODEL_REVISION,
                               device=device, local_files_only=False).float().eval()
    model.max_seq_length = MAX_SEQ_LENGTH
    probe_encoder(model)
    del model
    gc.collect()
    reranker = CrossEncoder(RERANKER_MODEL, revision=RERANKER_REVISION,
                            max_length=RERANKER_MAX_LENGTH, device=device, local_files_only=False)
    reranker.model.float().eval()
    probe_reranker(reranker)
