#!/usr/bin/env python3
"""Score a ranking file with exactly the RQ1 metrics. Shared by RQ2 (embedding) and RQ3 (reranker).

Input --run: JSONL, one row per question: {"query_id": "...", "ranked": ["corpus id", ...]} with at least 100 ids
(30 is enough if you only read the @5/@10/@30 metrics), best first. Optional "scores": {"corpus id": float} for the
top 5; without it no two documents are treated as tied.
--dataset-root: the 4 RQ1 files (test: artifacts/trunglam/rq1/tools/zalo.py; dev: eval/dev_data.py).
--reference: optional second ranking file (e.g. the RQ1 baseline) -> exact McNemar on full_evidence@5.
Writes a JSON summary to stdout (or --out). Metric code is imported from rq1/run.py so the numbers match RQ1.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "rq1"))
from run import METRICS, Z, load, mcnemar_p, query_metrics  # noqa: E402  (also puts trunglam/rq1 on sys.path)


def score(run_rows, data, qids):
    per_q = {}
    for q in qids:
        ranked = run_rows[q]["ranked"]
        scores = run_rows[q].get("scores") or {c: -i for i, c in enumerate(ranked[:5])}
        per_q[q] = query_metrics(ranked, scores, data["qrels"][q], data["evidence"][q])
    return per_q


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset-root", type=Path, required=True)
    ap.add_argument("--run", type=Path, required=True)
    ap.add_argument("--reference", type=Path)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()

    data = load(args.dataset_root)
    qids = [q["query_id"] for q in data["queries"]]
    n = len(qids)
    load_rows = lambda p: {r["query_id"]: r for r in (json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l)}
    runs = {"run": load_rows(args.run)}
    if args.reference:
        runs["reference"] = load_rows(args.reference)
    for name, rows in runs.items():
        missing = set(qids) - rows.keys()
        if missing:
            raise SystemExit(f"{name}: {len(missing)} questions have no ranking, e.g. {sorted(missing)[:3]}")
    per = {name: score(rows, data, qids) for name, rows in runs.items()}

    idx = np.random.default_rng(Z.SEED).integers(n, size=(Z.BOOTSTRAP_RESAMPLES, n))  # same resamples as RQ1
    result = {"n": n, "dataset_sha256": data["file_hashes"]}
    for name, pq in per.items():
        row = {"full_evidence_questions": int(sum(pq[q]["full_evidence@5"] for q in qids))}
        for k in METRICS:
            v = np.array([pq[q][k] for q in qids])
            row[k] = float(v.mean())
            row.setdefault("ci95", {})[k] = [float(x) for x in np.percentile(v[idx].mean(axis=1), [2.5, 97.5])]
        result[name] = row
    if args.reference:
        a = {q for q in qids if per["run"][q]["full_evidence@5"]}
        b = {q for q in qids if per["reference"][q]["full_evidence@5"]}
        result["mcnemar_vs_reference"] = {"run_only": len(a - b), "reference_only": len(b - a),
                                          "p_exact": mcnemar_p(len(a - b), len(b - a))}
    text = json.dumps(result, indent=1)
    if args.out:
        args.out.write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
