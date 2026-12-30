#!/usr/bin/env python3
"""Cắt 100 file thành chunk bằng đúng hàm cắt của luồng upload trên main (build_embedding_chunks, fill=True:
cửa sổ 512 token gồm "passage: ", bước 256, đếm bằng tokenizer multilingual-e5-base đã ghim).

Khác RQ5: bước ĐỌC FILE không qua Docling/OCR của main mà dùng pdftotext (PDF) và LibreOffice (DOC/DOCX).
Mỗi trang là một khối; dòng trong trang được nối lại thành đoạn (xuống dòng giữa câu thì nối bằng dấu cách).

  git archive <main> src | tar -x -C prod-src
  python make_chunks.py --src prod-src/src --out chunks-512-256-pdftotext.jsonl
Cần: transformers, sentencepiece, poppler-utils (pdftotext), LibreOffice (soffice).
"""
import argparse, csv, json, os, re, subprocess, sys, tempfile, unicodedata

D = os.path.dirname(os.path.abspath(__file__))
NEW_LINE = re.compile(r"^(\s*[-+•*–]|\s*\d+(\.\d+)*[.)]\s|\s*[a-zđ][)]\s|\s*(Điều|Chương|Mục|Phần|Bước)\s+\w+|\s*[IVXLC]+\.\s)")


def pages(row, tmp):
    f = f"{D}/files/{row['file_name']}"
    if row["format"] == "pdf":
        return subprocess.run(["pdftotext", "-raw", f, "-"], capture_output=True, text=True, errors="ignore", check=True).stdout.split("\f")
    subprocess.run(["soffice", "--headless", "--convert-to", "txt:Text (encoded):UTF8", "--outdir", tmp, f], capture_output=True, timeout=180, check=True)
    return [open(f"{tmp}/{os.path.splitext(row['file_name'])[0]}.txt", encoding="utf-8", errors="ignore").read()]


def paragraphs(text):
    """Visual lines -> paragraphs: break after .:;!? or before a list marker / heading, else join with a space."""
    out = []
    for line in (l.strip() for l in unicodedata.normalize("NFC", text).splitlines()):
        if not line:
            continue
        if out and not re.search(r"[.:;!?]$", out[-1]) and not NEW_LINE.match(line):
            out[-1] += " " + line
        else:
            out.append(line)
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--src", required=True)
    ap.add_argument("--out", default=f"{D}/chunks-512-256-pdftotext.jsonl")
    args = ap.parse_args()
    sys.path.insert(0, args.src)
    os.environ.setdefault("DATABASE_URL", "")
    from core.embeddings.settings import E5_SMALL_LEGAL_MODEL
    from core.tokenization.embedding_chunker import build_embedding_chunks
    from core.tokenization.token_counter import TokenCounter
    tc = TokenCounter(E5_SMALL_LEGAL_MODEL)  # main counts with the pinned e5-base tokenizer (same XLM-R vocabulary)
    tmp, n = tempfile.mkdtemp(), 0
    with open(args.out, "w", encoding="utf-8") as out:
        for row in csv.DictReader(open(f"{D}/documents.csv", encoding="utf-8")):
            blocks = [{"text": paragraphs(t), "metadata": {"page_number": i + 1 if row["format"] == "pdf" else None}}
                      for i, t in enumerate(pages(row, tmp))]
            chunks = build_embedding_chunks(blocks, tc, 512 - 4, E5_SMALL_LEGAL_MODEL, fill=True)  # EmbeddingService: 512 - 4 for listed models
            for c in chunks:
                full = len(tc.tokenizer("passage: " + c["text"])["input_ids"])
                assert full <= 512, (row["doc_id"], c["metadata"]["chunk_index"], full)
                i = c["metadata"]["chunk_index"]
                out.write(json.dumps({"chunk_id": f"{row['doc_id']}-{i:03d}", "doc_id": row["doc_id"], "file_name": row["file_name"],
                                      "format": row["format"], "kind": row["kind"], "chunk_index": i, "tokens": c["metadata"]["token_count"],
                                      "tokens_with_prefix": full, "page": c["metadata"].get("page_number"), "section": None,
                                      "text": c["text"]}, ensure_ascii=False) + "\n")
                n += 1
    print(n, "chunks ->", args.out)


if __name__ == "__main__":
    main()
