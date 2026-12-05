# Trung Lâm RQ1 runner and Kaggle report entrypoint

This is the RQ1 executable. It reuses the frozen run01 retrievers while routing every new run to a unique run-ID directory. The public repository contains no private corpus, QA text, qrels, predictions, model cache, or transfer package.

## Smoke: one command, synthetic data only

Requires the pinned RQ1 dependencies and Python 3.11.16. The smoke path first imports the actual full engine, then exercises fabricated ranking rows; it does not access the private package, load a model, or contact a service.

```bash
python3.11 artifacts/trunglam/rq1/run.py --mode smoke
```

It exercises BM25, TF-IDF, a deterministic synthetic dense-vector stand-in, RRF, AND/OR evidence scoring, and writes `metrics.json`, `predictions.jsonl`, and `run_manifest.json` under `artifacts/trunglam/rq1/runs/<run-id>/`. Smoke scores are pipeline checks, not benchmark results. The run ID is generated automatically and an existing output directory is never overwritten.

The expanded Kaggle path has a data-free smoke check:

```bash
uv run --project artifacts/trunglam/rq1 --locked python artifacts/trunglam/rq1/run_expanded.py --smoke
```

It imports `full_engine`, then exercises the encoder embedding shape/finiteness and reranker scalar-score shape/finiteness contracts with synthetic stand-ins before exercising fabricated ranking lists. It does not need a dataset or load either model/source text. The full subprocess performs the same probes with the pinned models and begins retrieval only if both pass. Missing Python modules are reported by name without exposing a traceback.

## Full: private package required

The private package is not in GitHub. Obtain the approved package locally, then run:

```bash
uv run --project artifacts/trunglam/rq1 --locked python artifacts/trunglam/rq1/run.py \
  --mode full --package /absolute/path/to/trunglam-private-package/rq1
```

`pyproject.toml`, `.python-version`, and `uv.lock` pin the full-mode runtime. Use the `rq1/` subdirectory of the private package as `--package`. Full mode checks the pinned SHA-256 of the private package manifest, every manifest-listed file, and the run01 input hashes before loading retrieval dependencies. A missing package, changed package, or mismatched input fails before retrieval starts. The dense model revision must already be in the local Hugging Face cache; loading is `local_files_only=True`, and the runner does not download a model or upload data.

The locked comparison matrix for the expanded Kaggle diagnostic is in [`expanded_method_matrix.json`](expanded_method_matrix.json). It contains the four run01 controls, equal-weight BM25+TF-IDF+dense RRF (`k=60`), and TF-IDF top-20 followed by the previously configured multilingual mMiniLM CrossEncoder and top-5. The reranker is pre-registered as `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1`, revision `1427fd652930e4ba29e8149678df786c240d8825`, max pair length 512, CPU, batch size 8. The method reuses `sentence-transformers`; it returns original chunk IDs and uses the same top-5 AND/OR evidence metrics. Its candidate-pool metric reports whether the TF-IDF top-20 already contains one complete evidence bundle, before reranking. Latency is split-stage wall time per query, includes the TF-IDF stage and reranker work for the new method, amortizes shared index/encoding work, and excludes model loading. The pre-registration uses the repo's existing multilingual model pin and operational settings, not this run's scores. Weighted RRF remains omitted because no compatible same-corpus setup was found; parent-context remains omitted because no verified original-chunk-ID return path was found.

The new RQ1 transfer package is assembled by `stage_kaggle_package.py` from the verified private run01 package. It transfers the exact corpus, query text only for the 346 scored rows, run population, qrels/evidence bundles, exclusion overlay, integrity manifests, and the six small run01 comparison files. It does not transfer reference answers, answerability/rejected rows, full source-page text/URLs, archive/pilot files, notebook outputs, or failed-run logs. The query-only file is derived from the locked GT; the corpus and test72 population/qrels remain byte-identical to run01. The transfer package has its own manifest hash and release version.

The Kaggle run reports test72 as a **seen-test diagnostic** because run01 already scored it. The selection rule is dev only (full-evidence@5, then nDCG@5, MRR@5, fixed method order); the historical run01 TF-IDF selection is not changed. Test metrics are not used to tune or select. The Kaggle notebook saves ordered top-5 chunk IDs and aggregate reports under a new run ID; it does not print query text, source text, reference answers, or credentials.

The Kaggle runtime dependency pins are in [`requirements-kaggle.txt`](requirements-kaggle.txt). The notebook installs only those pinned packages, runs the import-plus-synthetic smoke, then preflights the private dataset before starting retrieval. The full run requires the exact owner/slug/version and manifest SHA in the private notebook pin; it fails if the dataset is absent or differs and never falls back to either RQ2/RQ3 pilot dataset.

## Inputs and outputs

Full mode expects the internal package layout documented in [`shared/dataset-package`](../shared/dataset-package/README.md). It writes ordered top-5 predictions and metrics into a new run directory. No full run is executed by this README or by the public smoke command.

Run outputs are ignored by Git. Do not commit a private package, full-run predictions, test rows, or the local `dataset.lock.json`.

## Latest private Kaggle attempt

Notebook version 4 passed the pinned repository checkout, synthetic RRF smoke, and private dataset preflight (119 pages, 619 chunks, 274 dev, 72 seen-test diagnostic), then failed at `import_dependencies` before encoder load. The saved Kaggle diagnostic redacted the exception message, so the exact missing module in that run is unconfirmed. Local import reproduction against the same pinned RQ1 packages succeeds after moving the pure lexical helper out of the application module that imports Pydantic; a pydantic-blocked import smoke now passes. No `metrics.json`, `predictions.jsonl`, or completed run manifest was produced. Do not treat this as a benchmark result or rerun without explicit authorization.
