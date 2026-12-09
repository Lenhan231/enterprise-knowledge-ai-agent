"""Every RQ1 parameter in one place. Nothing here depends on the data.

The seven methods, in the fixed order used to break ties:

  1 bm25                          word-match score (BM25)
  2 tfidf                         word-match score (TF-IDF on 1-2 word phrases)
  3 dense                         meaning-match: MiniLM embeddings, cosine score
  4 hybrid_bm25_dense_rrf         BM25 + dense, merged by reciprocal rank fusion (RRF)
  5 hybrid_bm25_tfidf_dense_rrf   BM25 + TF-IDF + dense, merged by RRF
  6 tfidf_top20_..._rerank_top5   TF-IDF top 20, re-ordered by a cross-encoder, keep 5
  7 hybrid_..._rrf30_..._rerank   method 4's top 30, re-ordered by the same cross-encoder, keep 5

methods/ implements them, evaluation/ grades them and writes the results, run.py runs them in order.
"""

from __future__ import annotations

TOP_K = 5                  # every method returns 5 chunks
SEED = 42

# 1. BM25
BM25_K1 = 1.2
BM25_B = 0.75

# 2. TF-IDF (scikit-learn TfidfVectorizer, fitted on the corpus chunks only)
TFIDF_PARAMS = {"analyzer": "word", "token_pattern": r"(?u)\b\w+\b", "ngram_range": (1, 2), "lowercase": True,
                "strip_accents": None, "use_idf": True, "smooth_idf": True, "sublinear_tf": True, "norm": "l2"}

# 3. Dense encoder (also used for methods 4, 5 and 7)
MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
MODEL_REVISION = "e8f8c211226b894fcb81acc59f3b34ba3efd5f42"
MAX_SEQ_LENGTH = 512
DENSE_BATCH_SIZE = 8

# 4, 5, 7. Reciprocal rank fusion: each list adds 1 / (RRF_K + rank), every list has weight 1
RRF_K = 60

# 6, 7. Cross-encoder reranker (same model for both)
RERANKER_MODEL = "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"
RERANKER_REVISION = "1427fd652930e4ba29e8149678df786c240d8825"
RERANKER_MAX_LENGTH = 512
RERANKER_BATCH_SIZE = 8
RERANKER_CANDIDATE_K = 20        # method 6: rerank the first 20 of TF-IDF
HYBRID_RERANK_CANDIDATE_K = 30   # method 7: rerank the first 30 of method 4

# Grading and reporting
BOOTSTRAP_RESAMPLES = 2000       # per-question bootstrap for the 95% confidence interval
SHORT_CHUNK_CHARS = 100          # diagnostics flag a missing chunk shorter than this

BASELINE_METHODS = ["bm25", "tfidf", "dense", "hybrid_bm25_dense_rrf"]
ADDITIONAL_METHOD = "hybrid_bm25_tfidf_dense_rrf"
RERANKER_METHOD = "tfidf_top20_mminilm_rerank_top5"
HYBRID_RERANK_METHOD = "hybrid_bm25_dense_rrf30_mminilm_rerank_top5"
METHODS = BASELINE_METHODS + [ADDITIONAL_METHOD, RERANKER_METHOD, HYBRID_RERANK_METHOD]

_RERANK = {"reranker": RERANKER_MODEL, "revision": RERANKER_REVISION, "max_pair_tokens": RERANKER_MAX_LENGTH,
           "batch_size": RERANKER_BATCH_SIZE, "device": "cpu", "top_k": TOP_K}
# Copied into every run's run_config.json so a result file says what produced it.
METHOD_CONFIGS = [
    {"id": "bm25", "config": {"k1": BM25_K1, "b": BM25_B,
                              "tokenization": "Unicode word tokens; casefold; project lexical_tsquery cleanup"}},
    {"id": "tfidf", "config": {**TFIDF_PARAMS, "ngram_range": list(TFIDF_PARAMS["ngram_range"])}},
    {"id": "dense", "config": {"model": MODEL_NAME, "revision": MODEL_REVISION, "device": "cpu",
                               "max_sequence_length": MAX_SEQ_LENGTH, "normalize_embeddings": True,
                               "batch_size": DENSE_BATCH_SIZE}},
    {"id": "hybrid_bm25_dense_rrf", "config": {"inputs": ["positive-score BM25 ranking", "full dense ranking"], "rrf_k": RRF_K}},
    {"id": ADDITIONAL_METHOD, "config": {"inputs": ["positive-score BM25 ranking", "positive-score TF-IDF ranking",
                                                    "full dense ranking"], "rrf_k": RRF_K}},
    {"id": RERANKER_METHOD, "config": {"candidate_retriever": "tfidf", "candidate_k": RERANKER_CANDIDATE_K, **_RERANK}},
    {"id": HYBRID_RERANK_METHOD, "config": {"candidate_retriever": "hybrid_bm25_dense_rrf",
                                            "candidate_k": HYBRID_RERANK_CANDIDATE_K, **_RERANK}},
]
SELECTION = {"questions": "all scored questions", "primary": "full_evidence@5", "tie_break": "fixed method order"}
