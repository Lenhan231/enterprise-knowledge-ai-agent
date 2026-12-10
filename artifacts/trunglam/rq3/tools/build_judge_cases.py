"""Answers of the generation runs -> judge_cases.json per judge set (id, question, gold, cand = judge_answer)."""
import argparse
import json
from pathlib import Path

import config
from tools.build_context import data

judge_text = config.rq2("methods/common").judge_text  # answer without [S#] markers


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python run.py judge-cases", description=__doc__)
    ap.add_argument("--answers", type=Path, required=True, help="directory with the generation <name>.jsonl files")
    ap.add_argument("--validation-dir", type=Path, required=True, help="RQ2 clean package (validation.jsonl)")
    ap.add_argument("--out", type=Path, required=True, help="writes <out>/<set>/judge_cases.json")
    a = ap.parse_args(argv)
    gold = data.read(a.validation_dir / "validation.jsonl", config.VALIDATION_SHA256)
    for name, (indent, runs) in config.JUDGE_SETS.items():
        cases = []
        for prefix, run in runs:
            lines = (a.answers / f"{run}.jsonl").read_text(encoding="utf-8").split("\n")
            answers = {r["id"]: r["judge_answer"] for r in map(json.loads, filter(str.strip, lines))}
            # RQ3 answers the 41 answerable rows only, the RQ2 ft44 run all 46; both keep validation order.
            cases += [{"id": f"{prefix}:{g['id']}", "q": g["question"], "gold": judge_text(g["answer"]),
                       "cand": answers[g["id"]]} for g in gold if g["id"] in answers]
        (a.out / name).mkdir(parents=True, exist_ok=True)
        body = json.dumps(cases, ensure_ascii=False, indent=indent).encode()
        (a.out / name / "judge_cases.json").write_bytes(body)
        print(name, len(cases), data.sha(body))
