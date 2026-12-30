"""questions.csv + chunk file -> evidence.json: for each quote, every chunk of its document that holds the whole quote.
Matching ignores whitespace, the " | " the chunker puts between lines, and Unicode form. Same shape as ../rq5/evidence.json."""
import csv, json, os, re, unicodedata
D = os.path.dirname(os.path.abspath(__file__))
norm = lambda s: re.sub(r"[\s|]+", "", unicodedata.normalize("NFC", s))
chunks = [json.loads(l) for l in open(f"{D}/chunks-512-256-pdftotext.jsonl", encoding="utf-8")]
for c in chunks:
    c["n"] = norm(c["text"])
ev = {}
for r in csv.DictReader(open(f"{D}/questions.csv", encoding="utf-8")):
    docs, quotes = r["doc_ids"].split(";"), r["evidence_quote"].split(" || ")
    docs = docs * len(quotes) if len(docs) == 1 else docs
    ev[r["question_id"]] = [sorted(c["chunk_id"] for c in chunks if c["doc_id"] == d and norm(q) in c["n"]) for d, q in zip(docs, quotes)]
    assert all(ev[r["question_id"]]), (r["question_id"], "a quote is in no chunk")
assert len(ev) == 100
json.dump(ev, open(f"{D}/evidence.json", "w"), indent=0)
print("evidence.json:", sum(len(v) for v in ev.values()), "quotes,", sum(len(x) for v in ev.values() for x in v), "chunk links")
