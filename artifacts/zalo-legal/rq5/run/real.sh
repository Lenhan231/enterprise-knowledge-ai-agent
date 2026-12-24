#!/usr/bin/env bash
# RQ5 part 1, the real run: real.sh [gpu|cpu]: 7 configurations on the GPU (100 questions) or the CPU (10 questions). No API call. Rerun to resume.
set -euo pipefail
R=~/capstone-work/rq5/run; G=~/projects/enterprise-knowledge-ai-agent; P=$G/artifacts/zalo-legal/rq5
export PYTHONPATH=$R/pylibs PYTHONDONTWRITEBYTECODE=1 TQDM_DISABLE=1 HF_HUB_DISABLE_PROGRESS_BARS=1
[ -z "$(git -C "$G" status --porcelain -- "$P")" ] || { echo "Commit the RQ5 folder first: questions and design are locked before the run"; exit 1; }
run() { "$G/.venv/bin/python" -u "$P/run_retrieval.py" --src "$R/prod-src/src" --chunks ~/capstone-work/rq5/chunks-512-256-fixed-ocr.jsonl \
  --documents "$P/documents.csv" --questions "$P/questions.csv" --rq2 "$R/m/zalo-legal-e5small/s42" \
  --rq3 "$R/m/kaggle-rq3/notebooks/ltrngnhn/zalo-rq3-test/output/versions/1/7_distill-seed42/best" --out "$R/real" "$@"; }
if [ "${1:-gpu}" = cpu ]; then run --device cpu --limit 10 --configs S0,G,D,F,C,E,B; else run --device cuda --configs S0,G,D,E,F,C,B; fi
