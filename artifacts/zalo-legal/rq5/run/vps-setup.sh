set -e
cd /rq5
uv pip install -q --no-cache --target lib --no-deps openai==2.41.0 distro jiter sniffio psycopg==3.3.5 psycopg-binary==3.3.5 pgvector==0.5.0 sqlglot==30.19.0 sentencepiece==0.2.3
mkdir -p hf/hub; for m in /models/hub/models--*; do ln -sfn $m hf/hub/$(basename $m); done
HF_HOME=/rq5/hf python - <<'P'
from huggingface_hub import snapshot_download
for repo, rev in (("AITeamVN/Vietnamese_Embedding", "dea33aa1ab339f38d66ae0a40e6c40e0a9249568"), ("AITeamVN/Vietnamese_Reranker", "f536976248403314225d7fdfdbc87f0e9516a54e")):
    print(snapshot_download(repo, revision=rev, ignore_patterns=["*.py", "*.md"]), flush=True)
P
echo SETUP-OK
