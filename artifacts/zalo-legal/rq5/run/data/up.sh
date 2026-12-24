#!/usr/bin/env bash
# Isolated RQ5 stack: main's code in the existing images, its own database, no production secrets.
set -euo pipefail
cd "$(dirname "$0")"; D=docker.exe; SRC=~/projects/ekai-prod
umask 077
[ -f env.list ] || { P=$(openssl rand -hex 16); cat > env.list <<X
INTERNAL_SERVICE_TOKEN=$(openssl rand -hex 24)
AUTH_SECRET_KEY=$(openssl rand -hex 32)
DEMO_ADMIN_USERNAME=rq5admin
DEMO_ADMIN_PASSWORD=$P
POSTGRES_PASSWORD=$P
DATABASE_URL=postgresql://postgres:$P@rq5-pg:5432/postgres
SUPABASE_URL=http://rq5-storage:8000
SUPABASE_SECRET_KEY=local-stub
EMBEDDING_MODEL=/models/zalo-legal-e5small/s42
EMBEDDING_MAX_SEQUENCE_LENGTH=512
X
}
$D network inspect rq5 >/dev/null 2>&1 || $D network create rq5 >/dev/null
E="$(sed 's/^/-e /' env.list | tr '\n' ' ')"
mk() { local name=$1; shift; $D rm -f "$name" >/dev/null 2>&1 || true; $D create --name "$name" --network rq5 --label rq5=1 "$@" >/dev/null; }
code() { tar -C "$SRC" --exclude=__pycache__ --exclude=src/app/static -c src | $D cp - "$1:/app/"; }
$D run --rm -v ekai-prod_document_model_cache:/a:ro -v rq5_doc_models:/b alpine sh -c '[ -d /b/paddlex ] || cp -a /a/. /b/' &
mk rq5-pg $E -v rq5_pg:/var/lib/postgresql/data pgvector/pgvector:0.8.0-pg16; $D start rq5-pg >/dev/null
mk rq5-storage -v rq5_storage:/data enterprise-knowledge-backend-api:local uvicorn storage_stub:app --app-dir /stub --host 0.0.0.0 --port 8000
mkdir -p stub && cp storage_stub.py stub/ && chmod 755 stub && chmod 644 stub/*; tar -c stub | $D cp - rq5-storage:/; $D start rq5-storage >/dev/null
mk rq5-embeddings $E -e SERVICE_KIND=embeddings -e EMBEDDING_BACKEND=local --gpus all -v rq5_emb_models:/models enterprise-knowledge-embeddings:gpu
code rq5-embeddings; mkdir -p m/zalo-legal-e5small; cp -rn ~/capstone-work/hf-upload/repo-e5small/s42 m/zalo-legal-e5small/; tar -C m -c . | $D cp - rq5-embeddings:/models; $D start rq5-embeddings >/dev/null
wait
VO=(); while read -r v; do VO+=(-e "$v"); done < <(grep -oE 'DOCUMENT_PROCESSING_VIETOCR_[A-Z_]+: \$\{[^}]*\}' "$SRC/docker-compose.yml" | sed -E 's/^([A-Z_]+): \$\{[A-Z_]+:-(.*)\}$/\1=\2/')
mk rq5-docproc $E "${VO[@]}" -e DOCLING_CACHE_DIR=/models/docling -e PADDLE_PDX_CACHE_HOME=/models/paddlex -e HF_HOME=/models/huggingface --memory 10g -v rq5_doc_models:/models enterprise-knowledge-document-processing:local
code rq5-docproc; $D start rq5-docproc >/dev/null
mk rq5-backend $E -e BACKEND_ONLY=1 -e EMBEDDING_BACKEND=remote -e EMBEDDING_PRELOAD=0 -e RERANKER_PRELOAD=0 -e EMBEDDINGS_URL=http://rq5-embeddings:8000 -e DOCUMENT_PROCESSING_URL=http://rq5-docproc:8000 -v rq5_hf:/models enterprise-knowledge-backend-api:local
code rq5-backend; $D start rq5-backend >/dev/null
$D ps -a --filter label=rq5=1 --format '{{.Names}} {{.Status}}'
