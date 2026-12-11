#!/usr/bin/env bash
# Pack the code RQ2 needs into a private Kaggle dataset (nguynhonggiahuy/zalo-rq2-code). Code only, no data.
# Usage: [KAGGLE="uvx --quiet --with six kaggle"] make_code_dataset.sh <repo root> <empty staging dir> [create|version]
set -euo pipefail
repo=$1; stage=$2; mode=${3:-create}
mkdir -p "$stage/pkg"
cd "$repo"
git ls-files -co --exclude-standard artifacts/trunglam/rq1/config.py artifacts/trunglam/rq1/methods artifacts/trunglam/rq1/tools \
    artifacts/trunglam/rq1/evaluation artifacts/zalo-legal src/core/retrieval \
  | grep -v -e '/notebook/' -e '\.ipynb$' | python3 -c 'import sys, zipfile; z = zipfile.ZipFile(sys.argv[1], "w", zipfile.ZIP_DEFLATED); [z.write(p.strip(), p.strip()) for p in sys.stdin]; z.close()' "$stage/pkg/zalo-rq2-code.zip"
cat > "$stage/pkg/dataset-metadata.json" <<JSON
{"title": "zalo-rq2-code", "id": "nguynhonggiahuy/zalo-rq2-code", "licenses": [{"name": "other"}]}
JSON
if [ "$mode" = create ]; then
  ${KAGGLE:-kaggle} datasets create -p "$stage/pkg"            # private unless --public
else
  ${KAGGLE:-kaggle} datasets version -p "$stage/pkg" -m "rq2 code $(git rev-parse --short HEAD)"
fi
