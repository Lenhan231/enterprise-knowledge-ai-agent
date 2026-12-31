#!/bin/bash
# Pair D on the VPS CPU: ten rewritten questions, 30 candidates, embedding alone and then BM25 + embedding. Same script and threads as 23 December.
cd /rq5; export HF_HOME=/rq5/hf PYTHONPATH=/rq5/lib PYTHONDONTWRITEBYTECODE=1 TQDM_DISABLE=1 HF_HUB_DISABLE_PROGRESS_BARS=1
for first in embedding hybrid; do
  mkdir -p cand/$first-30; cp out-on/index-rq2-*.npz cand/$first-30/; echo "$(date +%T) $first 30"
  python -u run_candidates.py $first 30 --src prod-src/src --chunks chunks-512-256-fixed-ocr.jsonl --documents documents.csv --questions questions-rewritten.csv --rq2 /models/zalo-legal-e5small/s42 --rq3 /models/zalo-legal-mminilm/s42 --out cand/$first-30 --device cpu --limit 10 --configs D
done; echo "$(date +%T) finished"
