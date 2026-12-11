#!/usr/bin/env python3
"""Shared train/dev split for RQ2 (embedding) and RQ3 (reranker). Deterministic: same pinned data, same output.

GreenNode already splits Zalo by article: no test gold article is a gold article of any train question. This keeps
that property for dev too, so dev mimics test:
  1. drop train questions whose id is also a test question (24) or whose text is a near-duplicate of a test question
     (word-set Jaccard >= 0.8);
  2. group the remaining train questions that share a gold article (connected components);
  3. shuffle the groups with seed 42 and put whole groups into dev until dev holds 10% of the questions.
Writes split.json: {"train": [...], "dev": [...], "dropped": {...}, "source": {...}}. Query ids only, no text.
"""
import json
import random
import re
import sys
from pathlib import Path

REPO, REVISION = "GreenNode/zalo-ai-legal-text-retrieval-vn", "12d76d4d04b94ceada970fcfbe7fec20bfa97389"
SEED, DEV_SHARE, NEAR_DUP = 42, 0.10, 0.8


def main(out: Path) -> None:
    from huggingface_hub import snapshot_download

    src = Path(snapshot_download(REPO, repo_type="dataset", revision=REVISION,
                                 allow_patterns=["queries.jsonl", "qrels/train.jsonl", "qrels/test.jsonl"]))
    rows = lambda name: [json.loads(line) for line in (src / name).read_text(encoding="utf-8").splitlines() if line]
    text = {r["_id"]: r["text"] for r in rows("queries.jsonl")}
    gold = {}
    for split in ("train", "test"):
        gold[split] = {}
        for r in rows(f"qrels/{split}.jsonl"):
            if r["score"] > 0:
                gold[split].setdefault(r["query-id"], set()).add(r["corpus-id"])
    words = lambda qid: set(re.findall(r"\w+", text[qid].casefold()))
    test_words = [words(q) for q in gold["test"]]
    same_id = sorted(set(gold["train"]) & set(gold["test"]))
    near = sorted(q for q in gold["train"] if q not in same_id and any(
        len(a & b) / len(a | b) >= NEAR_DUP for a in [words(q)] for b in test_words))
    keep = sorted(set(gold["train"]) - set(same_id) - set(near))

    parent = {q: q for q in keep}  # union-find over questions sharing a gold article
    find = lambda q: q if parent[q] == q else find(parent[q])
    owner = {}
    for q in keep:
        for art in gold["train"][q]:
            if art in owner:
                parent[find(q)] = find(owner[art])
            owner[art] = q
    groups = {}
    for q in keep:
        groups.setdefault(find(q), []).append(q)
    groups = sorted(groups.values(), key=lambda g: min(g))
    random.Random(SEED).shuffle(groups)
    dev = []
    for g in groups:
        if len(dev) >= DEV_SHARE * len(keep):
            break
        dev += g
    train = sorted(set(keep) - set(dev))
    assert not ({a for q in train for a in gold["train"][q]} & {a for q in dev for a in gold["train"][q]})
    out.write_text(json.dumps({
        "source": {"repo": REPO, "revision": REVISION, "seed": SEED, "dev_share": DEV_SHARE, "near_dup_jaccard": NEAR_DUP},
        "counts": {"train": len(train), "dev": len(dev), "dropped_same_id_as_test": len(same_id),
                   "dropped_near_dup_of_test": len(near)},
        "train": train, "dev": sorted(dev), "dropped": {"same_id_as_test": same_id, "near_dup_of_test": near}},
        indent=1) + "\n", encoding="utf-8")
    print(json.dumps(json.loads(out.read_text())["counts"]))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
