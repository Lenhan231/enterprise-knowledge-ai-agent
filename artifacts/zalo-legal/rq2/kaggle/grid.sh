#!/usr/bin/env bash
# One private Kaggle T4x2 kernel per grid cell (README "Thay đổi sau khi chạy"): aiteam, given lr / skip-top / seed.
# Usage: KAGGLE="uvx --quiet --with six kaggle" grid.sh <lr> <skip-top> <seed> <empty staging dir> [push]
set -euo pipefail
lr=$1; skip=$2; seed=$3; stage=$4
slug="zalo-rq2-aiteam-lr${lr}-skip${skip}-s${seed}"
slug=${slug//./-}
mkdir -p "$stage"
cat > "$stage/kernel-metadata.json" <<JSON
{"id": "nguynhonggiahuy/$slug", "title": "$slug", "code_file": "kernel.py", "language": "python", "kernel_type": "script",
 "is_private": true, "enable_gpu": true, "enable_internet": true, "dataset_sources": ["nguynhonggiahuy/zalo-rq2-code"],
 "competition_sources": [], "kernel_sources": []}
JSON
sed "s|ARGS_HERE|--models aiteam --lr $lr --skip-top $skip --seed $seed|" "$(dirname "$0")/grid_kernel.py" > "$stage/kernel.py"
echo "nguynhonggiahuy/$slug"
if [ "${5:-}" = push ]; then
  ${KAGGLE:-kaggle} kernels push -p "$stage" --accelerator NvidiaTeslaT4
fi
