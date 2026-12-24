"""run/qc.json (made by qc.py) + the chunk file -> evidence.json: for each quote, the chunks that hold it. Run from the folder with questions.csv."""
import csv, json, re
C = {k["chunk_id"]: k for k in map(json.loads, open("chunks-512-256-fixed-ocr.jsonl", encoding="utf-8"))}
kind = {r["question_id"]: r["type"] for r in csv.DictReader(open("questions.csv", encoding="utf-8"))}
ev = {}
for o in json.load(open("run/qc.json", encoding="utf-8")):
    if kind[o["question_id"]] not in ("none", "forbidden"): ev.setdefault(o["question_id"], []).append(sorted(o["chunks"]))
# OCR damaged these scans, so the chunks were found by eye and pinned by a phrase they still hold
find = lambda doc, pattern: [i for i, k in C.items() if k["doc_id"] == doc and re.search(pattern, k["text"])]
ev["Q070"] = [find("D071", "thuộc quyền sở hữu của mình: - Tờ khai")]
ev["Q072"] = [find("D069", "Công an tỉnh.{0,20}ực hiện quy trình này"), find("D070", "Công an cấp xã tổ chức")]
assert len(ev) == 85 and all(q and set(q) <= C.keys() for quotes in ev.values() for q in quotes)
json.dump(ev, open("evidence.json", "w"), indent=0)
