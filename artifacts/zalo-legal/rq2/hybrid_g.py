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
from pathlib import Path
from time import perf_counter

import common as C
from evaluate import score, write_run
from methods import fusion  # noqa: E402  (common put trunglam/rq1 on sys.path)


def read_run(path: Path) -> dict[str, list[str]]:
    return {r["query_id"]: r["ranked"] for r in map(json.loads, path.read_text(encoding="utf-8").splitlines())}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset-root", type=Path, required=True)
    ap.add_argument("--run", action="append", required=True, help="name=path of a saved dense run")
    ap.add_argument("--ref", action="append", default=[], help="name=path of a reference run")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    data = C.load(a.dataset_root)
    qids = [q["query_id"] for q in data["queries"]]
    t = perf_counter()
    bm, pos = C.bm25(data["docs"], data["queries"], a.out / "bm25.pkl")
    report = {"n": len(qids), "bm25_ms_per_query": (perf_counter() - t) * 1000 / len(qids), "rows": {}}
    write_run(a.out / "run_bm25.jsonl", bm, {q: {} for q in qids})
    refs = dict(r.split("=", 1) for r in a.ref)
    for spec in a.run:
        name, path = spec.split("=", 1)
        dense = read_run(Path(path))
        assert set(dense) == set(qids), f"{name}: run questions differ from dataset questions"
        hyb, hs = fusion.rrf_rank(bm, pos, dense, qids)
        run = a.out / f"run_hyb_{name}.jsonl"
        write_run(run, hyb, hs)
        row = {}
        for rname, rpath in {"own_dense": path, **refs, "none": None}.items():
            for coll in (False, True):
                s = score(a.dataset_root, run, Path(rpath) if rpath else None,
                          a.out / f"score_hyb_{name}_vs_{rname}{'_c' if coll else ''}.json", coll)
                row[f"{rname}{'_c' if coll else ''}"] = s
        report["rows"][name] = row
    (a.out / "hybrid_g.json").write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
