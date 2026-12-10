#!/usr/bin/env python3
"""Sensitivity analysis of the frozen RQ1 result: does the method ranking survive removing doubtful questions
or counting exact-duplicate chunks as correct? Reads the frozen predictions; changes nothing in RQ1."""
from __future__ import annotations

import argparse
import itertools
import json
from collections import defaultdict
from math import comb
from pathlib import Path

METHODS = ["bm25", "tfidf", "dense", "hybrid_bm25_dense_rrf", "hybrid_bm25_tfidf_dense_rrf",
           "tfidf_top20_mminilm_rerank_top5", "hybrid_bm25_dense_rrf30_mminilm_rerank_top5"]
SELECTED = METHODS[-1]


def read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line]


def mcnemar_exact(a_only: int, b_only: int) -> float:
    n = a_only + b_only
    if n == 0:
        return 1.0
    k = min(a_only, b_only)
    return min(1.0, 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset-root", type=Path, required=True)
    ap.add_argument("--predictions", type=Path, required=True)
    ap.add_argument("--exclusions", type=Path, default=Path(__file__).with_name("sensitivity_exclusions.json"))
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    corpus = read_jsonl(args.dataset_root / "corpus.jsonl")
    bundles = {r["query_id"]: [set(s) for s in r["sufficient_evidence_sets"]] for r in read_jsonl(args.dataset_root / "evidence_bundles.jsonl")}
    by_text = defaultdict(list)
    for c in corpus:
        by_text[c["text"].strip()].append(c["_id"])
    twins = {i: g for g in by_text.values() if len(g) > 1 for i in g}

    def dup_bundles(sets):
        out = []
        for s in sets:
            out += [set(p) for p in itertools.product(*[twins.get(c, [c]) for c in sorted(s)])]
        return out

    # a question is affected when an answer chunk has an identical twin that is not itself labelled for that question
    affected = sorted(q for q, sets in bundles.items()
                      if any(t not in set().union(*sets) for c in set().union(*sets) for t in twins.get(c, [])))
    pred = defaultdict(dict)
    for r in read_jsonl(args.predictions):
        pred[r["method"]][r["query_id"]] = r
    qids = sorted(bundles)
    exc = json.loads(args.exclusions.read_text(encoding="utf-8"))
    base = {m: {q: bool(pred[m][q]["metrics"]["full_evidence@5"]) for q in qids} for m in METHODS}
    dupaware = {m: {q: any(b <= set(pred[m][q]["top5_chunk_ids"]) for b in dup_bundles(bundles[q])) for q in qids} for m in METHODS}
    drop = {"all 399 (frozen result)": set(), "duplicate-aware scoring (same 399)": None,
            "without 22 questions an automated reviewer rejected": set(exc["gemini_rejected"]),
            "without questions flagged by any of 3 raters": set(exc["flagged_by_any"]),
            f"without {len(affected)} duplicate-affected questions": set(affected),
            "without all of the above": set(exc["gemini_rejected"]) | set(exc["flagged_by_any"]) | set(affected)}
    result = {"duplicate_affected_questions": len(affected), "p_value_note": "exact two-sided McNemar, NOT adjusted for multiple comparisons (the frozen README reports Holm-adjusted values)", "scenarios": []}
    for name, removed in drop.items():
        table = dupaware if removed is None else base
        keep = qids if removed is None else [q for q in qids if q not in removed]
        counts = {m: sum(table[m][q] for q in keep) for m in METHODS}
        order = sorted(METHODS, key=lambda m: (-counts[m], METHODS.index(m)))
        def p(other):
            a = sum(table[SELECTED][q] and not table[other][q] for q in keep)
            b = sum(table[other][q] and not table[SELECTED][q] for q in keep)
            return {"selected_only": a, "other_only": b, "p": round(mcnemar_exact(a, b), 4)}
        result["scenarios"].append({"scenario": name, "n": len(keep), "counts": counts, "rank_order": order,
                                    "selected_rank": order.index(SELECTED) + 1,
                                    "vs_bm25": p("bm25"), "vs_tfidf": p("tfidf"),
                                    "vs_tfidf_rerank": p("tfidf_top20_mminilm_rerank_top5")})
    print(json.dumps(result, ensure_ascii=False, indent=1))
    if args.out:
        args.out.write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
