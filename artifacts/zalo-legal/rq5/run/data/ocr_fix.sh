#!/usr/bin/env bash
# CPU parser is up and warm: read every file that has at least one OCR page, one at a time so times stay valid.
set -euo pipefail
cd "$(dirname "$0")"; D=docker.exe; rm -f stop stats.csv gpu.csv
./sample.sh 2>sample.err &
trap 'touch stop' EXIT
$D exec -e RQ5_OUT=/rq5/results.ocr-fix.jsonl rq5-backend python /rq5/drive.py D015 D016 D017 D029 D033 D034 D038 D039 D041 D043 D069 D070 D071 D089 D093 D097 D085 D072 D076 D077 D078 D087
echo "orientation failures: $($D logs rq5-docproc 2>&1 | grep -c 'orientation inference failed' || true)"
echo "OCR FIX DONE"
