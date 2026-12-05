# Trung Lâm RQ1 runner

This is the RQ1 executable. It reuses the frozen run01 retrieval implementation and config for full mode, while routing every new run to a unique run-ID directory. The public repository contains no private corpus, QA, qrels, predictions, model cache, or package.

## Smoke: one command, synthetic data only

Requires Python 3.11.16. The smoke path uses only the standard library and fabricated corpus/query rows; it does not access the private package, load a model, or contact a service.

```bash
python3.11 artifacts/trunglam/rq1/run.py --mode smoke
```

It exercises BM25, TF-IDF, a deterministic synthetic dense-vector stand-in, RRF, AND/OR evidence scoring, and writes `metrics.json`, `predictions.jsonl`, and `run_manifest.json` under `artifacts/trunglam/rq1/runs/<run-id>/`. Smoke scores are pipeline checks, not benchmark results. The run ID is generated automatically and an existing output directory is never overwritten.

## Full: private package required

The private package is not in GitHub. Obtain the approved package locally, then run:

```bash
uv run --project artifacts/trunglam/rq1 --locked python artifacts/trunglam/rq1/run.py \
  --mode full --package /absolute/path/to/trunglam-private-package/rq1
```

`pyproject.toml`, `.python-version`, and `uv.lock` pin the full-mode runtime. Use the `rq1/` subdirectory of the private package as `--package`. Full mode checks the pinned SHA-256 of the private package manifest, every manifest-listed file, and the run01 input hashes before loading retrieval dependencies. A missing package, changed package, or mismatched input fails before retrieval starts. The dense model revision must already be in the local Hugging Face cache; loading is `local_files_only=True`, and the runner does not download a model or upload data.

Successful full runs keep the locked 119-page/619-chunk corpus, approved 274/72 dev/test population, 4-row run-only exclusion overlay, evidence bundles, BM25/TF-IDF/dense/RRF settings, and dev-only selection rule. They write to a fresh `runs/<run-id>/` directory and never write to or replace the frozen run01 output. Test scoring occurs only after dev selection, as in the original runner. The frozen labels/split remain provisional.

## Inputs and outputs

Full mode expects the internal package layout documented in [`shared/dataset-package`](../shared/dataset-package/README.md). It writes ordered top-5 predictions and metrics into a new run directory. No full run is executed by this README or by the public smoke command.

Run outputs are ignored by Git. Do not commit a private package, full-run predictions, or test rows.
