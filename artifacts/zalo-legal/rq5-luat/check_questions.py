"""Tự kiểm: mỗi evidence_quote trong questions.csv phải nằm nguyên văn trong đúng trang của file gốc.
So sánh sau khi bỏ khoảng trắng và chuẩn hóa Unicode NFC. Cần pdftotext (poppler) và LibreOffice (soffice) cho .doc/.docx.
Chạy: python3 check_questions.py"""
import csv, os, re, subprocess, tempfile, unicodedata, collections
D = os.path.dirname(os.path.abspath(__file__))
ns = lambda s: re.sub(r"\s+", "", unicodedata.normalize("NFC", s))
docs = {r["doc_id"]: r for r in csv.DictReader(open(f"{D}/documents.csv", encoding="utf-8"))}
cache, tmp = {}, tempfile.mkdtemp()
def pages(doc):
    if doc not in cache:
        r = docs[doc]; f = f"{D}/files/{r['file_name']}"
        if r["format"] == "pdf":
            cache[doc] = subprocess.run(["pdftotext", "-raw", f, "-"], capture_output=True, text=True, errors="ignore").stdout.split("\f")
        else:  # doc/docx: cả file tính là trang 1
            subprocess.run(["soffice", "--headless", "--convert-to", "txt:Text (encoded):UTF8", "--outdir", tmp, f], capture_output=True, timeout=180)
            cache[doc] = [open(f"{tmp}/{os.path.splitext(r['file_name'])[0]}.txt", encoding="utf-8", errors="ignore").read()]
    return cache[doc]
rows = list(csv.DictReader(open(f"{D}/questions.csv", encoding="utf-8")))
assert len(rows) == 100 and len({r["question_id"] for r in rows}) == 100
assert all(r["type"] in {"fact", "procedure", "table", "multi"} for r in rows), "không có none/forbidden"
use = collections.Counter(d for r in rows for d in r["doc_ids"].split(";"))
assert max(use.values()) <= 2, "mỗi tài liệu tối đa 2 câu"
missing = sorted(d for d in use if not os.path.exists(f"{D}/files/{docs[d]['file_name']}"))
for r in rows:
    ds, ps, qs = r["doc_ids"].split(";"), r["pages"].split(" || "), r["evidence_quote"].split(" || ")
    if len(ds) == 1: ds = ds * len(qs)
    assert len(ds) == len(ps) == len(qs), r["question_id"]
    for d, p, q in zip(ds, ps, qs):
        if d in missing: continue
        assert ns(q) in ns(pages(d)[int(p) - 1]), f"{r['question_id']}: trích dẫn không có ở {d} trang {p}"
styles = list(csv.DictReader(open(f"{D}/question_styles.csv", encoding="utf-8")))
assert [s["question_id"] for s in styles] == [r["question_id"] for r in rows]
assert all(bool(s["standard_spelling"]) == (s["style"] != "std") for s in styles)
print("OK: 100 câu, mọi trích dẫn khớp file gốc" + (f" (chưa kiểm {len(missing)} tài liệu chỉ để link, chạy lay_file.py trước)" if missing else ""))
roles = {d: set(r["roles"].split(";")) for d, r in docs.items()}
assert all(r["asker_role"] in roles[d] for r in rows for d in r["doc_ids"].split(";")), "người hỏi phải được xem tài liệu của câu (không có câu RBAC)"
