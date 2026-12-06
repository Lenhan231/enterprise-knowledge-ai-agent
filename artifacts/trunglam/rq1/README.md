# Trung Lâm RQ1 — retrieval

Folder map and the short reproduction recipe are in the [Trung Lâm README](../README.md). This page holds the RQ1 protocol details. The public repository contains no private corpus, QA text, qrels, predictions, model cache, or transfer package.

| File | Role |
|---|---|
| `run_expanded.py` | Main Kaggle runner: seven-method expanded comparison. |
| `full_engine.py` | Shared retrievers and metrics (BM25, TF-IDF, dense, RRF, AND/OR evidence). |
| `runner_diagnostics.py` | Subprocess wrapper that keeps only safe stage/failure lines. |
| `expanded_method_matrix.json` | Locked method matrix for the expanded run. |
| `requirements-kaggle.txt` | Dependency list for earlier Kaggle runs. |
| `pyproject.toml`, `uv.lock`, `.python-version` | Local runtime pin (Python 3.11.16). |
| `stage_kaggle_package.py` | Builds the Kaggle transfer package from the private run01 package. |
| `run.py`, `run_config.json` | Original run01 runner (four methods) and its locked config. |

The Kaggle notebook fetches `run_expanded.py`, `full_engine.py`, `runner_diagnostics.py` and `expanded_method_matrix.json` from its `COMMIT` pin. The recorded six-method result used commit `4762637e`.

## Expanded Kaggle run

### Smoke (no data)

```bash
uv run --project artifacts/trunglam/rq1 --locked python artifacts/trunglam/rq1/run_expanded.py --smoke
python3.11 artifacts/trunglam/rq1/runner_diagnostics.py --smoke
```

The first command tests the model interfaces, the candidate pools, the AND/OR scoring, paired comparison and CPU drift reporting with synthetic data. The notebook uses `--probe-only` to check the pinned models. The second command exercises the diagnostics filter with fake subprocesses.

### Method matrix

The locked matrix keeps the four run01 controls, equal-weight BM25+TF-IDF+dense RRF (`k=60`), TF-IDF top-20 with CrossEncoder rerank, and BM25+dense RRF top-30 with the same reranker. The reranker is `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1`, revision `1427fd652930e4ba29e8149678df786c240d8825`, max pair length 512, batch size 8. Score ties preserve candidate order in both rerankers. The single-benchmark path frees the encoder before loading the CrossEncoder. Latency includes first-stage and rerank work, amortizes shared encoding/indexing, and excludes model loading. [Method matrix](expanded_method_matrix.json)

### Transfer package

`stage_kaggle_package.py` assembles the RQ1 transfer package from the verified private run01 package. It transfers the exact corpus, query text only for the 346 scored rows, run population, qrels/evidence bundles, exclusion overlay, integrity manifests, and the six small run01 comparison files. It does not transfer reference answers, answerability/rejected rows, full source-page text/URLs, archive/pilot files, notebook outputs, or failed-run logs. The query-only file is derived from the locked GT; the corpus and test72 population/qrels remain byte-identical to run01. The transfer package has its own manifest hash and release version.

### Selection and reporting

The legacy dev/test profile uses full-evidence@5 on dev, then nDCG@5, MRR@5 and fixed method order. Test72 remains a **seen-test diagnostic**. In the v5 benchmark, selection uses the full-evidence pass count over all 346 scored queries and fixed method order on ties. Methods with equal pass counts share a rank.

### Merged v7 benchmark

The v7 benchmark merges 346 v5 and 53 v6r5 queries over one 619-chunk corpus with 589 qrels and 399 evidence-bundle rows. Each query carries `source_set` and `evidence_size` (the smallest sufficient set). The local staging command below verifies both parent manifests and the exclusion overlay, then creates a checksummed mount. Its private `v5_cpu_reference.jsonl` contains the top-five IDs and full-evidence flags from the pinned completed CPU run.

```bash
python artifacts/trunglam/rq1/stage_kaggle_package.py --merge-v7-from "$COMBINED_MOUNT" \
  --hold-overlay "$HOLD_OVERLAY" --v5-cpu-predictions "$OUT7_PREDICTIONS" --destination "$V7_MOUNT"
python artifacts/trunglam/rq1/run_expanded.py --dataset-root "$V7_MOUNT" \
  --expected-dataset-ref ltrngnhn/trunglam-rq1-eval-20261205 --expected-dataset-version 7 \
  --expected-manifest-sha256 93f49f03f40a8f7f0609fb418f920fd1eb3d390e3cc8285ddc4f2575c4312c50 --preflight-only
```

The seven methods are ranked once by the full-evidence@5 pass count, with the fixed method order breaking selection ties. `metrics.json` gives the headline table and views by source set and evidence size (1, 2, 3, 5+). Full-evidence@5 requires one complete sufficient set. Recall@5, MRR@5, nDCG@5, and Hit@1–5 use positive qrels. All scores have 95% query-level percentile bootstrap intervals (2,000 samples, seed 42). Exact two-sided McNemar tests on full-evidence@5 use Holm correction over 21 comparisons within each of the 399-query and 53-query populations.

`predictions.jsonl` and `diagnostics.jsonl` contain 2,793 rows each. The latter records first-stage rank, pool coverage, reranker scores and ranks, gold chunk length, and the highest final rank of any gold chunk outside the top five. The failure summary counts reranker failures on queries where BM25 or TF-IDF succeeds. It applies these labels in order: pool lacks a full set, reranker lost a full set from the first-stage top five, every reachable set is missing a gold chunk under 100 characters, or other. Shortness is a descriptive flag. `drift_report.json` records per-method counts and individual v5 top-five changes and full-evidence flips versus CPU.

`--device auto` chooses CUDA if available and otherwise CPU. The notebook requests CUDA explicitly and verifies T4, with Kaggle metadata `"enable_gpu": true` and `"machine_shape": "NvidiaTeslaT4"` (T4 ×2 allocation, runner uses one device). Run metadata records the actual device, PyTorch and CUDA versions, FP32, and deterministic settings. The notebook requires the v7 dataset and uses the stock GPU image. [Kaggle kernel metadata](https://github.com/Kaggle/kaggle-cli/blob/main/docs/kernels_metadata.md)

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

## Historical private Kaggle attempt

Notebook version 4 passed the pinned repository checkout, synthetic RRF smoke, and private dataset preflight (119 pages, 619 chunks, 274 dev, 72 seen-test diagnostic), then failed at `import_dependencies` before encoder load. The saved Kaggle diagnostic redacted the exception message, so the exact missing module in that run is unconfirmed. Local import reproduction against the same pinned RQ1 packages succeeds after moving the pure lexical helper out of the application module that imports Pydantic; a pydantic-blocked import smoke now passes. No `metrics.json`, `predictions.jsonl`, or completed run manifest was produced. Do not treat this as a benchmark result or rerun without explicit authorization.
