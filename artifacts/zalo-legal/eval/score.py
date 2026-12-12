#!/usr/bin/env python3
"""Score a ranking file with exactly the RQ1 metrics. Shared by RQ2 (embedding) and RQ3 (reranker).

Input --run: JSONL, one row per question: {"query_id": "...", "ranked": ["corpus id", ...]} with at least 100 ids
(30 is enough if you only read the @5/@10/@30 metrics), best first. Optional "scores": {"corpus id": float} for the
top 5; without it no two documents are treated as tied.
--dataset-root: the 4 RQ1 files (test: artifacts/trunglam/rq1/tools/zalo.py; dev: eval/dev_data.py).
--reference: optional second ranking file (e.g. the RQ1 baseline) -> exact McNemar on full_evidence@5 and hit@1,
and the nDCG@10 difference with a paired bootstrap CI95 and a paired sign-flip permutation p (10000, seed 42).
Writes a JSON summary to stdout (or --out). Metric code is imported from rq1/run.py so the numbers match RQ1;\n"pytrec_eval" repeats the standard metrics (nDCG@10, MAP@10, Recall@10, P@10, MRR@10, Acc@1/3/5/10) with the\nlibrary BEIR and MTEB use, as a cross-check and for comparison with published numbers.
--collapse-duplicates: articles with identical text count as one (labels and rankings mapped to one id; ../dups.py).
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "rq1"))
from run import METRICS, Z, load, mcnemar_p, query_metrics  # noqa: E402  (also puts trunglam/rq1 on sys.path)
sys.path.insert(0, str(HERE.parent))
from dups import canonical, collapse  # noqa: E402


def score(run_rows, data, qids):
    per_q = {}
    for q in qids:
        ranked = run_rows[q]["ranked"]
        scores = run_rows[q].get("scores") or {c: -i for i, c in enumerate(ranked[:5])}
        per_q[q] = query_metrics(ranked, scores, data["qrels"][q], data["evidence"][q])
    return per_q


STANDARD = {"ndcg_cut.10", "map_cut.10", "recall.10", "P.10", "success.1,3,5,10"}


def standard(run_rows, data, qids):
    """The same rankings scored by pytrec_eval (the library BEIR and MTEB use). MRR@10 = recip_rank on the top 10,
    as MTEB computes it. Means over all questions; nDCG@10 and MRR@10 should equal ours (no ties assumed)."""
    import pytrec_eval

    qrels = {q: {d: 1 for d in data["qrels"][q]} for q in qids}
    run = lambda k: {q: {d: float(-i) for i, d in enumerate(run_rows[q]["ranked"][:k])} for q in qids}
    per = pytrec_eval.RelevanceEvaluator(qrels, STANDARD).evaluate(run(100))
    mrr = pytrec_eval.RelevanceEvaluator(qrels, {"recip_rank"}).evaluate(run(10))
    keys = sorted(next(iter(per.values())))
    out = {k: float(np.mean([per[q][k] for q in qids])) for k in keys}
    out["mrr_10"] = float(np.mean([mrr[q]["recip_rank"] for q in qids]))
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset-root", type=Path, required=True)
    ap.add_argument("--run", type=Path, required=True)
    ap.add_argument("--reference", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--collapse-duplicates", action="store_true", help="identical-text articles count as one (../dups.py)")
    args = ap.parse_args()

    data = load(args.dataset_root)
    qids = [q["query_id"] for q in data["queries"]]
    n = len(qids)
    load_rows = lambda p: {r["query_id"]: r for r in (json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l)}
    runs = {"run": load_rows(args.run)}
    if args.reference:
        runs["reference"] = load_rows(args.reference)
    if args.collapse_duplicates:
        canon = canonical(data["docs"])
        data["qrels"] = {q: {canon[d] for d in s} for q, s in data["qrels"].items()}
        data["evidence"] = {q: [{canon[d] for d in b} for b in bs] for q, bs in data["evidence"].items()}
        for rows in runs.values():
            for r in rows.values():
                sc = {}
                for c, v in (r.get("scores") or {}).items():
                    sc.setdefault(canon[c], v)
                r["ranked"] = collapse(r["ranked"], canon)
                if r.get("scores"):
                    r["scores"] = sc
    for name, rows in runs.items():
        missing = set(qids) - rows.keys()
        if missing:
            raise SystemExit(f"{name}: {len(missing)} questions have no ranking, e.g. {sorted(missing)[:3]}")
    per = {name: score(rows, data, qids) for name, rows in runs.items()}
    std = {name: standard(rows, data, qids) for name, rows in runs.items()}

    idx = np.random.default_rng(Z.SEED).integers(n, size=(Z.BOOTSTRAP_RESAMPLES, n))  # same resamples as RQ1
    result = {"n": n, "dataset_sha256": data["file_hashes"], "collapse_duplicates": args.collapse_duplicates}
    for name, pq in per.items():
        row = {"full_evidence_questions": int(sum(pq[q]["full_evidence@5"] for q in qids))}
        for k in METRICS:
            v = np.array([pq[q][k] for q in qids])
            row[k] = float(v.mean())
            row.setdefault("ci95", {})[k] = [float(x) for x in np.percentile(v[idx].mean(axis=1), [2.5, 97.5])]
        row["pytrec_eval"] = std[name]
        result[name] = row
    if args.reference:
        a = {q for q in qids if per["run"][q]["full_evidence@5"]}
        b = {q for q in qids if per["reference"][q]["full_evidence@5"]}
        result["mcnemar_vs_reference"] = {"run_only": len(a - b), "reference_only": len(b - a),
                                          "p_exact": mcnemar_p(len(a - b), len(b - a))}
        a1 = {q for q in qids if per["run"][q]["hit@1"]}
        b1 = {q for q in qids if per["reference"][q]["hit@1"]}
        result["mcnemar_hit1_vs_reference"] = {"run_only": len(a1 - b1), "reference_only": len(b1 - a1),
                                               "p_exact": mcnemar_p(len(a1 - b1), len(b1 - a1))}
        # RQ3 primary metric: nDCG@10 difference, paired bootstrap CI (same resamples) + paired sign-flip permutation p
        d = np.array([per["run"][q]["ndcg@10"] - per["reference"][q]["ndcg@10"] for q in qids])
        flips = np.random.default_rng(Z.SEED).choice([-1.0, 1.0], size=(10000, n))
        result["ndcg10_diff_vs_reference"] = {
            "mean": float(d.mean()), "ci95": [float(x) for x in np.percentile(d[idx].mean(axis=1), [2.5, 97.5])],
            "ci90": [float(x) for x in np.percentile(d[idx].mean(axis=1), [5, 95])],  # TOST at 0.05 (rq3/README)
            "p_permutation": float((np.abs((flips * d).mean(axis=1)) >= abs(d.mean()) - 1e-12).mean())}
    text = json.dumps(result, indent=1)
    if args.out:
        args.out.write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
