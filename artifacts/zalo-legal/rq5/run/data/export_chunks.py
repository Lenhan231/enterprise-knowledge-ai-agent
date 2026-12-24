"""Dump chunks from the isolated DB, join them to RQ5 ids, and check the 512/256 cut token by token."""
import collections, json, os, psycopg
from core.tokenization.token_counter import TokenCounter
SIZE, STRIDE = 512, 256
tc = TokenCounter(os.environ["EMBEDDING_MODEL"]); tok = tc.tokenizer
ids = lambda s: tok(s, add_special_tokens=False, verbose=False)["input_ids"]
special = tok.num_special_tokens_to_add(pair=False); prefix = len(ids("passage: ")); window = SIZE - special - prefix
runs = [json.loads(l) for l in open("/rq5/results.jsonl")]
db = psycopg.connect(os.environ["DATABASE_URL"])
out, checks = open("/rq5/chunks.jsonl", "w"), open("/rq5/checks.jsonl", "w")
for r in runs:
    if not r.get("upload_id"): continue
    rows = db.execute("select chunk_index,content,metadata,vector_dims(embedding) from document_chunks where metadata->>'document_id'=%s order by chunk_index", (r["upload_id"],)).fetchall()
    toks = [ids(c) for _, c, _, _ in rows]; bad = []
    for k, ((i, c, m, d), t) in enumerate(zip(rows, toks)):
        full = len(tok("passage: " + c)["input_ids"])
        out.write(json.dumps({"chunk_id": f"{r['doc_id']}-{i:03d}", "doc_id": r["doc_id"], "file_name": r["file_name"], "format": r["format"], "kind": r["kind"],
            "chunk_index": i, "tokens": len(t), "tokens_with_prefix": full, "page": m.get("page_number"), "section": m.get("section_title"), "text": c}, ensure_ascii=False) + "\n")
        if full > SIZE: bad.append(f"{i}: {full} tokens > {SIZE}")
        if d != 384: bad.append(f"{i}: dim {d}")
        if m.get("token_count") != len(t): bad.append(f"{i}: metadata token_count {m.get('token_count')} != {len(t)}")
        if len(rows) > 1 and len(t) < window - 8: bad.append(f"{i}: short window {len(t)}")
    overlaps = []
    for k in range(len(rows) - 1):  # longest suffix of k that is a prefix of k+1, in characters, then counted in tokens
        a, b = rows[k][1], rows[k + 1][1]
        n = next((n for n in range(min(len(a), len(b)), 0, -1) if a.endswith(b[:n])), 0)
        overlaps.append(len(ids(b[:n])) if n else 0)
        if n == 0: bad.append(f"{k}->{k+1}: gap or no overlap")
    checks.write(json.dumps({"doc_id": r["doc_id"], "chunks": len(rows), "window": window, "tokens": [len(t) for t in toks], "overlaps": overlaps, "bad": bad}) + "\n")
print("window", window, "special", special, "prefix", prefix)
