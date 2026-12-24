#!/usr/bin/env python3
"""RQ5 part 1: the four quality measures of every run, next to its hardware measures.

  python score.py --questions questions.csv --evidence evidence.json --runs runs/ --out scores.json

A passage is relevant when it holds a reviewed evidence quote. With --labels labels.csv: when most of its raters gave 1
(three raters, or the one who labelled that question).
  nDCG@10    relevant passages near the top; the ideal ranking uses every relevant passage
  FE@5       the top 5 hold, for every evidence quote, a chunk that contains it (overlapping chunks: any one is enough)
  hit@1      the first passage is relevant
  recall@30  share of the relevant passages in the top 30; with --labels, passages below rank 10 may be unlabelled, counted as 0
Differences: paired bootstrap, 95% CI, questions about the same documents resampled together.
"""
import argparse
import csv
import json
import math
from pathlib import Path

import numpy as np

METRICS = ("ndcg@10", "fe@5", "hit@1", "recall@30")


def question_metrics(ranked, relevant, quotes):
    dcg = sum(1 / math.log2(i + 2) for i, c in enumerate(ranked[:10]) if c in relevant)
    ideal = sum(1 / math.log2(i + 2) for i in range(min(10, len(relevant))))
    return {"ndcg@10": dcg / ideal if ideal else 0.0,
            "fe@5": float(all(set(q) & set(ranked[:5]) for q in quotes)),
            "hit@1": float(ranked[0] in relevant) if ranked else 0.0,
            "recall@30": len(set(ranked[:30]) & relevant) / len(relevant) if relevant else 0.0}


def majority(rows):
    relevant = {}
    for r in rows:
        votes = [v for v in ((r[f"rater_{i}"] or "").strip() for i in (1, 2, 3)) if v]
        if not votes or set(votes) - {"0", "1"} or len(votes) == 2:
            raise SystemExit(f"{r['question_id']} {r['passage_id']}: needs one or three labels, each 0 or 1, found {votes}")
        relevant.setdefault(r["question_id"], set())
        if votes.count("1") * 2 > len(votes):
            relevant[r["question_id"]].add(r["passage_id"])
    return relevant


def from_evidence(evidence):
    return {qid: {c for quote in quotes for c in quote} for qid, quotes in evidence.items()}


def clusters(questions):
    """Questions that share a document, directly or through a third question, form one cluster."""
    parent = {}
    def root(x):
        while parent.setdefault(x, x) != x:
            x = parent[x]
        return x
    for q in questions:
        docs = q["doc_ids"].split(";")
        for d in docs[1:]:
            parent[root(d)] = root(docs[0])
    return [root(q["doc_ids"].split(";")[0]) for q in questions]


