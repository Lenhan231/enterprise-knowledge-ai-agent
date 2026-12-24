#!/bin/bash
# RQ5 speed on the VPS CPU: ten questions, typed and rewritten, seven configurations. Runs in its own container; production services are not touched.
while [ $(ls /rq5/hf/hub/models--AITeamVN--*/snapshots/*/model.safetensors 2>/dev/null | wc -l) -lt 2 ] || ls /rq5/hf/hub/models--AITeamVN--*/blobs/*.incomplete >/dev/null 2>&1; do sleep 5; done; sleep 15
cd /rq5; export HF_HOME=/rq5/hf PYTHONPATH=/rq5/lib PYTHONDONTWRITEBYTECODE=1 TQDM_DISABLE=1 HF_HUB_DISABLE_PROGRESS_BARS=1
for set in S0,G,D,F,C E B; do for q in off on; do
  f=questions.csv; [ $q = on ] && f=questions-rewritten.csv
  echo "$(date +%T) $set rewrite $q"
  python -u run_retrieval.py --src prod-src/src --chunks chunks-512-256-fixed-ocr.jsonl --documents documents.csv --questions $f --rq2 /models/zalo-legal-e5small/s42 --rq3 /models/zalo-legal-mminilm/s42 --out out-$q --device cpu --limit 10 --configs $set
done; done; echo "$(date +%T) finished"
