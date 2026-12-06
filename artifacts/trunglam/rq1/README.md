# Trung Lâm RQ1 — retrieval

Folder map and the short reproduction recipe are in the [Trung Lâm README](../README.md). This page holds the RQ1 protocol details. The public repository contains no private corpus, QA text, qrels, predictions, model cache, or transfer package.

| File | Role |
|---|---|
| `run_expanded.py` | Main Kaggle runner: seven-method expanded comparison. |
| `full_engine.py` | Shared retrievers and metrics (BM25, TF-IDF, dense, RRF, AND/OR evidence). |
| `runner_diagnostics.py` | Subprocess wrapper that keeps only safe stage/failure lines. |
| `expanded_method_matrix.json` | Locked method matrix for the expanded run. |
| `requirements-kaggle.txt` | Packages the Kaggle notebook installs. |
| `pyproject.toml`, `uv.lock`, `.python-version` | Local runtime pin (Python 3.11.16). |
| `stage_kaggle_package.py` | Builds the Kaggle transfer package from the private run01 package. |
| `run.py`, `run_config.json` | Original run01 runner (four methods) and its locked config. |

The Kaggle notebook fetches `run_expanded.py`, `full_engine.py`, `runner_diagnostics.py` and `expanded_method_matrix.json` from pinned commit `4762637eb48ffa96b4a3a95256df936ed42003cc`. Do not rename them or change their logic without re-pinning the notebook. The seventh method (below) changes `run_expanded.py` and `expanded_method_matrix.json`, so it runs only after the notebook is re-pinned to a commit that contains it; the recorded six-method result stays tied to `4762637e`.

## Expanded Kaggle run

### Smoke (no data)

```bash
uv run --project artifacts/trunglam/rq1 --locked python artifacts/trunglam/rq1/run_expanded.py --smoke
python3.11 artifacts/trunglam/rq1/runner_diagnostics.py --smoke
```

The first command imports `full_engine`, then exercises the encoder embedding shape/finiteness and reranker scalar-score shape/finiteness contracts with synthetic stand-ins before exercising fabricated ranking lists. It does not need a dataset or load either model/source text. The full subprocess performs the same probes with the pinned models (`--probe-only`) and begins retrieval only if both pass. Missing Python modules are reported by name without exposing a traceback. The second command exercises the diagnostics filter with fake subprocesses only.

### Method matrix

The locked comparison matrix is in [`expanded_method_matrix.json`](expanded_method_matrix.json). It contains the four run01 controls, equal-weight BM25+TF-IDF+dense RRF (`k=60`), TF-IDF top-20 followed by the previously configured multilingual mMiniLM CrossEncoder and top-5, and (seventh, last in fixed order) `hybrid_bm25_dense_rrf30_mminilm_rerank_top5`: the BM25+dense equal-weight RRF ranking (`k=60`, same code path and chunk-ID tie-break as the run01 hybrid control) truncated to its top-30 candidates and reranked by the same CrossEncoder pin, ties preserving RRF order, top-5 original chunk IDs. The seventh method matches the system pipeline diagram (hybrid retrieval, then rerank); it was pre-registered before any of its scores were seen and is not tuned. It reports a candidate-pool metric over its RRF top-30 (`candidate_full_evidence@30`), like the TF-IDF reranker does over its top-20. In the single-benchmark path the encoder is freed after dense ranking and before the CrossEncoder is loaded; the reranked methods reuse the dense ranks already in memory. The reranker is pre-registered as `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1`, revision `1427fd652930e4ba29e8149678df786c240d8825`, max pair length 512, CPU, batch size 8. The method reuses `sentence-transformers`; it returns original chunk IDs and uses the same top-5 AND/OR evidence metrics. Its candidate-pool metric reports whether the TF-IDF top-20 already contains one complete evidence bundle, before reranking. Latency is split-stage wall time per query, includes the TF-IDF stage and reranker work for the TF-IDF reranker (BM25, dense, RRF and reranker work for the hybrid reranker), amortizes shared index/encoding work, and excludes model loading. The pre-registration uses the repo's existing multilingual model pin and operational settings, not this run's scores. Weighted RRF remains omitted because no compatible same-corpus setup was found; parent-context remains omitted because no verified original-chunk-ID return path was found.

