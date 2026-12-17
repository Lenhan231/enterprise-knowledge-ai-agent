#!/usr/bin/env python3
"""Re-encode the three G (c) checkpoints (published FP16 copies) on dev and test and save runs with all top-100
dense scores. The saved G runs keep only 5 scores per question (methods.common.TOP_K = 5), which broke the weighted
fusion in hybrid_g.py (2026-12-17 fix). Checks the re-encoded nDCG@10 against the saved runs before writing anything else.

  python g_runs_full.py --dev-root D --test-root T --split S --cache C --models DIR_WITH_s42_s43_s44 --out O
"""
import argparse
from pathlib import Path

import common as C
import methods.common as mc  # noqa: E402  (common put trunglam/rq1 on sys.path)
from final_test import open_test
from small_g import STUDENT, MaxPEval, article_windows

mc.TOP_K = 100  # keep every top-100 score (default keeps 5)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dev-root", type=Path, required=True)
    ap.add_argument("--test-root", type=Path, required=True)
    ap.add_argument("--split", type=Path, required=True)
    ap.add_argument("--cache", type=Path, required=True)
    ap.add_argument("--models", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--expect", nargs="*", default=[], help="part:seed=nDCG@10 of the saved run, e.g. test:42=0.7858")
    a = ap.parse_args()
    a.cache.mkdir(parents=True, exist_ok=True)
    expect = {k: float(v) for k, v in (e.split("=") for e in a.expect)}
    parts = {"dev": (a.dev_root, C.load(a.dev_root)), "test": (a.test_root, open_test(a.test_root, a.split, final_test=True))}
    got = {}
    for seed in (42, 43, 44):
        model = C.load_model(STUDENT, "cuda", str(a.models / f"s{seed}"))
        for part, (root, data) in parts.items():
            out = a.out / part
            out.mkdir(parents=True, exist_ok=True)
            ev = MaxPEval(root, [d["_id"] for d in data["docs"]], [q["query_id"] for q in data["queries"]],
                          [q["text"] for q in data["queries"]], out)
            sw, starts = article_windows(model.tokenizer, data["docs"], STUDENT, a.cache)
            row, run = ev(f"g_c_s{seed}", model, STUDENT, sw, starts)
            got[f"{part}:{seed}"] = n = row["raw"]["run"]["ndcg@10"]
            want = expect.get(f"{part}:{seed}")
            assert want is None or abs(n - want) < 0.003, (part, seed, n, "differs from saved run", want)
        del model
    C.write_json(a.out / "g_runs_full.json", {"ndcg10": got, "expected": expect})
    print("RERUN NDCG", got, flush=True)


if __name__ == "__main__":
    main()
