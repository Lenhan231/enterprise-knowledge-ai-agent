#!/bin/bash
# RQ5: voyage-4-large (V1) and voyage-4-large + rerank-3 (V2) called from the VPS, 100 questions, typed and rewritten.
# Own container; production services are not touched. Restart the container to resume. The key file is removed at the end.
cd /rq5/voyage; export VOYAGE_API_KEY="$(cat voyage.key)" HF_HOME=/rq5/hf PYTHONPATH=/rq5/lib PYTHONDONTWRITEBYTECODE=1
run() {  # configuration, questions file, output folder; 15 passages per rerank call fit a key without a payment method
  python -u run_retrieval.py --src /rq5/prod-src/src --chunks /rq5/chunks-512-256-fixed-ocr.jsonl --documents /rq5/documents.csv --questions /rq5/$2 \
    --rq2 - --rq3 - --device api --rerank-size 15 --out $3 --configs $1
}
v1() { run V1 questions.csv off && mkdir -p on && cp -n off/index-voyage-*.npz on/ && run V1 questions-rewritten.csv on; }
v2() { until [ -e off/V1-api.meta.json ]; do sleep 20; kill -0 $a 2>/dev/null || return 1; done; run V2 questions.csv off && run V2 questions-rewritten.csv on; }
v1 >> v1.log 2>&1 & a=$!
v2 >> v2.log 2>&1; b=$?
wait $a; c=$?
[ $b$c = 00 ] && rm -f voyage.key
echo "$(date +%T) finished, V1 exit $c, V2 exit $b"; exit $((b + c))