def bootstrap(values, groups, n=10000, seed=42):
    values, names = np.asarray(values, float), sorted(set(groups))
    index = np.array([names.index(g) for g in groups])
    total, size = np.bincount(index, values, len(names)), np.bincount(index, minlength=len(names))
    draw = np.random.default_rng(seed).integers(0, len(names), (n, len(names)))
    return [round(float(x), 4) for x in np.percentile(total[draw].sum(1) / size[draw].sum(1), [2.5, 97.5])]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("--questions", "--evidence", "--runs", "--out"):
        ap.add_argument(name, required=True)
    ap.add_argument("--labels", help="hand labels, in place of the evidence quotes")
    ap.add_argument("--reference", default="S0-cuda")
    ap.add_argument("--documents", help="documents.csv: also report text files and scans apart")
    ap.add_argument("--styles", help="question_styles.csv: also report chat spelling and standard spelling apart")
    args = ap.parse_args()
    questions = [q for q in csv.DictReader(open(args.questions, encoding="utf-8-sig")) if q["type"] not in ("none", "forbidden")]
    evidence, groups = json.load(open(args.evidence)), clusters(questions)
    rows = list(csv.DictReader(open(args.labels, encoding="utf-8-sig"))) if args.labels else []
    relevant = majority(rows) if args.labels else from_evidence(evidence)
    labelled = {(r["question_id"], r["passage_id"]) for r in rows}
    per, result = {}, {}
    for path in sorted([*Path(args.runs).glob("*-cuda.jsonl"), *Path(args.runs).glob("*-api.jsonl")]):
        run = {r["question_id"]: [c for c, _ in r["ranked"]] for r in map(json.loads, open(path, encoding="utf-8"))}
        missing = [(q["question_id"], c) for q in questions for c in run[q["question_id"]][:10] if (q["question_id"], c) not in labelled]
        if args.labels and missing:
            raise SystemExit(f"{path.stem}: {len(missing)} top-10 passages have no label, e.g. {missing[0]}")
        per[path.stem] = [question_metrics(run[q["question_id"]], relevant.get(q["question_id"], set()), evidence[q["question_id"]]) for q in questions]
    for name, rows in per.items():
        meta = json.loads((Path(args.runs) / f"{name}.meta.json").read_text())
        result[name] = {m: {"mean": round(float(np.mean([r[m] for r in rows])), 4), "ci95": bootstrap([r[m] for r in rows], groups)} for m in METRICS}
        if name != args.reference and args.reference in per:
            for m in METRICS:
                d = [a[m] - b[m] for a, b in zip(rows, per[args.reference])]
                result[name][m][f"minus_{args.reference}"] = {"mean": round(float(np.mean(d)), 4), "ci95": bootstrap(d, groups)}
        result[name]["hardware"] = {k: meta[k] for k in ("time", "pairs_per_question", "peak_gpu_mb_query", "params_m", "index", "machine")}
    subsets = {}
    if args.documents:
        kind = {d["doc_id"]: d["kind"] for d in csv.DictReader(open(args.documents, encoding="utf-8-sig"))}
        for q in questions:
            scanned = any(kind[d] != "text" for d in q["doc_ids"].split(";"))
            subsets.setdefault("scan or image" if scanned else "text file", []).append(q["question_id"])
    if args.styles:
        style = {r["question_id"]: r["style"] for r in csv.DictReader(open(args.styles, encoding="utf-8-sig"))}
        for q in questions:
            subsets.setdefault("standard" if style[q["question_id"]] == "std" else "chat spelling", []).append(q["question_id"])
    place = {q["question_id"]: i for i, q in enumerate(questions)}
    result["subsets"] = {label: {"questions": len(ids), **{n: {m: round(float(np.mean([rows[place[i]][m] for i in ids])), 4) for m in METRICS}
                                                           for n, rows in per.items()}} for label, ids in subsets.items()}
    result["questions_without_a_relevant_passage"] = [q["question_id"] for q in questions if not relevant.get(q["question_id"])]
    result["per_question"] = {n: {q["question_id"]: r for q, r in zip(questions, rows)} for n, rows in per.items()}
    Path(args.out).write_text(json.dumps(result, indent=1))
    print("| Run | nDCG@10 | FE@5 | hit@1 | recall@30 | median ms | p95 ms | pairs | GPU MB | index MB | encode s | M params |\n" + "|---" * 12 + "|")
    for n in per:
        r, h = result[n], result[n]["hardware"]
        print(f"| {n} | " + " | ".join(f"{r[m]['mean']:.3f}" for m in METRICS) + f" | {h['time']['total']['median_ms']} | {h['time']['total']['p95_ms']} | "
              f"{h['pairs_per_question']} | {h['peak_gpu_mb_query']} | {h['index']['index_fp16_mb']} | {h['index']['encode_s']} | {h['params_m']} |")

    for label, values in result["subsets"].items():
        print(f"{label} ({values['questions']} questions), nDCG@10: " + ", ".join(f"{n} {values[n]['ndcg@10']:.3f}" for n in per))


if __name__ == "__main__":
    main()
