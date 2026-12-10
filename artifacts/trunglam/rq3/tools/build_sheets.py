"""Judge outputs -> blind human grading sheets (same procedure as RQ2 test round 3).

Per judge dir: route with tiered.route_from_files (Gemma-first tiered judging, 20% random check of full-mark
cases, seed 42). Then P13: an answerable question answered with the refusal sentence gets accuracy 0 and
completeness 0 by rule, never goes to humans. The rest of the referred cases get shuffled codes and one HTML page
per grader (template.html, copied from cham-dot3-*.html); graders see question + gold + answer only.

Writes into --out: routed.json, key-PRIVATE.tsv (code -> case; keep private), web/cham-rq3-<Name>.html.
"""
import argparse
import csv
import json
import random
from pathlib import Path

import config

HERE = Path(__file__).parent
REFUSAL = config.rq2("config").INSUFFICIENT_ANSWER
CONFIG = {"b": "base", "s": "fewshot", "f": "finetuned"}  # last letter of the case-id prefix (r3qb, r3ls, ...)


def load_answers(globs):
    """(family letter, base|fewshot|finetuned, id) -> answer row; family = 1st letter of model_key."""
    rows = {}
    for p in globs:
        for line in Path(p).read_text(encoding="utf-8").splitlines():
            if line.strip():
                r = json.loads(line)
                rows[(r["model_key"][0], r["model"], r["id"])] = r
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python run.py sheets", description=__doc__)
    ap.add_argument("--judges", nargs="+", required=True, help="dirs with judge-pilot-{gemma,ministral,llama}.jsonl")
    ap.add_argument("--cases", nargs="+", required=True, help="judge_cases.json, same order as --judges")
    ap.add_argument("--metadata", help="jsonl id/answerable; default: every question is answerable (RQ3 = 41 answerable)")
    ap.add_argument("--answers", nargs="*", default=[], help="generation jsonl files (key config + cand cross-check)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--prefix", default="U", help="sheet code prefix: U01.. (RQ2 test used T)")
    ap.add_argument("--names", nargs="+", default=["An", "Huy", "Nhan"])
    ap.add_argument("--rate", type=float, default=0.2)
    ap.add_argument("--seed", type=int, default=42)
    a = ap.parse_args(argv)
    assert len(a.judges) == len(a.cases)

    tiered = config.rq2("evaluation/tiered")  # the thesis routing code as is
    routed, cases = {}, {}
    for d, c in zip(a.judges, a.cases):
        routed.update(tiered.route_from_files(d, a.rate, a.seed))  # sample drawn per dir, as in RQ2
        cases.update({x["id"]: x for x in json.loads(Path(c).read_text(encoding="utf-8"))})
    assert set(routed) == set(cases), "judge outputs and judge_cases cover different ids"
    meta = {}
    if a.metadata:
        meta = {r["id"]: r for r in map(json.loads, filter(str.strip, Path(a.metadata).read_text(encoding="utf-8").splitlines()))}

    for cid, r in routed.items():
        r["wrong_refusal"] = REFUSAL in cases[cid]["cand"] and meta.get(cid.split(":", 1)[1], {"answerable": True})["answerable"]
        if r["wrong_refusal"]:  # P13: decided by rule, not by judges or people
            r["rule_scores"] = {"factual_accuracy": 0, "completeness": 0}
        r["human"] = r["referred"] and not r["wrong_refusal"]
    human_ids = sorted(i for i, r in routed.items() if r["human"])
    random.Random(a.seed).shuffle(human_ids)  # order defines the codes U01..

    answers = load_answers(a.answers)
    out = Path(a.out)
    (out / "web").mkdir(parents=True, exist_ok=True)
    (out / "routed.json").write_text(json.dumps(routed, ensure_ascii=False, indent=1), encoding="utf-8")
    key, sheet, mism = [], [], 0
    for n, cid in enumerate(human_ids, 1):
        code, pre, tid = f"{a.prefix}{n:02d}", *cid.split(":", 1)
        cfg = ""
        if answers:
            row = answers[(pre[-2], CONFIG[pre[-1]], tid)]
            cfg = f"{row['model_key']}/{row['model']}"
            mism += row["judge_answer"] != cases[cid]["cand"]
        key.append([code, cid, pre, tid, routed[cid]["reason"], cfg])
        c = cases[cid]
        sheet.append({"id": code, "q": c["q"], "gold": c["gold"], "cand": c["cand"]})
    with open(out / "key-PRIVATE.tsv", "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter="\t", lineterminator="\n")
        w.writerow(["code", "case_id", "model", "test_id", "reason", "config"])
        w.writerows(key)
    tpl = (HERE / "template.html").read_text(encoding="utf-8")
    for name in a.names:  # no model/config names: only codes, q, gold, cand reach the page
        page = (tpl.replace("@@CASES@@", json.dumps(sheet, ensure_ascii=False)).replace("@@NAME_JSON@@", json.dumps(name))
                .replace("@@NAME@@", name).replace("@@N@@", str(len(sheet))))
        (out / "web" / f"cham-rq3-{name}.html").write_text(page, encoding="utf-8")
    nref = sum(r["referred"] for r in routed.values())
    print(f"cases {len(routed)}, referred {nref}, wrong refusals by rule {nref - len(human_ids)}, sheets {len(human_ids)}"
          + (f", answer/cand mismatches {mism}" if answers else ""))
    return human_ids


if __name__ == "__main__":
    main()
