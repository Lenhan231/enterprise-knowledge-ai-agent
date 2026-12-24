#!/usr/bin/env bash
# Waits for process $1 (the GPU run), then runs ten rewritten questions on the CPU.
set -euo pipefail
R=~/capstone-work/rq5/run; G=~/projects/enterprise-knowledge-ai-agent; P=$G/artifacts/zalo-legal/rq5
while kill -0 "$1" 2>/dev/null; do sleep 5; done
[ "$(ls $R/real-rewrite/*-cuda.meta.json | wc -l)" = 7 ] || { echo "GPU run incomplete, CPU not started"; exit 1; }
export PYTHONPATH=$R/pylibs PYTHONDONTWRITEBYTECODE=1 TQDM_DISABLE=1 HF_HUB_DISABLE_PROGRESS_BARS=1
exec "$G/.venv/bin/python" -u "$P/run_retrieval.py" --src "$R/prod-src/src" --chunks ~/capstone-work/rq5/chunks-512-256-fixed-ocr.jsonl --documents "$P/documents.csv" --questions "$R/questions-rewritten.csv" \
  --rq2 "$R/m/zalo-legal-e5small/s42" --rq3 "$R/m/kaggle-rq3/notebooks/ltrngnhn/zalo-rq3-test/output/versions/1/7_distill-seed42/best" --out "$R/real-rewrite" --device cpu --limit 10 --configs S0,G,D,F,C,E,B
