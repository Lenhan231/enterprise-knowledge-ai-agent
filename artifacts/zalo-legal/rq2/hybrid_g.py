#!/usr/bin/env python3
"""Post-hoc (added 2026-12-16, after the test was opened): student G (c) + BM25, fused by RQ1 RRF (k = 60).
No model is run: reads saved G rankings (top 100, MaxP 512) and the AITeamVN 512 run, computes RQ1 BM25 on the same
questions, fuses, scores with eval/score.py (raw and --collapse-duplicates) against each reference.
shortcut: dense list is the saved top 100, not the full ranking RQ1 fuses; a doc outside it gets BM25 credit only
(dense term <= 1/161). Re-run with full rankings only if a result sits near a decision boundary.

  python hybrid_g.py --dataset-root DEV_OR_TEST --run g_c_s42=run.jsonl ... --ref aiteam512=run.jsonl --out DIR
"""
import argparse
import json
import pickle
from pathlib import Path
from time import perf_counter

import common as C
from evaluate import score, write_run
from methods import fusion, lexical  # noqa: E402  (common put trunglam/rq1 on sys.path)


def read_run(path: Path, key="ranked") -> dict:
    return {r["query_id"]: r[key] for r in map(json.loads, path.read_text(encoding="utf-8").splitlines())}


def bm25_scores(data, cache: Path) -> dict[str, dict[str, float]]:
    """RQ1 BM25 scores of each question's top 100 (positive scores only)."""
    if cache.exists():
        return pickle.loads(cache.read_bytes())
    import methods.common as mc
    mc.TOP_K = 100  # RQ1 keeps scores of its top 5 only; same function, longer score list
    _, top, _ = lexical.bm25_rank(data["docs"], data["queries"], deterministic_terms=True)
    out = {q: {d: v for d, v in s.items() if v > 0} for q, s in top.items()}
    cache.write_bytes(pickle.dumps(out))
    return out


def minmax(s: dict[str, float]) -> dict[str, float]:
    if not s:
        return {}
    lo, hi = min(s.values()), max(s.values())
    return {d: (v - lo) / (hi - lo) if hi > lo else 1.0 for d, v in s.items()}


def weighted(bm: dict, dense: dict, w: float):
    """w * BM25 + (1 - w) * dense, each min-max scaled over its own top 100; a doc missing from a list scores 0 there."""
    rankings, top = {}, {}
    for q, ds in dense.items():
        b, d = minmax(bm.get(q, {})), minmax(ds)
        s = {x: w * b.get(x, 0.0) + (1 - w) * d.get(x, 0.0) for x in b.keys() | d.keys()}
        ranked = sorted(s.items(), key=lambda it: (-it[1], it[0]))
        rankings[q], top[q] = [x for x, _ in ranked], dict(ranked[:100])
    return rankings, top


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset-root", type=Path, required=True)
    ap.add_argument("--run", action="append", required=True, help="name=path of a saved dense run")
    ap.add_argument("--ref", action="append", default=[], help="name=path of a reference run")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--weights", type=float, nargs="*", default=[],
                    help="also weighted fusion w*BM25 + (1-w)*dense, min-max scaled per question over each top 100")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    data = C.load(a.dataset_root)
    qids = [q["query_id"] for q in data["queries"]]
    t = perf_counter()
    bm, pos = C.bm25(data["docs"], data["queries"], a.out / "bm25.pkl")
    report = {"n": len(qids), "bm25_ms_per_query": (perf_counter() - t) * 1000 / len(qids), "rows": {}}
    write_run(a.out / "run_bm25.jsonl", bm, {q: {} for q in qids})
    refs = dict(r.split("=", 1) for r in a.ref)
    bm_scores = bm25_scores(data, a.out / "bm25_top100_scores.pkl") if a.weights else None
    for spec in a.run:
        name, path = spec.split("=", 1)
        dense = read_run(Path(path))
        assert set(dense) == set(qids), f"{name}: run questions differ from dataset questions"
        variants = {f"hyb_{name}": fusion.rrf_rank(bm, pos, dense, qids)}
        dscores = read_run(Path(path), "scores")
        for w in a.weights:
            variants[f"w{w:g}_{name}"] = weighted(bm_scores, dscores, w)
        for vname, (hyb, hs) in variants.items():
            report["rows"][vname] = score_all(a, vname, hyb, hs, path, refs)
    (a.out / "hybrid_g.json").write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


def score_all(a, vname, hyb, hs, path, refs):
        run = a.out / f"run_{vname}.jsonl"
        write_run(run, hyb, hs)
        row = {}
        for rname, rpath in {"own_dense": path, **refs, "none": None}.items():
            for coll in (False, True):
                s = score(a.dataset_root, run, Path(rpath) if rpath else None,
                          a.out / f"score_{vname}_vs_{rname}{'_c' if coll else ''}.json", coll)
                row[f"{rname}{'_c' if coll else ''}"] = s
        return row


if __name__ == "__main__":
    main()
