#!/usr/bin/env bash
# The one locked RQ2 test run (README "Dự đoán (ghi trước khi mở test)"): private Kaggle GPU kernel zalo-rq2-test.
# Usage: KAGGLE="uvx --quiet --with six kaggle" test.sh <empty staging dir> [push [NvidiaTeslaT4|NvidiaTeslaP100]]
# The kernel reads the latest version of the code dataset at push time: run make_code_dataset.sh ... version first.
set -euo pipefail
stage=$1; slug=zalo-rq2-test
mkdir -p "$stage"
cat > "$stage/kernel-metadata.json" <<JSON
{"id": "nguynhonggiahuy/$slug", "title": "$slug", "code_file": "kernel.py", "language": "python", "kernel_type": "script",
 "is_private": true, "enable_gpu": true, "enable_internet": true, "dataset_sources": ["nguynhonggiahuy/zalo-rq2-code"],
 "competition_sources": [],
 "kernel_sources": ["nguynhonggiahuy/zalo-rq2-aiteam-lr1e-5-skip0-s42", "nguynhonggiahuy/zalo-rq2-aiteam-lr1e-5-skip0-s43s44",
                    "nguynhonggiahuy/zalo-rq2-bgem3-lr2e-5-skip0-s42", "nguynhonggiahuy/zalo-rq2-bgem3-lr2e-5-skip0-s43s44"]}
JSON
cp "$(dirname "$0")/test_kernel.py" "$stage/kernel.py"
echo "nguynhonggiahuy/$slug"
if [ "${2:-}" = push ]; then
  ${KAGGLE:-kaggle} kernels push -p "$stage" --accelerator "${3:-NvidiaTeslaT4}"
fi
