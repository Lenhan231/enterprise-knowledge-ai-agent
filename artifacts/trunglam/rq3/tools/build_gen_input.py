"""Context + corpus + RQ2 validation -> test.jsonl, test.metadata.jsonl, manifest.json (rq2 `generate --test-dir`)."""
import argparse
import json
from pathlib import Path

import config
from tools.build_context import data, jsonl


def chunk_text(chunk_id, chunk):
    """Production header lines (as rq2/tools/viquad.chunk_text) with the chunk number from the id (...-c04 -> 4)."""
    return (f"Tài liệu: {chunk['title']}\nMã tài liệu: không rõ\nĐoạn: {int(chunk_id.rsplit('-c', 1)[1])}\n"
            f"Độ tương đồng: {config.SIMILARITY}\nNội dung: {chunk['text']}")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python run.py gen-input", description=__doc__)
    ap.add_argument("--context", type=Path, required=True, help="rq3-context.jsonl")
    ap.add_argument("--corpus", type=Path, required=True, help="RQ1 dataset v7 corpus.jsonl")
    ap.add_argument("--validation-dir", type=Path, required=True, help="RQ2 clean package (validation*.jsonl)")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    context = data.read(a.context, config.CONTEXT_SHA256)
    corpus = {c["_id"]: c for c in data.read(a.corpus, config.CORPUS_SHA256)}
    questions = {r["id"]: r for r in data.read(a.validation_dir / "validation.jsonl", config.VALIDATION_SHA256)}
    labels = {m["id"]: m for m in data.read(a.validation_dir / "validation.metadata.jsonl", config.METADATA_SHA256)}
    rows, meta = [], []
    for c in context:
        q = questions[c["query_id"]]
        chunks = [{"chunk_id": t["chunk_id"], "text": chunk_text(t["chunk_id"], corpus[t["chunk_id"]])} for t in c["top5"]]
        rows.append({"id": q["id"], "question": q["question"], "context": chunks, "answer": q["answer"]})
        meta.append(labels[q["id"]])
    a.out.mkdir(parents=True, exist_ok=True)
    files = {}
    for name, body in (("test.jsonl", jsonl(rows)), ("test.metadata.jsonl", jsonl(meta))):
        (a.out / name).write_bytes(body)
        files[name] = data.sha(body)
    # Byte-for-byte the published manifest: the generation notebook pins its SHA-256.
    note = (f"RQ3 retrieved context (top-5 {config.METHOD.removesuffix('_top5')}, rank order), {config.RQ1_RUN}, "
            f"rq3-context sha {config.CONTEXT_SHA256}. Rows = the {len(rows)} answerable RQ2 validation rows (same id, "
            f"question, gold answer). Chunk text verbatim from corpus.jsonl sha {config.CORPUS_SHA256}. Độ tương đồng "
            f"is a fixed constant {config.SIMILARITY}, no per-query score in the frozen RQ1 output; same precedent as ViQuAD.")
    manifest = {"schema": "rq2-clean-v2", "split_counts": {"test.jsonl": len(rows)}, "files": files,
                "row_types": {"answerable": len(rows)}, "note": note,
                "source_sha256": {"rq2 validation.jsonl": config.VALIDATION_SHA256,
                                  "rq2 validation.metadata.jsonl": config.METADATA_SHA256}}
    body = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode()
    (a.out / "manifest.json").write_bytes(body)
    print(files, "manifest", data.sha(body))
