"""Load the four RQ1 data files and check that they agree with each other."""

from __future__ import annotations

import csv
import hashlib
import json
from collections import Counter
from pathlib import Path

from evaluation.metrics import query_strata

DATA_FILES = ("corpus.jsonl", "queries.jsonl", "qrels.tsv", "evidence_bundles.jsonl")


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]


def load(root: Path) -> dict:
    docs = read_jsonl(root / "corpus.jsonl")
    queries = read_jsonl(root / "queries.jsonl")
    with (root / "qrels.tsv").open(encoding="utf-8", newline="") as handle:
        qrel_rows = list(csv.DictReader(handle, delimiter="\t"))
    bundle_rows = read_jsonl(root / "evidence_bundles.jsonl")

    doc_ids = {row["_id"] for row in docs}
    query_by_id = {row["query_id"]: row for row in queries}
    if len(doc_ids) != len(docs) or len(query_by_id) != len(queries):
        raise ValueError("duplicate chunk or query ID")
    qrels: dict[str, set[str]] = {}
    for row in qrel_rows:
        if row["corpus_id"] not in doc_ids or int(row["score"]) <= 0 or row["corpus_id"] in qrels.get(row["query_id"], ()):
            raise ValueError("qrels contain an unknown, non-positive or duplicate link")
        qrels.setdefault(row["query_id"], set()).add(row["corpus_id"])
    evidence = {row["query_id"]: [set(bundle) for bundle in row["sufficient_evidence_sets"]] for row in bundle_rows}
    if len(evidence) != len(bundle_rows) or not (qrels.keys() == evidence.keys() == query_by_id.keys()):
        raise ValueError("queries, qrels and evidence bundles cover different query IDs")
    for qid, bundles in evidence.items():
        if not bundles or not all(bundles) or set.union(*bundles) != qrels[qid]:
            raise ValueError("evidence bundles differ from the qrels")
        if query_by_id[qid]["evidence_size"] != min(map(len, bundles)):
            raise ValueError("evidence_size differs from the smallest sufficient set")

    sources, sizes = query_strata(queries)
    counts = {"pages": len({row["metadata"]["source_page_id"] for row in docs}), "chunks": len(docs),
              "scored_questions": len(queries), "qrel_pairs": len(qrel_rows), "evidence_bundles": len(evidence),
              "source_sets": sources, "evidence_size_distribution": sizes,
              "qrels_by_source_set": dict(Counter(query_by_id[row["query_id"]]["source_set"] for row in qrel_rows))}
    return {"docs": docs, "queries": queries, "qrels": qrels, "evidence": evidence, "validation_counts": counts,
            "file_hashes": {name: sha256(root / name) for name in DATA_FILES}}
