#!/usr/bin/env python3
"""Post-hoc test rows for G (README "Phân tích thêm ... ghi trước khi mở test", 2026-12-16), after the locked test run.
Descriptive only; nothing here feeds back into a choice.
  a_base: e5-small as published, MaxP 512, on test, scored against AITeamVN 512 and each G (c) seed.
Hybrid G + BM25 (w = 0.3, locked on dev) is hybrid_g.py on the same test root, run after this script.

  python posthoc_test_g.py --test-root T --split S --cache C --out O --ref aiteam512=run.jsonl --ref g_c_s42=run.jsonl ...
"""
import argparse
from pathlib import Path

import common as C
from final_test import open_test
from small_g import STUDENT, MaxPEval, article_windows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--test-root", type=Path, required=True)
    ap.add_argument("--split", type=Path, required=True)
    ap.add_argument("--cache", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--ref", action="append", required=True, help="name=path of a saved test run")
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    a.cache.mkdir(parents=True, exist_ok=True)  # article_windows writes its cache here
    te = open_test(a.test_root, a.split, final_test=True)
    ev = MaxPEval(a.test_root, [d["_id"] for d in te["docs"]], [q["query_id"] for q in te["queries"]],
                  [q["text"] for q in te["queries"]], a.out)
    ev.refs = {k: Path(v) for k, v in (r.split("=", 1) for r in a.ref)}
    base = C.load_model(STUDENT, "cuda")
    sw, starts = article_windows(base.tokenizer, te["docs"], STUDENT, a.cache)
    row, _ = ev("a_base", base, STUDENT, sw, starts)
    C.write_json(a.out / "posthoc_a_base.json", {"student": f"{STUDENT['name']}@{STUDENT['revision']}", "row": row})


if __name__ == "__main__":
    main()
