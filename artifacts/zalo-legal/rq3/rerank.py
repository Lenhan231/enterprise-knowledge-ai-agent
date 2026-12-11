#!/usr/bin/env python3
"""RQ3 step 3: rerank the top 30 of a pools file with a fine-tuned folder or a public code, write a ranking for eval/score.py.

  python rerank.py --model bgererank|<folder> --pools-file pools/pools-dev.jsonl --dataset-root /tmp/zalo-dev --out run.jsonl
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "rq1"))
from sentence_transformers import CrossEncoder  # noqa: E402

from run import Z, load, rerank, setup_inference  # noqa: E402


def load_ce(model, device):
    """Public code from Z.RERANKERS (pinned revision) or a local folder; fp16 on cuda, as in RQ1."""
    pin = Z.RERANKERS.get(model)
    ce = CrossEncoder(pin["name"], revision=pin["revision"], max_length=Z.RERANK_MAX_LENGTH, device=device) if pin \
        else CrossEncoder(model, max_length=Z.RERANK_MAX_LENGTH, device=device)
    ce.model.eval()
    if device == "cuda":
        ce.model.half()
    return ce


def rerank_pools(ce, pool_rows, data):
    """Top 30 of each pool reranked (methods/rerank.py), rest of the pool after them. Returns (rankings, scores)."""
    base = {r["query_id"]: r["ranked"] for r in pool_rows}
    queries = [q for q in data["queries"] if q["query_id"] in base]
    ranked, _, _, _, scores = rerank.rerank_candidates(base, data["docs"], queries, data["evidence"], ce, Z.CANDIDATE_K, include_scores=True)
    return ranked, scores


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--pools-file", type=Path, required=True)
    ap.add_argument("--dataset-root", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--device", choices=["auto", "cuda", "cpu"], default="auto")
    args = ap.parse_args()
    device = setup_inference(args.device)["device"]
    rows = [json.loads(l) for l in args.pools_file.read_text(encoding="utf-8").splitlines() if l]
    ranked, scores = rerank_pools(load_ce(args.model, device), rows, load(args.dataset_root))
    with args.out.open("w", encoding="utf-8") as f:
        for r in rows:
            q = r["query_id"]
            top5 = {c: scores[q][c] for c in ranked[q][:5]}
            f.write(json.dumps({"query_id": q, "ranked": ranked[q], "scores": top5}) + "\n")
    print("wrote", args.out, len(rows), "questions")


if __name__ == "__main__":
    main()
