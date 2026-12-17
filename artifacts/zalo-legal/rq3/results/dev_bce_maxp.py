"""Compare RQ3 dev MaxP rankings by seed and bootstrap shared-gold clusters."""
import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "rq2"))
from robust_test import clusters, score

root = Path(sys.argv[1])
gold = defaultdict(set)
for row in map(json.loads, (root / "train.jsonl").read_text().splitlines()):
    if row["score"] > 0:
        gold[row["query-id"]].add(row["corpus-id"])

runs = {}
for path in sorted(root.glob("dev-*-maxp.jsonl")):
    rows = list(map(json.loads, path.read_text().splitlines()))
    run = {r["query_id"]: r for r in rows}
    pool = {q: set(r["ranked"][:30]) for q, r in run.items()}
    assert len(run) == len(rows) == 240 and all(len(p) == 30 for p in pool.values())
    if not runs:
        reference = pool
        ids = sorted(run)
        assert run.keys() <= gold.keys()
        data = {"qrels": gold, "evidence": {q: [gold[q]] for q in ids}}
    assert reference == pool, path
    per = score(run, data, ids)
    runs[path.stem] = np.array([per[q]["ndcg@10"] for q in ids])


def compare(base, variant, subset):
    mask = np.array([q in subset for q in ids])
    idx, n = clusters([q for q in ids if q in subset], gold)
    print(variant, "minus", base, mask.sum(), "questions,", n, "clusters")
    deltas = []
    for seed in (42, 43, 44):
        key = f"dev-{base}-seed{seed}-maxp"
        a = runs[key][mask]
        b = runs[f"dev-{variant}-seed{seed}-maxp"][mask]
        deltas.append(b - a)
        print(seed, "base", a.mean(), "variant", b.mean(), "delta", (b-a).mean())
    draws = np.random.default_rng(42).integers(n, size=(10000, n))
    den = np.bincount(idx)[draws].sum(axis=1)
    delta = np.mean(deltas, axis=0)
    diff = np.bincount(idx, weights=delta)[draws].sum(axis=1) / den
    print(len(deltas), "seeds", delta.mean(), "CI95", np.percentile(diff, [2.5, 97.5]))


kd = "distill-lr3e-05-skip2"
compare("bce-lr2e-05-skip0", kd, ids)
compare("bce-lr3e-05-skip2", kd, ids)
if (root / "dev-long-ids.json").exists():
    long_ids = set(json.loads((root / "dev-long-ids.json").read_text()))
    assert long_ids and long_ids < set(ids)
    for subset in (ids, long_ids, set(ids) - long_ids):
        compare(kd, "teachermaxp-lr3e-05-skip2", subset)
