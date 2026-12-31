"""parsed/<doc_id>.json (parse_upload.py) -> chunk, như _finish_document_upload của main: ChunkingProcessor rồi build_embedding_chunks.
Rồi ghép trích dẫn vào chunk: khớp từng từ như ../rq5/run/data/qc.py; trích dẫn không khớp nguyên văn thì in ra để xem tay.

  python chunk_upload.py --src SRC --parsed DIR --here rq5-luat --out chunks.jsonl --evidence evidence.json
"""
import argparse, collections, csv, difflib, json, os, re, sys, unicodedata

ap = argparse.ArgumentParser()
for a in ("src", "parsed", "here", "out", "evidence"):
    ap.add_argument(f"--{a}", required=True)
args = ap.parse_args()
sys.path.insert(0, args.src)
os.environ.setdefault("DATABASE_URL", "")
from core.chunking.processor import ChunkingProcessor
from core.embeddings.settings import E5_SMALL_LEGAL_MODEL
from core.tokenization.embedding_chunker import build_embedding_chunks
from core.tokenization.token_counter import TokenCounter

tc, rows = TokenCounter(E5_SMALL_LEGAL_MODEL), []
for d in csv.DictReader(open(f"{args.here}/documents.csv", encoding="utf-8")):
    p = json.load(open(f"{args.parsed}/{d['doc_id']}.json", encoding="utf-8"))
    chunks = build_embedding_chunks(ChunkingProcessor(p["config"]).process(p["parsed"])["chunks"], tc, 512 - 4, E5_SMALL_LEGAL_MODEL, fill=True)
    assert chunks, d["doc_id"]
    for i, c in enumerate(chunks):
        full = len(tc.tokenizer("passage: " + c["text"])["input_ids"])
        assert full <= 512, (d["doc_id"], i, full)
        rows.append({"chunk_id": f"{d['doc_id']}-{i:03d}", **{k: d[k] for k in ("doc_id", "file_name", "format", "kind")}, "chunk_index": i,
                     "tokens": c["metadata"]["token_count"], "tokens_with_prefix": full, "page": c["metadata"].get("page_number"),
                     "section": c["metadata"].get("section_title"), "text": c["text"]})
with open(args.out, "w", encoding="utf-8") as f:
    f.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)

words = lambda s: re.findall(r"\w+", unicodedata.normalize("NFC", s).lower())
by_doc = collections.defaultdict(list)
for r in rows:
    by_doc[r["doc_id"]].append((r["chunk_id"], words(r["text"]), r["text"]))
# Khớp gần đúng nhận nhầm dòng "Cấp lại thẻ" (cùng 07 ngày); xem tay: câu hỏi về cấp mới
# Q040: L046 (thông tư gốc của văn bản hợp nhất L045) có cùng dòng, bảng tách cột khác nên không khớp nguyên văn; xem tay
PIN = {"Q040": [["L045-010", "L046-000"]], "Q048": [["L057-000"]]}
# Tài liệu khác trong bộ có nguyên văn trích dẫn và cũng trả lời đúng câu hỏi (xem tay): chunk ở đó cũng là đúng
SAME = {"Q028": ["L032"], "Q029": ["L031"], "Q036": ["L043"], "Q037": ["L043"], "Q047": ["L036", "L092"]}
ev, fuzzy = {}, 0
for q in csv.DictReader(open(f"{args.here}/questions.csv", encoding="utf-8")):
    docs, quotes = q["doc_ids"].split(";"), q["evidence_quote"].split(" || ")
    ev[q["question_id"]] = []
    for doc, quote in zip(docs * len(quotes) if len(docs) == 1 else docs, quotes):
        w = words(quote); key = " " + " ".join(w) + " "
        hit = [i for i, t, _ in by_doc[doc] if key in " " + " ".join(t) + " "]
        if not hit:
            scores = [(sum(b.size for b in difflib.SequenceMatcher(None, w, t, autojunk=False).get_matching_blocks()) / len(w), i, x) for i, t, x in by_doc[doc]]
            best = max(s for s, _, _ in scores)
            hit = [i for s, i, _ in scores if s >= best - 1e-9]; fuzzy += 1
            print(f"\n{q['question_id']} {doc} {best:.2f} {hit}\n  Q: {quote[:400]}")
        same = [i for d in SAME.get(q["question_id"], []) for i, t, _ in by_doc[d] if key in " " + " ".join(t) + " "]
        assert bool(same) == (q["question_id"] in SAME), q["question_id"]
        ev[q["question_id"]].append(sorted(hit + same))
ev.update(PIN)
json.dump(ev, open(args.evidence, "w"), indent=0)
print(f"\n{len(rows)} chunk; {sum(map(len, ev.values()))} trích dẫn, {fuzzy} không khớp nguyên văn; {sum(len(x) for v in ev.values() for x in v)} cặp trích dẫn–chunk")
