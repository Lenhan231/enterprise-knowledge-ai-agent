"""Fixed RQ1 method order, model settings and matrix path."""

from __future__ import annotations

from pathlib import Path


MATRIX_PATH = Path(__file__).resolve().with_name("expanded_method_matrix.json")
TOP_K = 5
RRF_K = 60
BASELINE_METHODS = ["bm25", "tfidf", "dense", "hybrid_bm25_dense_rrf"]
ADDITIONAL_METHOD = "hybrid_bm25_tfidf_dense_rrf"
RERANKER_METHOD = "tfidf_top20_mminilm_rerank_top5"
RERANKER_MODEL = "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"
RERANKER_REVISION = "1427fd652930e4ba29e8149678df786c240d8825"
RERANKER_MAX_LENGTH = 512
RERANKER_CANDIDATE_K = 20
RERANKER_BATCH_SIZE = 8
# Pre-registered before any score was seen: equal-weight BM25+dense RRF (same code path as
# hybrid_bm25_dense_rrf) top-30 candidates, reranked by the same pinned CrossEncoder.
HYBRID_RERANK_METHOD = "hybrid_bm25_dense_rrf30_mminilm_rerank_top5"
HYBRID_RERANK_CANDIDATE_K = 30
METHODS = BASELINE_METHODS + [ADDITIONAL_METHOD, RERANKER_METHOD, HYBRID_RERANK_METHOD]
BM25_K1 = 1.2
BM25_B = 0.75
MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
MODEL_REVISION = "e8f8c211226b894fcb81acc59f3b34ba3efd5f42"
MAX_SEQ_LENGTH = 512
SEED = 42
