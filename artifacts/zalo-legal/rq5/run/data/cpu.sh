#!/usr/bin/env bash
# Put the original CPU parser image back; same code, models and settings.
set -euo pipefail
cd "$(dirname "$0")"; D=docker.exe; SRC=~/projects/ekai-prod
mapfile -t VO < <(grep -oE 'DOCUMENT_PROCESSING_VIETOCR_[A-Z_]+: \$\{[^}]*\}' "$SRC/docker-compose.yml" | sed -E 's/^([A-Z_]+): \$\{[A-Z_]+:-(.*)\}$/-e\n\1=\2/')
E="$(sed 's/^/-e /' env.list | tr '\n' ' ')"
$D rm -f rq5-docproc >/dev/null
$D create --name rq5-docproc --network rq5 --label rq5=1 $E "${VO[@]}" -e DOCLING_CACHE_DIR=/models/docling -e PADDLE_PDX_CACHE_HOME=/models/paddlex -e HF_HOME=/models/huggingface --memory 10g -v rq5_doc_models:/models enterprise-knowledge-document-processing:local >/dev/null
tar -C "$SRC" --exclude=__pycache__ --exclude=src/app/static -c src | $D cp - rq5-docproc:/app/
$D start rq5-docproc
