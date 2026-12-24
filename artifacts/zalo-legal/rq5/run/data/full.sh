#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"; D=docker.exe
until grep -q "build exit" "$1"; do sleep 3; done
grep -q "build exit 0" "$1" || { echo "BUILD FAILED"; exit 1; }
./gpu.sh
for i in $(seq 100); do $D logs rq5-docproc 2>&1 | grep "startup complete" >/dev/null && break; sleep 3; done
$D exec rq5-docproc python -c "import torch; assert torch.cuda.is_available(); print('cuda', torch.cuda.get_device_name(0))"
$D exec rq5-backend python /rq5/drive.py D005 D015 D016
$D logs rq5-docproc 2>&1 | grep -oE "Loaded VietOCR.*device=.*|RapidOCR line detection.*" | sort | uniq -c
$D logs rq5-docproc 2>&1 | grep "device=cuda" >/dev/null || { echo "OCR IS NOT ON CUDA"; exit 1; }
$D exec rq5-backend sh -c 'mv /rq5/results.jsonl /rq5/results.warmup-gpu.jsonl'
$D exec rq5-pg psql -U postgres -qc "truncate public.documents cascade" -c "truncate public.document_chunks"
rm -f stats.csv gpu.csv; ./sample.sh 2>sample.err & 
trap 'touch stop' EXIT
echo "FULL RUN"; $D exec rq5-backend python /rq5/drive.py
$D exec rq5-backend python /rq5/export_chunks.py
echo "ALL DONE"
