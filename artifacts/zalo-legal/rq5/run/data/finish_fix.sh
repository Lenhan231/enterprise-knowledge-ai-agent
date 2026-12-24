#!/usr/bin/env bash
# Merge: OCR files from the CPU run, the other files from the GPU run; then export and check again.
set -euo pipefail
cd "$(dirname "$0")"; D=docker.exe
mkdir -p final cpu-ocr; cp stats.csv gpu.csv cpu-ocr/
$D exec rq5-backend cat /rq5/results.ocr-fix.jsonl > cpu-ocr/results.jsonl
python3 - <<'P'
import json
o={json.loads(l)['doc_id']:l.strip() for l in open('cpu-ocr/results.jsonl')}; g=[l.strip() for l in open('gpu/results.jsonl')]
assert len(o)==22,len(o)
open('final/results.jsonl','w').write('\n'.join(o.get(json.loads(l)['doc_id'],l) for l in g)+'\n')
P
$D exec -i rq5-backend sh -c 'cp -n /rq5/results.jsonl /rq5/results.gpu-all.jsonl; cat > /rq5/results.jsonl' < final/results.jsonl
$D exec rq5-backend python /rq5/export_chunks.py | tail -n 5
$D exec rq5-backend python /rq5/dump.py > texts.jsonl
$D exec rq5-backend tar -C /rq5 -c chunks.jsonl checks.jsonl | tar -x -C final
python3 hw.py cpu-ocr
python3 - <<'P'
import json,collections
r=[json.loads(l) for l in open('final/results.jsonl')]; k=[json.loads(l) for l in open('final/chunks.jsonl')]; c=[json.loads(l) for l in open('final/checks.jsonl')]
print(len(r),'files',len(k),'chunks; not ready',[x['doc_id'] for x in r if x.get('processing_status')!='ready'],'| max with prefix',max(x['tokens_with_prefix'] for x in k),'| tokens',collections.Counter(x['tokens'] for x in k),'| bad',[(x['doc_id'],x['bad'][:2]) for x in c if x['bad']],'| missing',{x['doc_id'] for x in r}-{x['doc_id'] for x in c})
P
