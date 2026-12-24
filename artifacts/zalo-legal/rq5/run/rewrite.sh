#!/usr/bin/env bash
# RQ5 part 2: rewrite the 100 questions once through Groq (main bd9dde3f), then search them with the 7 configurations on the GPU.
set -euo pipefail
R=~/capstone-work/rq5/run; G=~/projects/enterprise-knowledge-ai-agent; P=$G/artifacts/zalo-legal/rq5; O=$R/questions-rewritten.csv
export PYTHONPATH=$R/pylibs PYTHONDONTWRITEBYTECODE=1 TQDM_DISABLE=1 HF_HUB_DISABLE_PROGRESS_BARS=1
[ -z "$(git -C "$G" status --porcelain -- "$P/README.md" "$P/questions.csv" "$P/evidence.json" "$P/score.py" "$P/run_retrieval.py" "$P/rewrite.py")" ] || { echo "Commit the RQ5 design first"; exit 1; }
rows() { "$G/.venv/bin/python" -c 'import csv,os,sys; p=sys.argv[1]; print(len(list(csv.DictReader(open(p)))) if os.path.exists(p) else 0)' "$O"; }
stuck=0
while [ "$(rows)" -lt 100 ]; do
  before=$(rows)
  ( set -a; eval "$(grep -E '^GROQ_API_KEY(_[0-9]+)?=' "$G/.env")"; set +a; cd "$R"; "$G/.venv/bin/python" "$P/rewrite.py" --src "$R/prod-src/src" --questions "$P/questions.csv" --out "$O" ) >> "$R/rewrite.log" 2>&1 || true
  if [ "$(rows)" = "$before" ]; then stuck=$((stuck + 1)); else stuck=0; fi
  [ $stuck -lt 5 ] || { echo "Rewrite stopped at $(rows) of 100"; tail -1 "$R/rewrite.log"; exit 1; }
  [ "$(rows)" -ge 100 ] || sleep 30
done
echo "rewritten: $(rows)"
"$G/.venv/bin/python" -u "$P/run_retrieval.py" --src "$R/prod-src/src" --chunks ~/capstone-work/rq5/chunks-512-256-fixed-ocr.jsonl --documents "$P/documents.csv" --questions "$O" \
  --rq2 "$R/m/zalo-legal-e5small/s42" --rq3 "$R/m/kaggle-rq3/notebooks/ltrngnhn/zalo-rq3-test/output/versions/1/7_distill-seed42/best" --out "$R/real-rewrite" --device cuda --configs S0,G,D,E,F,C,B
