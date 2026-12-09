"""Tiered judging (JUDGE_SELECTION.md): Gemma judges every case; Ministral and Llama are called only when Gemma
is not 2/2/2/2 or returns bad JSON; a person settles what the machines cannot. No mean or median of judges."""
import argparse
import csv
import json
import random
from pathlib import Path

CRITERIA = ("factual_accuracy", "relevance", "completeness", "clarity")
HUMAN = "human"


def all_top(scores):
    return scores is not None and all(scores[c] == 2 for c in CRITERIA)


def decide(criterion, votes):
    """votes: scores of Gemma, Ministral, Llama; None is a failed JSON, not a zero. Returns a score or HUMAN."""
    valid = [v for v in votes if v is not None]
    if criterion == "factual_accuracy" and 0 in valid and 2 in valid:
        return HUMAN  # a 0 against a 2 on accuracy is a serious disagreement even when two votes match
    for score in (0, 1, 2):
        if valid.count(score) >= 2:
            return score
    return HUMAN


def route(gemma, ministral=None, llama=None, sampled=False):
    """Each argument is a dict of the four criteria or None (invalid). ministral and llama are None when not called."""
    gemma_accuracy = gemma["factual_accuracy"] if gemma else None
    if all_top(gemma):
        return {"stage": "gemma", "scores": dict(gemma), "referred": sampled, "gemma_accuracy": 2,
                "reason": "random check" if sampled else "", "calls": 1}
    scores = {c: decide(c, [gemma and gemma[c], ministral and ministral[c], llama and llama[c]]) for c in CRITERIA}
    flagged = [c for c, s in scores.items() if s == HUMAN]
    return {"stage": "tiered", "scores": scores, "referred": bool(flagged),
            "gemma_accuracy": gemma_accuracy, "reason": ", ".join(flagged), "calls": 3, "gemma_invalid": gemma is None}


def pick_sample(case_ids, rate, seed):
    """Random check among the cases Gemma gave full marks; fixed seed so the sample can be rebuilt."""
    ids = sorted(case_ids)
    return set(random.Random(seed).sample(ids, round(len(ids) * rate)))


def pilot_report(routed, human):
    """routed: case id -> route() result; human: case id -> accuracy score by people (blind)."""
    zeros = [i for i, h in human.items() if h == 0 and i in routed]
    leaked = [i for i in zeros if routed[i]["scores"]["factual_accuracy"] not in (0, HUMAN)
              and not routed[i]["referred"]]
    gemma_leaked = [i for i in zeros if (routed[i]["gemma_accuracy"] or 0) >= 1]
    total = len(routed)
    return {"cases": total, "human_zero": len(zeros), "tiered_leaked": len(leaked),
            "gemma_only_leaked": len(gemma_leaked),
            "referred": sum(r["referred"] for r in routed.values()),
            "referral_rate": sum(r["referred"] for r in routed.values()) / total if total else None,
            "judge_calls": sum(r["calls"] for r in routed.values()), "gemma_only_calls": total}


# ---- offline pilot from per-model JSONL files (judge_pilot.py output) ----
MODEL_FILES = {"gemma": "judge-pilot-gemma.jsonl", "ministral": "judge-pilot-ministral.jsonl",
               "llama": "judge-pilot-llama.jsonl"}


def read_judge_file(path):
    """case id -> dict of four scores, or None when the judge's JSON was invalid."""
    rows = {}
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.strip():
            r = json.loads(line)
            rows[r["id"]] = {c: r[c] for c in CRITERIA} if r.get("valid") else None
    return rows


def route_from_files(judges_dir, rate=None, seed=None):
    """Route every case in the Gemma file. Ministral/Llama are used only for cases route() sends to the tiered stage."""
    import config
    rate = config.JUDGE_SAMPLE_RATE if rate is None else rate
    seed = config.JUDGE_SAMPLE_SEED if seed is None else seed
    d = Path(judges_dir)
    gemma, ministral, llama = (read_judge_file(d / MODEL_FILES[k]) for k in ("gemma", "ministral", "llama"))
    sampled = pick_sample([i for i, g in gemma.items() if all_top(g)], rate, seed)
    return {i: route(g, ministral.get(i), llama.get(i), sampled=i in sampled) if not all_top(g) else
            route(g, sampled=i in sampled) for i, g in gemma.items()}


def read_human(path):
    """case id -> {criterion: int or HUMAN}; HUMAN-DECIDE (or any non-0/1/2 value) counts as unresolved."""
    out = {}
    with open(path, encoding="utf-8-sig", newline="") as f:
        for r in csv.DictReader(f, delimiter="\t"):
            out[r["case_id"]] = {c: int(r[c]) if r[c].strip() in ("0", "1", "2") else HUMAN for c in CRITERIA}
    return out


def agreement(machine, human):
    """Per-criterion exact agreement over cases where the human label is resolved. machine: id -> {criterion: score}
    (None or HUMAN scores never agree but stay in the denominator)."""
    res = {}
    for c in CRITERIA:
        ids = [i for i in human if i in machine and human[i][c] != HUMAN]
        res[c] = {"agree": sum(machine[i] is not None and machine[i][c] == human[i][c] for i in ids), "of": len(ids)}
    return res


def evaluate_pilot(judges_dir, human_path):
    routed = route_from_files(judges_dir)
    human = read_human(human_path)
    gemma = read_judge_file(Path(judges_dir) / MODEL_FILES["gemma"])
    accuracy = {i: h["factual_accuracy"] for i, h in human.items() if h["factual_accuracy"] != HUMAN}
    return {"report": pilot_report(routed, accuracy),
            "gemma_alone": agreement(gemma, human),
            "tiered_final": agreement({i: r["scores"] for i, r in routed.items()}, human)}


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m evaluation.tiered")
    ap.add_argument("--judges", required=True, help="directory with judge-pilot-{gemma,ministral,llama}.jsonl")
    ap.add_argument("--human", required=True, help="TSV: case_id, factual_accuracy, relevance, completeness, clarity")
    a = ap.parse_args(argv)
    result = evaluate_pilot(a.judges, a.human)
    print("pilot_report", json.dumps(result["report"], ensure_ascii=False))
    for name in ("gemma_alone", "tiered_final"):
        print(name, " ".join(f"{c}={v['agree']}/{v['of']}" for c, v in result[name].items()))
    return result


if __name__ == "__main__":
    main()
