# Tái lập RQ1

## Pins

Notebook constants copied from the pinned notebook:

```python
DATASET = "ltrngnhn/trunglam-rq1-eval-20261205"
VERSION = 7
PIN = "93f49f03f40a8f7f0609fb418f920fd1eb3d390e3cc8285ddc4f2575c4312c50"
DEVICE = "cpu"
RUN_BENCHMARK = True
REPO = "https://github.com/Lenhan231/enterprise-knowledge-ai-agent.git"
COMMIT = "af05ee5a7772fdb0db77dc62395b0b9e314e6b36"
```

Python version (`.python-version`): `3.11.16`. Kaggle package file (`requirements-kaggle.txt`):

```text
numpy==2.3.5
scikit-learn==1.9.1
sentence-transformers==6.0.1
torch==2.14.0
pandas==3.0.0
matplotlib==3.10.8
```

The model revisions are pinned in `runner/expanded_method_matrix.json`. The environment is CPU with FP32 and pinned package versions.

## Preflight

```bash
uv run --project artifacts/trunglam/rq1 --locked python artifacts/trunglam/rq1/runner/run_expanded.py --dataset-root "$TRUNGLAM_RQ1_DATASET_ROOT" --expected-dataset-ref "$TRUNGLAM_RQ1_DATASET_REF" --expected-dataset-version 7 --expected-manifest-sha256 93f49f03f40a8f7f0609fb418f920fd1eb3d390e3cc8285ddc4f2575c4312c50 --device cpu --output-root artifacts/trunglam/rq1/runs --preflight-only
```

## Full CPU run

Use the same command without `--preflight-only`.

## Required checks

Preflight must verify the pinned dataset manifest, file checksums, counts, IDs, and corpus/qrels/evidence relationships. The notebook verifies runtime, output SHA-256 values, and CPU-reference coverage before showing metrics. The smoke commands in [README](README.md#smoke-local) use synthetic inputs only.
