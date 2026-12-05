# Trung Lâm RQ1 runner and Kaggle report entrypoint

This is the RQ1 executable. It reuses the frozen run01 retrievers while routing every new run to a unique run-ID directory. The public repository contains no private corpus, QA text, qrels, predictions, model cache, or transfer package.

## Smoke: one command, synthetic data only

Requires the pinned RQ1 dependencies and Python 3.11.16. The smoke path first imports the actual full engine, then exercises fabricated ranking rows; it does not access the private package, load a model, or contact a service.

```bash
python3.11 artifacts/trunglam/rq1/run.py --mode smoke
```

It exercises BM25, TF-IDF, a deterministic synthetic dense-vector stand-in, RRF, AND/OR evidence scoring, and writes `metrics.json`, `predictions.jsonl`, and `run_manifest.json` under `artifacts/trunglam/rq1/runs/<run-id>/`. Smoke scores are pipeline checks, not benchmark results. The run ID is generated automatically and an existing output directory is never overwritten.

The expanded RRF path has its own data-free smoke check:

```bash
uv run --project artifacts/trunglam/rq1 --locked python artifacts/trunglam/rq1/run_expanded.py --smoke
```

It imports `full_engine` before exercising fabricated ranking lists, and does not need a dataset or load source text. Missing Python modules are reported by name without exposing a traceback.

## Full: private package required

The private package is not in GitHub. Obtain the approved package locally, then run:

```bash
uv run --project artifacts/trunglam/rq1 --locked python artifacts/trunglam/rq1/run.py \
  --mode full --package /absolute/path/to/trunglam-private-package/rq1
```

`pyproject.toml`, `.python-version`, and `uv.lock` pin the full-mode runtime. Use the `rq1/` subdirectory of the private package as `--package`. Full mode checks the pinned SHA-256 of the private package manifest, every manifest-listed file, and the run01 input hashes before loading retrieval dependencies. A missing package, changed package, or mismatched input fails before retrieval starts. The dense model revision must already be in the local Hugging Face cache; loading is `local_files_only=True`, and the runner does not download a model or upload data.

The locked comparison matrix for the expanded Kaggle diagnostic is in [`expanded_method_matrix.json`](expanded_method_matrix.json). It contains the four run01 controls and one previously benchmarked, compatible equal-weight BM25+TF-IDF+dense RRF configuration (`k=60`). Weighted RRF is omitted because no compatible same-corpus setup was found; rerankers and parent-context are omitted because their prior runs used different corpora/budgets or did not preserve the original chunk ID at top-5. All five return original chunk IDs and use the same top-5 and AND/OR evidence metric.

The new RQ1 transfer package is assembled by `stage_kaggle_package.py` from the verified private run01 package. It transfers the exact corpus, query text only for the 346 scored rows, run population, qrels/evidence bundles, exclusion overlay, integrity manifests, and the six small run01 comparison files. It does not transfer reference answers, answerability/rejected rows, full source-page text/URLs, archive/pilot files, notebook outputs, or failed-run logs. The query-only file is derived from the locked GT; the corpus and test72 population/qrels remain byte-identical to run01. The transfer package has its own manifest hash and release version.

The Kaggle run reports test72 as a **seen-test diagnostic** because run01 already scored it. The selection rule is dev only (full-evidence@5, then nDCG@5, MRR@5, fixed method order); the historical run01 TF-IDF selection is not changed. Test metrics are not used to tune or select. The Kaggle notebook saves ordered top-5 chunk IDs and aggregate reports under a new run ID; it does not print query text, source text, reference answers, or credentials.

The Kaggle runtime dependency pins are in [`requirements-kaggle.txt`](requirements-kaggle.txt). The notebook installs only those pinned packages, runs the import-plus-synthetic smoke, then preflights the private dataset before starting retrieval. The full run requires the exact owner/slug/version and manifest SHA in the private notebook pin; it fails if the dataset is absent or differs and never falls back to either RQ2/RQ3 pilot dataset.

## Inputs and outputs

Full mode expects the internal package layout documented in [`shared/dataset-package`](../shared/dataset-package/README.md). It writes ordered top-5 predictions and metrics into a new run directory. No full run is executed by this README or by the public smoke command.

Run outputs are ignored by Git. Do not commit a private package, full-run predictions, test rows, or the local `dataset.lock.json`.

## Latest private Kaggle attempt

Notebook version 3 passed the pinned repository checkout, synthetic smoke, and private dataset preflight (119 pages, 619 chunks, 274 dev, 72 seen-test diagnostic). The retrieval subprocess then exited non-zero before `DEV_SELECTION_LOCKED`; no `metrics.json`, `predictions.jsonl`, or completed run manifest was produced. The notebook suppressed the subprocess stderr, so the exact exception is unavailable from this run. Do not treat it as a benchmark result or rerun without explicit authorization.
