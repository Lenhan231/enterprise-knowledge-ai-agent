"""Final RQ2 scores: tiered machine scores, Gemma where a person is still needed, people's median where a sheet
exists, then the wrong-refusal rule (an answerable question answered with the refusal sentence gets 0 accuracy
and 0 completeness). Case ids look like "<prefix>:<sample_id>"."""
import argparse
import csv
import json
import statistics
from collections import defaultdict
from pathlib import Path

import config
from evaluation import stats, tiered

CRITERIA = tiered.CRITERIA


def final_scores(routed, cases, judges_gemma, metadata, human=None):
    human = human or {}
    out = {}
    for cid, r in routed.items():
        if cid in human:
            scores = {c: human[cid][c] for c in CRITERIA}
        else:
            scores = {c: judges_gemma[cid][c] if r["scores"][c] == tiered.HUMAN else r["scores"][c] for c in CRITERIA}
        sample_id = cid.split(":", 1)[1]
        if config.INSUFFICIENT_ANSWER in cases[cid]["cand"] and metadata[sample_id]["answerable"]:
            scores["factual_accuracy"] = scores["completeness"] = 0
        out[cid] = scores
    return out


def read_tsv(path):
    with open(path, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def merge_sheets(sheet_paths, key_path):
    """Median per criterion over the graders' sheets; sheets use blind codes, key_path maps code -> case_id."""
    key = {r["code"]: r["case_id"] for r in read_tsv(key_path)}
    sheets = [{r["case_id"]: r for r in read_tsv(p)} for p in sheet_paths]
    if any(s.keys() != sheets[0].keys() for s in sheets):
        raise ValueError("sheets do not cover the same codes")
    return {key[code]: {c: int(statistics.median(int(s[code][c]) for s in sheets)) for c in CRITERIA}
            for code in sheets[0]}


def means(final):
    by_prefix = defaultdict(list)
    for cid, s in final.items():
        by_prefix[cid.split(":", 1)[0]].append(s)
    return {p: {c: sum(s[c] for s in v) / len(v) for c in CRITERIA} for p, v in by_prefix.items()}


def compare_rows(final, metadata, a, b):
    rows = [{"id": cid.split(":", 1)[1], "model": "base" if cid.startswith(a + ":") else "finetuned",
             "criterion": c, "score": s[c]}
            for cid, s in final.items() if cid.split(":", 1)[0] in (a, b) for c in CRITERIA]
    return [r for r in stats.compare(rows, metadata, "base", "finetuned") if r["slice"] == "all"]


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m evaluation.final_scores")
    ap.add_argument("--judges", action="append", required=True)
    ap.add_argument("--cases", action="append", required=True)
    ap.add_argument("--metadata", required=True)
    ap.add_argument("--sheets", nargs="+")
    ap.add_argument("--key")
    ap.add_argument("--compare", nargs=2, action="append", default=[], metavar=("BASE_PREFIX", "FINETUNED_PREFIX"))
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    routed, gemma, cases = {}, {}, {}
    for d in a.judges:
        routed.update(tiered.route_from_files(d))
        gemma.update(tiered.read_judge_file(Path(d) / tiered.MODEL_FILES["gemma"]))
    for p in a.cases:
        cases.update({c["id"]: c for c in json.loads(Path(p).read_text(encoding="utf-8"))})
    metadata = {}
    for line in Path(a.metadata).read_text(encoding="utf-8").splitlines():
        if line.strip():
            row = json.loads(line)
            metadata[row["id"]] = row
    human = merge_sheets(a.sheets, a.key) if a.sheets and a.key else None
    final = final_scores(routed, cases, gemma, metadata, human)
    Path(a.out).write_text(json.dumps(final, ensure_ascii=False, indent=1), encoding="utf-8")
    for prefix, m in means(final).items():
        print(prefix, " ".join(f"{c}={v:.3f}" for c, v in m.items()))
    for base, tuned in a.compare:
        print(f"compare {base} -> {tuned}")
        for r in compare_rows(final, metadata, base, tuned):
            print(" ", json.dumps({k: r[k] for k in ("criterion", "n", "mean_diff", "ci95", "wins", "losses",
                                                      "sign_test_p")}))
    return final


if __name__ == "__main__":
    main()
