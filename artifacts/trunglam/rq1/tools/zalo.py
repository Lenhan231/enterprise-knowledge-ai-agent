"""Download the public Zalo legal retrieval set and write it as the four RQ1 data files."""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO = "GreenNode/zalo-ai-legal-text-retrieval-vn"
REVISION = "12d76d4d04b94ceada970fcfbe7fec20bfa97389"
FILES = ("corpus.jsonl", "queries.jsonl", "qrels/test.jsonl")


def convert(source: Path, target: Path) -> None:
    corpus, queries, qrels = ([json.loads(line) for line in (source / name).read_text(encoding="utf-8").split("\n") if line]
                              for name in FILES)
    relevant: dict[str, list[str]] = {}
    for row in qrels:
        if row["score"] > 0:
            relevant.setdefault(row["query-id"], []).append(row["corpus-id"])
    text_of = {row["_id"]: row["text"] for row in queries}

    def write(name, rows):
        (target / name).write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")

    target.mkdir(parents=True, exist_ok=True)
    # BEIR convention: the article heading is part of the searchable text. "page" is the legal document.
    write("corpus.jsonl", ({"_id": row["_id"], "title": row["title"], "text": f"{row['title']} {row['text']}".strip(),
                            "metadata": {"source_page_id": row["_id"].split("+")[0]}} for row in corpus))
    # Every labelled article of a question is required, so each question has one AND bundle.
    write("queries.jsonl", ({"query_id": qid, "text": text_of[qid], "source_set": "zalo", "evidence_size": len(ids)}
                            for qid, ids in relevant.items()))
    write("evidence_bundles.jsonl", ({"query_id": qid, "sufficient_evidence_sets": [ids]} for qid, ids in relevant.items()))
    (target / "qrels.tsv").write_text("query_id\tcorpus_id\tscore\n" + "".join(
        f"{qid}\t{doc}\t1\n" for qid, ids in relevant.items() for doc in ids), encoding="utf-8")


if __name__ == "__main__":
    from huggingface_hub import snapshot_download

    source = snapshot_download(REPO, repo_type="dataset", revision=REVISION, allow_patterns=list(FILES))
    convert(Path(source), Path(sys.argv[1]))
