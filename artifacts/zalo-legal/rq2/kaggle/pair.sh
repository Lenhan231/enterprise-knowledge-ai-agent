#!/usr/bin/env bash
# Pair mode (README "Thay đổi sau khi chạy" 2026-12-13): one private Kaggle T4x2 kernel, two seeds of one cell in parallel,
# one GPU each, shared prep (data, BM25, base vectors, mining) and no smoke.
# Usage: [MODEL=bgem3] KAGGLE="uvx --quiet --with six kaggle" pair.sh <lr> <skip-top> <seedA> <seedB> <empty staging dir> [push]
# The kernel reads the latest version of the code dataset at push time: run make_code_dataset.sh ... version first.
set -euo pipefail
lr=$1; skip=$2; sa=$3; sb=$4; stage=$5; model=${MODEL:-aiteam}
slug="zalo-rq2-${model}-lr${lr}-skip${skip}-s${sa}s${sb}"
slug=${slug//./-}
mkdir -p "$stage"
cat > "$stage/kernel-metadata.json" <<JSON
{"id": "nguynhonggiahuy/$slug", "title": "$slug", "code_file": "kernel.py", "language": "python", "kernel_type": "script",
 "is_private": true, "enable_gpu": true, "enable_internet": true, "dataset_sources": ["nguynhonggiahuy/zalo-rq2-code"],
 "competition_sources": [], "kernel_sources": []}
JSON
sed "s|ARGS_HERE|--models $model --lr $lr --skip-top $skip --seeds $sa $sb|" "$(dirname "$0")/grid_kernel.py" > "$stage/kernel.py"
echo "nguynhonggiahuy/$slug"
if [ "${6:-}" = push ]; then
  ${KAGGLE:-kaggle} kernels push -p "$stage" --accelerator NvidiaTeslaT4
fi
