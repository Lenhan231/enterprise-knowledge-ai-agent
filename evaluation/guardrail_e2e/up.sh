#!/bin/bash
# Run a separate copy of the system for this test: database in Docker, services as processes. Never the deployed site.
# Usage: bash up.sh <checkout of main, with .venv from "uv sync --frozen --no-dev --extra docling"> ; ports 8100 to 8105.
# Groq keys come from the environment (GROQ_API_KEY, GROQ_API_KEY_2, ...). Logs: <checkout>/../gtest-logs.
set -euo pipefail
cd "$1"
logs="$(cd .. && pwd)/gtest-logs"; mkdir -p "$logs/files"
docker compose up -d --wait db
db=$(docker inspect "$(docker compose ps -q db)" --format '{{range .NetworkSettings.Networks}}{{.IPAddress}}{{end}}')
export PYTHONPATH=src PYTHONUNBUFFERED=1 HF_HUB_DISABLE_XET=1
export INTERNAL_SERVICE_TOKEN=local-demo-only-internal-token AUTH_SECRET_KEY=local-demo-only-secret-key-not-for-servers
export DATABASE_URL="postgresql://postgres:local-only@$db:5432/postgres"
export ANALYTICS_DATABASE_URL="postgresql://commerce_reader:local-only@$db:5432/postgres"
export LOCAL_STORAGE_DIR="$logs/files" DEMO_ADMIN_USERNAME=admin DEMO_ADMIN_PASSWORD=local-demo
export EMBEDDING_MODEL=/models/zalo-legal-e5small/s42 EMBEDDING_MAX_SEQUENCE_LENGTH=512 RERANKER_MODEL=mminilm-zalo
export EMBEDDINGS_URL=http://127.0.0.1:8101 RERANKER_URL=http://127.0.0.1:8102 RETRIEVAL_SERVICE_URL=http://127.0.0.1:8103
export DOCUMENT_PROCESSING_URL=http://127.0.0.1:8104 FAST_PDF_PROCESSING_URL=http://127.0.0.1:8105
export RETRIEVAL_SERVICE_AUTH=internal RETRIEVAL_SERVICE_TIMEOUT_SECONDS=90 DOCUMENT_PROCESSING_OCR_ENGINE=vietocr
export DOCUMENT_PROCESSING_VIETOCR_REPO_ID=lenhanm1/enterprise-printed-ocr-vietocr-tesseract DOCUMENT_PROCESSING_VIETOCR_CONFIG=vgg_seq2seq
export DOCUMENT_PROCESSING_VIETOCR_FILENAME=vietocr/vgg-seq2seq-enterprise-print.pth
export DOCUMENT_PROCESSING_VIETOCR_REVISION=6deb1cb10ecbf240aead77525e80aa4c58adfb23
# Picture captions would spend the answer model's daily quota on uploads; scanned pages are still read by OCR.
export DOCUMENT_VISION_CAPTIONS=false  # chart reading is off too: no Groq key for that service
start() { # name port module [VAR=value ...]
  local name=$1 port=$2 module=$3; shift 3
  if curl -s -o /dev/null "http://127.0.0.1:$port/health"; then echo "$name already runs"; return; fi
  env "$@" nohup .venv/bin/uvicorn "$module" --host 127.0.0.1 --port "$port" > "$logs/$name.log" 2>&1 &
  echo $! > "$logs/$name.pid"
}
runtime=core.services.runtime:app
start embeddings 8101 $runtime SERVICE_KIND=embeddings EMBEDDING_BACKEND=local
start reranker 8102 $runtime SERVICE_KIND=reranker RERANKER_ALLOW_DOWNLOAD=1 OMP_NUM_THREADS=2
# Without an empty URL it would send each file to itself.
start document-processing 8104 $runtime DOCUMENT_PROCESSING_URL= GROQ_API_KEY= SERVICE_KIND=document-processing EMBEDDING_BACKEND=local
start fast-pdf 8105 $runtime DOCUMENT_PROCESSING_URL= FAST_PDF_PROCESSING_URL= SERVICE_KIND=fast-pdf
export EMBEDDING_BACKEND=remote
start retrieval 8103 $runtime SERVICE_KIND=retrieval
[ -e "$logs/chunking.pid" ] && kill -0 "$(cat "$logs/chunking.pid")" 2>/dev/null ||
  { nohup .venv/bin/python -m core.chunking.worker > "$logs/chunking.log" 2>&1 & echo $! > "$logs/chunking.pid"; }
start backend 8100 app.main:app BACKEND_ONLY=1 EMBEDDING_PRELOAD=0 RERANKER_PRELOAD=0
echo "backend: http://127.0.0.1:8100, logs: $logs"
