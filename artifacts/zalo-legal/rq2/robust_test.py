#!/usr/bin/env python3
"""Robustness of the RQ2 test comparisons (post-hoc, 2026-12-16; frozen rankings, no model run).
Per-question nDCG@10 from eval/score.py (same metric code as every RQ2 number), then for each comparison:
  - question bootstrap CI95 (as score.py) and cluster bootstrap CI95: questions linked by any shared gold article,
    transitively, resampled as whole clusters (10,000 draws, seed 42; ratio estimator), as rq3/results/cluster_sensitivity.py
  - mean difference without the largest cluster, and without every question whose gold is in Decree 100/2019/nđ-cp
    (+ its CI95 by question bootstrap on the remaining questions).

  python robust_test.py --dataset-root TEST --pairs pairs.json --out DIR
pairs.json: [{"family": "1", "seed": 42, "a": "name", "a_run": "path", "b": "name", "b_run": "path"}, ...]
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "eval"))
from score import load, score  # noqa: E402

DECREE = "100/2019/nđ-cp"


def clusters(qids, gold):
    groups = []  # (questions, articles), merged while any article is shared
    for q in qids:
        members, arts = {q}, set(gold[q])
        for g in groups[:]:
            if arts & g[1]:
                members |= g[0]
                arts |= g[1]
                groups.remove(g)
        groups.append((members, arts))
    cid = {q: i for i, (m, _) in enumerate(groups) for q in m}
    return np.array([cid[q] for q in qids]), len(groups)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset-root", type=Path, required=True)
    ap.add_argument("--pairs", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    data = load(a.dataset_root)
    qids = [q["query_id"] for q in data["queries"]]
    gold = {q: set(data["qrels"][q]) for q in qids}
    idx, n_cl = clusters(qids, gold)
    sizes = np.bincount(idx)
    rng = np.random.default_rng(42)
    draws = rng.integers(n_cl, size=(10000, n_cl))
    den = sizes[draws].sum(axis=1)
    qdraw = np.random.default_rng(42).integers(len(qids), size=(10000, len(qids)))
    keep = np.array([all(d.split("+", 1)[0] != DECREE for d in gold[q]) for q in qids])
    kdraw = np.random.default_rng(42).integers(keep.sum(), size=(10000, keep.sum()))
    rows = lambda p: {r["query_id"]: r for r in map(json.loads, Path(p).read_text(encoding="utf-8").splitlines())}
    cache = {}

    def ndcg(path):
        if path not in cache:
            per = score(rows(path), data, qids)
            cache[path] = np.array([per[q]["ndcg@10"] for q in qids])
        return cache[path]

    ci = lambda x: [round(float(v), 4) for v in np.percentile(x, [2.5, 97.5])]
    out = {"n": len(qids), "clusters": n_cl, "largest_cluster": int(sizes.max()), "decree_100_questions": int((~keep).sum()),
           "rows": []}
    for p in json.loads(a.pairs.read_text(encoding="utf-8")):
        d = ndcg(p["a_run"]) - ndcg(p["b_run"])
        sums = np.bincount(idx, weights=d, minlength=n_cl)
        dk = d[keep]
        out["rows"].append({**{k: p[k] for k in ("family", "seed", "a", "b")},
                            "diff": round(float(d.mean()), 4), "ci95_question": ci(d[qdraw].mean(axis=1)),
                            "ci95_cluster": ci(sums[draws].sum(axis=1) / den),
                            "diff_without_largest_cluster": round(float(d[idx != sizes.argmax()].mean()), 4),
                            "diff_without_decree_100": round(float(dk.mean()), 4),
                            "ci95_without_decree_100": ci(dk[kdraw].mean(axis=1))})
    a.out.mkdir(parents=True, exist_ok=True)
    (a.out / "robust_test.json").write_text(json.dumps(out, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    lines = [f"n {out['n']}, clusters {n_cl}, largest {out['largest_cluster']}, Decree 100 questions {out['decree_100_questions']}", "",
             "| Họ | Seed | A − B | Hiệu | CI95 câu | CI95 cụm | Bỏ cụm lớn nhất | Bỏ NĐ 100 [CI95] |", "|---" * 8 + "|"]
    for r in out["rows"]:
        lines.append(f"| {r['family']} | {r['seed']} | {r['a']} − {r['b']} | {r['diff']:+.4f} | {r['ci95_question']} | "
                     f"{r['ci95_cluster']} | {r['diff_without_largest_cluster']:+.4f} | {r['diff_without_decree_100']:+.4f} "
                     f"{r['ci95_without_decree_100']} |")
    (a.out / "robust_test.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
