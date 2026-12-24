"""Stitch each document's chunks back into one text (overlap removed) for question writing."""
import json,os,psycopg
r=[json.loads(l) for l in open('/rq5/results.jsonl')]
db=psycopg.connect(os.environ['DATABASE_URL'])
for x in r:
    t=[c for c, in db.execute("select content from document_chunks where metadata->>'document_id'=%s order by chunk_index",(x['upload_id'],))]
    s=t[0] if t else ''
    for b in t[1:]:
        n=next((n for n in range(min(len(s),len(b)),0,-1) if s.endswith(b[:n])),0); s+=b[n:]
    print(json.dumps({'doc_id':x['doc_id'],'file':x['file_name'],'format':x['format'],'kind':x['kind'],'chunks':len(t),'text':s},ensure_ascii=False))
