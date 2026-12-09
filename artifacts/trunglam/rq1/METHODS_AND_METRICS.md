# Phương pháp và metric RQ1

## Bảy phương pháp

Thông số dưới đây lấy từ `runner/expanded_method_matrix.json`.

### `bm25`

```json
{
  "id": "bm25",
  "status": "run01_control",
  "config": {
    "k1": 1.2,
    "b": 0.75,
    "tokenization": "Unicode word tokens; casefold; project lexical_tsquery cleanup"
  }
}
```

### `tfidf`

```json
{
  "id": "tfidf",
  "status": "run01_control",
  "config": {
    "ngram_range": [
      1,
      2
    ],
    "lowercase": true,
    "strip_accents": null,
    "sublinear_tf": true,
    "norm": "l2",
    "fit_on": "corpus chunks only"
  }
}
```

### `dense`

```json
{
  "id": "dense",
  "status": "run01_control",
  "config": {
    "model": "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
    "revision": "e8f8c211226b894fcb81acc59f3b34ba3efd5f42",
    "device": "cpu",
    "max_sequence_length": 512,
    "normalize_embeddings": true,
    "batch_size": 8
  }
}
```

### `hybrid_bm25_dense_rrf`

```json
{
  "id": "hybrid_bm25_dense_rrf",
  "status": "run01_control",
  "config": {
    "fusion": "equal-weight reciprocal rank fusion",
    "inputs": [
      "positive-score BM25 ranking",
      "full dense ranking"
    ],
    "rrf_k": 60,
    "tie_break": "chunk ID ascending"
  }
}
```

### `hybrid_bm25_tfidf_dense_rrf`

```json
{
  "id": "hybrid_bm25_tfidf_dense_rrf",
  "status": "fixed_additional_configuration",
  "prior_evidence": "A three-way equal-RRF family was benchmarked in earlier Trung Lâm pilots on different corpora/splits; those metrics are not pooled with this run.",
  "config": {
    "fusion": "equal-weight reciprocal rank fusion",
    "inputs": [
      "positive-score BM25 ranking",
      "positive-score TF-IDF ranking",
      "full dense ranking"
    ],
    "rrf_k": 60,
    "weights": [
      1,
      1,
      1
    ],
    "tie_break": "chunk ID ascending",
    "output_unit": "original corpus chunk ID",
    "top_k": 5
  }
}
```

### `tfidf_top20_mminilm_rerank_top5`

```json
{
  "id": "tfidf_top20_mminilm_rerank_top5",
  "status": "fixed_additional_configuration",
  "pre_registered_before_current_run": true,
  "rationale": "Reuse the repository's existing multilingual mMiniLM CrossEncoder pin and sentence-transformers dependency; fixed revision and modest 512-token pair limit make the diagnostic reproducible without selecting on this run's scores.",
  "config": {
    "candidate_retriever": "TF-IDF",
    "candidate_k": 20,
    "candidate_fit_on": "corpus chunks only",
    "reranker": "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1",
    "revision": "1427fd652930e4ba29e8149678df786c240d8825",
    "max_pair_tokens": 512,
    "device": "cpu",
    "batch_size": 8,
    "local_files_only": false,
    "top_k": 5,
    "tie_break": "preserve TF-IDF candidate order",
    "output_unit": "original corpus chunk ID",
    "latency": "TF-IDF split-stage seconds plus CrossEncoder rerank seconds, divided by query count; excludes model load"
  },
  "candidate_pool_metric": "macro any-complete-AND/OR-evidence-bundle@20; report for dev and label test as seen_test_diagnostic"
}
```

### `hybrid_bm25_dense_rrf30_mminilm_rerank_top5`

```json
{
  "id": "hybrid_bm25_dense_rrf30_mminilm_rerank_top5",
  "status": "fixed_additional_configuration",
  "pre_registered_before_current_run": true,
  "rationale": "Matches the system pipeline diagram: hybrid retrieval (BM25 + dense, equal-weight RRF) followed by CrossEncoder rerank. Candidate depth, reranker pin and operational settings were fixed before any score of this method was seen and are not tuned.",
  "config": {
    "candidate_retriever": "hybrid_bm25_dense_rrf (same code path and tie-break as the run01 control)",
    "candidate_inputs": [
      "positive-score BM25 ranking",
      "full dense ranking"
    ],
    "rrf_k": 60,
    "weights": [
      1,
      1
    ],
    "candidate_k": 30,
    "reranker": "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1",
    "revision": "1427fd652930e4ba29e8149678df786c240d8825",
    "max_pair_tokens": 512,
    "device": "cpu",
    "batch_size": 8,
    "local_files_only": false,
    "top_k": 5,
    "tie_break": "preserve RRF candidate order",
    "output_unit": "original corpus chunk ID",
    "model_residency": "dense ranks are computed and the encoder is freed before the CrossEncoder is loaded; dense ranks are reused, not recomputed",
    "latency": "BM25 + dense + RRF fusion split-stage seconds plus CrossEncoder rerank seconds, divided by query count; excludes model load"
  },
  "candidate_pool_metric": "macro any-complete-AND/OR-evidence-bundle@30 over the RRF top-30 candidates, before reranking"
}
```

## Metric và kiểm định

`full_evidence@5` đạt nếu top-5 chứa toàn bộ chunk của ít nhất một bộ bằng chứng đủ. `Recall@5` là tỷ lệ qrels dương trong top-5; `MRR@5` là nghịch đảo hạng của qrel dương đầu tiên; `nDCG@5` là DCG qrels dương chuẩn hóa theo thứ hạng lý tưởng; `Hit@1` đến `Hit@5` cho biết có ít nhất một qrel dương trong từng top-k.

Bootstrap CI percentile 95% lấy 2.000 mẫu có hoàn lại theo câu, seed 42. McNemar exact hai phía so sánh full-evidence flags theo cặp, hiệu chỉnh Holm.

Quy tắc chọn chạy v7: tối đa hóa số câu đạt `full_evidence@5` trên toàn bộ ID đã xác minh; hòa điểm theo thứ tự phương pháp đã khai báo. Không có split dev/test độc lập trong benchmark v7.
