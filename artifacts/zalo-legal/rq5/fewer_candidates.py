#!/usr/bin/env python3
"""RQ5: nDCG@10 when the reranker reads fewer than 30 candidates, computed from the saved rankings (no model runs).

  python fewer_candidates.py            # results/home/{C,D}-cuda.jsonl, writes results/home/fewer-candidates.json

The reranker scores each passage on its own, so reading only the first K passages of the search gives the saved order
restricted to those K. The remaining passages are left out. Differences: the bootstrap of score.py, by document.
"""
import csv
import json
from pathlib import Path

import numpy as np

from score import bootstrap, clusters, from_evidence, question_metrics

HERE = Path(__file__).resolve().parent


def main(runs=HERE / "results/home", names=("C-cuda", "D-cuda"), sizes=(20, 10)):
    questions = [q for q in csv.DictReader(open(HERE / "questions.csv", encoding="utf-8-sig")) if q["type"] not in ("none", "forbidden")]
    evidence, groups = json.load(open(HERE / "evidence.json")), clusters(questions)
    relevant, result = from_evidence(evidence), {}
    print("| Run | candidates | nDCG@10 | minus 30 candidates | 95% CI |\n|---|---|---|---|---|")
    for name in names:
        run = {r["question_id"]: r for r in map(json.loads, open(runs / f"{name}.jsonl", encoding="utf-8"))}

        def scores(k):
            out = []
            for q in questions:
                r = run[q["question_id"]]
                (pool,) = r["dense_pool"]  # one search per question: these runs do not split questions
                keep = {c for c, _ in pool[:k]}
                ranked = [c for c, _ in r["ranked"] if c in keep]
                out.append(question_metrics(ranked, relevant.get(q["question_id"], set()), evidence[q["question_id"]])["ndcg@10"])
            return np.array(out)

        full = scores(30)
        result[name] = {"30": round(float(full.mean()), 4)}
        print(f"| {name} | 30 | {full.mean():.3f} | | |")
        for k in sizes:
            d = scores(k) - full
            result[name][str(k)] = {"ndcg@10": round(float(full.mean() + d.mean()), 4), "minus_30": round(float(d.mean()), 4), "ci95": bootstrap(d, groups)}
            print(f"| {name} | {k} | {full.mean() + d.mean():.3f} | {d.mean():+.3f} | {result[name][str(k)]['ci95']} |")
    return result


if __name__ == "__main__":
    out = main()
    (HERE / "results/home/fewer-candidates.json").write_text(json.dumps(out, indent=1) + "\n")
