#!/usr/bin/env bash
# One private Kaggle T4x2 kernel per grid cell (README "Thay đổi sau khi chạy"): MODEL (default aiteam), lr / skip-top / seed.
# Usage: [MODEL=bgem3] KAGGLE="uvx --quiet --with six kaggle" grid.sh <lr> <skip-top> <seed> <empty staging dir> [push]
# The kernel reads the latest version of the code dataset at push time: run make_code_dataset.sh ... version first.
set -euo pipefail
lr=$1; skip=$2; seed=$3; stage=$4; model=${MODEL:-aiteam}
slug="zalo-rq2-${model}-lr${lr}-skip${skip}-s${seed}"
slug=${slug//./-}
mkdir -p "$stage"
cat > "$stage/kernel-metadata.json" <<JSON
{"id": "nguynhonggiahuy/$slug", "title": "$slug", "code_file": "kernel.py", "language": "python", "kernel_type": "script",
 "is_private": true, "enable_gpu": true, "enable_internet": true, "dataset_sources": ["nguynhonggiahuy/zalo-rq2-code"],
 "competition_sources": [], "kernel_sources": []}
JSON
sed "s|ARGS_HERE|--models $model --lr $lr --skip-top $skip --seed $seed|" "$(dirname "$0")/grid_kernel.py" > "$stage/kernel.py"
echo "nguynhonggiahuy/$slug"
if [ "${5:-}" = push ]; then
  ${KAGGLE:-kaggle} kernels push -p "$stage" --accelerator NvidiaTeslaT4
fi