### Transfer package

`stage_kaggle_package.py` assembles the RQ1 transfer package from the verified private run01 package. It transfers the exact corpus, query text only for the 346 scored rows, run population, qrels/evidence bundles, exclusion overlay, integrity manifests, and the six small run01 comparison files. It does not transfer reference answers, answerability/rejected rows, full source-page text/URLs, archive/pilot files, notebook outputs, or failed-run logs. The query-only file is derived from the locked GT; the corpus and test72 population/qrels remain byte-identical to run01. The transfer package has its own manifest hash and release version.

### Selection and reporting

Test72 is reported as a **seen-test diagnostic** because run01 already scored it. The selection rule is dev only (full-evidence@5, then nDCG@5, MRR@5, fixed method order); selection and ranking span all seven methods, with the hybrid reranker last in the fixed order; the historical run01 TF-IDF selection is not changed. Test metrics are not used to tune or select. The notebook saves ordered top-5 chunk IDs and aggregate reports under a new run ID; it does not print query text, source text, reference answers, or credentials.

The notebook installs only the pins in [`requirements-kaggle.txt`](requirements-kaggle.txt), runs the import-plus-synthetic smoke, then preflights the private dataset before starting retrieval. The full run requires the exact owner/slug/version and manifest SHA in the private notebook pin; it fails if the dataset is absent or differs and never falls back to either RQ2/RQ3 pilot dataset.

## Run01 baseline (`run.py`)

`run.py` is the original run01 runner for the four controls (BM25, TF-IDF, dense, BM25+dense RRF) configured in `run_config.json`. It reuses `full_engine.py` and writes each run to a unique run-ID directory under `rq1/runs/`; an existing output directory is never overwritten. `full_engine.py` records the SHA-256 of `run.py` in its run manifest, so `run.py` stays alongside it.

Synthetic smoke (no private package, no model load, no network):

```bash
python3.11 artifacts/trunglam/rq1/run.py --mode smoke
```

It exercises BM25, TF-IDF, a deterministic synthetic dense-vector stand-in, RRF and AND/OR evidence scoring, and writes `metrics.json`, `predictions.jsonl` and `run_manifest.json`. Smoke scores are pipeline checks, not benchmark results.

Full reproduction from the approved private package (`rq1/` subdirectory):

```bash
uv run --project artifacts/trunglam/rq1 --locked python artifacts/trunglam/rq1/run.py \
  --mode full --package /absolute/path/to/trunglam-private-package/rq1
```

Full mode checks the pinned SHA-256 of the private package manifest, every manifest-listed file, and the run01 input hashes before loading retrieval dependencies. A missing package, changed package, or mismatched input fails before retrieval starts. The dense model revision must already be in the local Hugging Face cache; loading is `local_files_only=True`, and the runner does not download a model or upload data.

## Inputs and outputs

Full mode expects the package layout documented in [`shared/dataset-package`](../shared/dataset-package/README.md). Run outputs are ignored by Git. Do not commit a private package, full-run predictions, test rows, or the local `dataset.lock.json`.

## Latest recorded private Kaggle attempt

Notebook version 4 passed the pinned repository checkout, synthetic RRF smoke, and private dataset preflight (119 pages, 619 chunks, 274 dev, 72 seen-test diagnostic), then failed at `import_dependencies` before encoder load. The saved Kaggle diagnostic redacted the exception message, so the exact missing module in that run is unconfirmed. Local import reproduction against the same pinned RQ1 packages succeeds after moving the pure lexical helper out of the application module that imports Pydantic; a pydantic-blocked import smoke now passes. No `metrics.json`, `predictions.jsonl`, or completed run manifest was produced. Do not treat this as a benchmark result or rerun without explicit authorization.
