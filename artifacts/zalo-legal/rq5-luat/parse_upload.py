"""RQ5-luật: đọc file bằng đúng bước parse của luồng upload trên main (bd9dde3f), không cần server và database.

Gọi process_pdf_job theo từng mảnh: native_text_pages -> _typed_batches (8 trang) -> DocumentProcessor (Docling,
PP-DocLayout-M, TableFormer, VietOCR cho trang scan) -> merge_checkpoints; DOC/DOCX gửi cả file.
Chỉ thay lời gọi HTTP /parse bằng gọi hàm trực tiếp.
Ra parsed/<doc_id>.json. Chạy: python parse_upload.py --src SRC --files DIR --documents CSV --out DIR --docs L001,L002
"""
import argparse, base64, csv, json, os, sys, time, traceback
from pathlib import Path

ap = argparse.ArgumentParser()
for a in ("src", "files", "documents", "out", "docs"):
    ap.add_argument(f"--{a}", required=True)
args = ap.parse_args()
sys.path.insert(0, args.src)
import fitz
import app.pdf_processing as pp
from document_processing.document_processor import DocumentProcessor

def post(url, path, body, timeout=None):  # như runtime.parse; đi qua JSON để giống HTTP
    r = DocumentProcessor(body["config"]).process(body["filename"], base64.b64decode(body["content"]), body["metadata"])
    r.pop("page_previews", None)
    return json.loads(json.dumps(r))
pp.post = post

CONFIG = {"parser_engine": "docling", "chunking_strategy": "article", "paddle_layout": False, "paddle_chart_recognition": False,
          "paddle_formula_recognition": False, "vision_captioning": False, "ocr_language": "vie+eng"}  # mặc định của main.upload
out = Path(args.out); out.mkdir(parents=True, exist_ok=True)
want = set(args.docs.split(","))
for r in csv.DictReader(open(args.documents, encoding="utf-8")):
    f = out / f"{r['doc_id']}.json"
    if r["doc_id"] not in want or f.exists():
        continue
    t, content = time.time(), (Path(args.files) / r["file_name"]).read_bytes()
    job = {"filename": r["file_name"], "parser_config": CONFIG, "document_metadata": {
        "document_id": r["doc_id"], "title": r["file_name"].rsplit(".", 1)[0], "document_type": r["topic"], "domain": r["topic"],
        "source_url": r["source_url"], "source_type": "user_upload", "allowed_roles": r["roles"].split(";")}}
    try:
        if r["format"] == "pdf":
            with fitz.open(stream=content, filetype="pdf") as source:
                n, native = source.page_count, pp.native_text_pages(source)
                parts = [{"first_page": a, "output": pp._parse_range(source, job, a, b, "", k)}
                         for a, b, k in pp._typed_batches(n, pp.PDF_BATCH_SIZE, native)]
            parsed, ocr = pp.merge_checkpoints(parts, n), n - len(native)
        else:
            parsed = post("", "/parse", {"filename": r["file_name"], "content": base64.b64encode(content).decode(), "metadata": job["document_metadata"], "config": CONFIG})
            n = ocr = None
        f.write_text(json.dumps({"parsed": parsed, "config": CONFIG}, ensure_ascii=False), encoding="utf-8")
        rec = {"ok": True, "pages": n, "ocr_pages": ocr, "elements": len(parsed["elements"]), "tables": len(parsed["tables"])}
    except Exception as e:
        traceback.print_exc()
        rec = {"ok": False, "error": repr(e)[:400]}
    rec = {"doc_id": r["doc_id"], **rec, "seconds": round(time.time() - t, 1)}
    with open(out / "log.jsonl", "a") as h:
        h.write(json.dumps(rec, ensure_ascii=False) + "\n")
    print(rec, flush=True)
