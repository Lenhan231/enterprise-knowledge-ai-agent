#!/usr/bin/env python3
"""Sample the questions a configuration misses (full_evidence@5 = 0) for the hand reading of RQ1 (sub-question 1c).

  python artifacts/zalo-legal/rq1/failures.py --run-dir runs/<run_id> --dataset-root /tmp/zalo --config aiteam --out f.md

Writes, for each sampled miss: the question, its gold articles, the top 5 returned (text cut to --chars), whether each
gold article is in the top 30, and whether a returned article has the same text as a gold one (../dups.py).
Sample: --n misses at random with seed 42 (all of them if fewer).
"""
import argparse
import json
import random
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1] / "trunglam" / "rq1"))
sys.path.insert(0, str(HERE.parent))
from dups import canonical  # noqa: E402
from tools.data import load  # noqa: E402


def misses(pred_path, config):
    rows = (json.loads(l) for l in pred_path.read_text(encoding="utf-8").splitlines() if l)
    return sorted((r for r in rows if r["config"] == config and not r["metrics"]["full_evidence@5"]), key=lambda r: r["query_id"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--run-dir", type=Path, required=True)
    ap.add_argument("--dataset-root", type=Path, required=True)
    ap.add_argument("--config", required=True)
    ap.add_argument("--n", type=int, default=50)
    ap.add_argument("--chars", type=int, default=700)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    data = load(args.dataset_root)
    text = {d["_id"]: d["text"] for d in data["docs"]}
    qtext = {q["query_id"]: q["text"] for q in data["queries"]}
    canon = canonical(data["docs"])
    rows = misses(args.run_dir / "predictions.jsonl", args.config)
    sample = sorted(random.Random(42).sample(rows, min(args.n, len(rows))), key=lambda r: r["query_id"])
    cut = lambda s: s if len(s) <= args.chars else s[: args.chars] + " […]"
    out = [f"# {args.config}: {len(sample)} of {len(rows)} misses (seed 42)\n"]
    for i, r in enumerate(sample, 1):
        q, top = r["query_id"], r["top30"]
        gold = data["qrels"][q]
        gold_canon = {canon[g] for g in gold}
        out.append(f"## {i}. `{q}` (overlap {r['overlap']}, {r['bucket']})\n\n**Q:** {qtext[q]}\n")
        for g in sorted(gold):
            rank = top.index(g) + 1 if g in top else None
            out.append(f"- GOLD `{g}` (rank {rank or '>30'}): {cut(text[g])}")
        out.append("")
        for k, c in enumerate(top[:5], 1):
            same = " [SAME TEXT AS GOLD]" if c not in gold and canon[c] in gold_canon else ""
            out.append(f"{k}. `{c}`{same}: {cut(text[c])}")
        out.append("")
    args.out.write_text("\n".join(out) + "\n", encoding="utf-8")
    print(args.out, len(sample), "of", len(rows))


if __name__ == "__main__":
    main()
