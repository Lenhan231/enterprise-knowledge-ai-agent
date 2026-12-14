#!/usr/bin/env python3
"""One RQ1 config from Nhân's predictions.jsonl -> a run file for eval/score.py --reference (for the single test run).

  python rq1_reference.py --predictions .../predictions.jsonl --config hyb_aiteam --out ref-hyb_aiteam.jsonl
RQ1 kept only top30 and no scores: recall@100 of the reference cannot be computed (score.py reads the list as is, so
its recall@100 equals recall@30), and top-5 ties are not known (score.py then treats no two documents as tied).
Compare against the reference only on nDCG@10, hit@1, full_evidence@5, recall@5/@30, MRR@10.
Score every comparison twice, as evaluate.py does (2026-12-12): as is, and with --collapse-duplicates (score.py then
merges identical-text copies in both the run and this reference; ../dups.py). Both go in the report, raw first.
  python ../eval/score.py --dataset-root /tmp/zalo-test --run ft.jsonl --reference ref-hyb_aiteam.jsonl --out raw.json
  python ../eval/score.py ... --collapse-duplicates --out collapsed.json
"""
import argparse
import json
from pathlib import Path


def convert(lines, config):
    rows = [json.loads(l) for l in lines if l.strip()]
    out = [{"query_id": r["query_id"], "ranked": r["top30"]} for r in rows if r["config"] == config]
    if not out:
        raise SystemExit(f"no rows for config {config!r}; known: {sorted({r['config'] for r in rows})}")
    assert len({r["query_id"] for r in out}) == len(out), "duplicate questions"
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--predictions", type=Path, required=True)
    ap.add_argument("--config", required=True, help="e.g. aiteam, hyb_aiteam, hyb_aiteam+aiteamrr")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    rows = convert(a.predictions.read_text(encoding="utf-8").splitlines(), a.config)
    a.out.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    print(a.config, len(rows), "questions ->", a.out)


if __name__ == "__main__":
    main()
