"""Upload RQ5 files one at a time through the real HTTP route; one JSON line per file. Resumable."""
import csv, json, os, sys, time, httpx
B = "http://localhost:8000"
OUT = os.environ.get("RQ5_OUT", "/rq5/results.jsonl")
rows = list(csv.DictReader(open("/rq5/documents.csv", encoding="utf-8")))
done = {json.loads(l)["doc_id"] for l in open(OUT)} if os.path.exists(OUT) else set()
want = set(sys.argv[1:])
def client():
    c = httpx.Client(base_url=B, timeout=1800)
    c.post("/api/auth/login", json={"username": os.environ["DEMO_ADMIN_USERNAME"], "password": os.environ["DEMO_ADMIN_PASSWORD"]}).raise_for_status()
    return c
for r in rows:
    if r["doc_id"] in done or (want and r["doc_id"] not in want): continue
    data = open("/rq5/files/" + r["file_name"], "rb").read()
    c = client()
    if True:
        t0, w0 = time.perf_counter(), time.time()
        try:
            x = c.post("/api/documents/upload", files={"file": (r["file_name"], data)}, data={
                "title": r["file_name"].rsplit(".", 1)[0], "document_type": r["topic"], "domain": r["topic"],
                "source_url": r["source_url"] if r["source_url"].startswith("https://") else "", "allowed_roles": r["roles"].split(";")})
            code, body = x.status_code, x.json()
            while code == 202 and body.get("processing_status") in ("processing", "uploaded", "queued"):
                time.sleep(0.5)
                body = c.get("/api/documents/pdf-jobs/" + body["document_id"]).raise_for_status().json()
        except Exception as e:
            code, body = 0, {"detail": repr(e)}
        rec = {**{k: r[k] for k in ("doc_id", "file_name", "format", "kind")}, "bytes": len(data), "http": code,
               "start": w0, "seconds": round(time.perf_counter() - t0, 2), **{k: v for k, v in body.items() if k != "storage_path"}}
        rec["upload_id"] = body.get("document_id")
    open(OUT, "a").write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(r["doc_id"], r["format"], r["kind"], code, body.get("processing_status") or str(body.get("detail"))[:200], rec["seconds"], body.get("indexed_chunk_count"), flush=True)
