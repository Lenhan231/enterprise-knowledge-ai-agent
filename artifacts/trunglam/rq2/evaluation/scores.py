"""Aggregate automatic RQ2 checks and separately supplied judge scores."""
import argparse
import json
from collections import defaultdict
from pathlib import Path


def read_jsonl(path):
    with Path(path).open(encoding="utf-8") as stream:
        return [json.loads(line) for line in stream if line.strip()]


def score(predictions, gold):
    by_id = {row.get("id", row.get("sample_id")): row for row in gold}
    if len(by_id) != len(gold):
        raise ValueError("Duplicate gold ID")
    grouped = defaultdict(list)
    seen = set()
    for row in predictions:
        key = (row["model"], row["id"])
        if key in seen or row["id"] not in by_id:
            raise ValueError(f"Duplicate or unknown prediction: {key}")
        seen.add(key)
        grouped[row["model"]].append((row, by_id[row["id"]]))
    result = {}
    for model, pairs in grouped.items():
        answerable = [(pred, target) for pred, target in pairs if target["answerable"]]
        # Running-pass citation_correct: nonempty, valid, and every cited ID is gold.
        citation = sum(bool(pred["cited_ids"]) and all(
            cid in target.get("evidence_ids", target.get("gold_evidence_ids")) for cid in pred["cited_ids"])
            for pred, target in answerable)
        insufficient = [(pred, target) for pred, target in pairs if not target["answerable"]]
        result[model] = {"citation_accuracy": citation / len(answerable) if answerable else None,
                         "refusal_rate_insufficient": sum(pred["refused"] for pred, _ in insufficient) / len(insufficient) if insufficient else None,
                         "false_refusal_rate_answerable": sum(pred["refused"] for pred, _ in answerable) / len(answerable) if answerable else None}
    return result


def length_report(predictions):
    """Mean visible answer length per model, reported next to content scores to expose a style effect."""
    sizes = defaultdict(list)
    for row in predictions:
        sizes[row["model"]].append(len(row.get("judge_answer", row["answer"])))
    return {model: sum(values) / len(values) for model, values in sizes.items()}


def aggregate_judge(rows):
    grouped = defaultdict(list)
    for row in rows:
        grouped[(row["model"], row["criterion"])].append(float(row["score"]))
    return {key: sum(values) / len(values) for key, values in grouped.items()}


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--predictions", type=Path, required=True)
    parser.add_argument("--gold", type=Path, required=True)
    parser.add_argument("--split", default="validation")
    parser.add_argument("--judge", type=Path)
    parser.add_argument("--compare", nargs=2, metavar=("BASE", "OTHER"), help="model names for the paired comparison of judge scores")
    args = parser.parse_args(argv)
    gold = [row for row in read_jsonl(args.gold) if row["split"] == args.split]
    scores = score(read_jsonl(args.predictions), gold)
    print("model\tcitation_accuracy\trefusal_rate_insufficient\tfalse_refusal_rate_answerable")
    for model, values in sorted(scores.items()):
        print(f"{model}\t{values['citation_accuracy']}\t{values['refusal_rate_insufficient']}\t{values['false_refusal_rate_answerable']}")
    print("model\tmean_answer_chars")
    for model, value in sorted(length_report(read_jsonl(args.predictions)).items()):
        print(f"{model}\t{value:.0f}")
    if args.judge:
        print("model\tcriterion\tmean_score")
        for (model, criterion), value in sorted(aggregate_judge(read_jsonl(args.judge)).items()):
            print(f"{model}\t{criterion}\t{value}")
        if args.compare:
            from evaluation.stats import compare
            by_id = {row.get("id", row.get("sample_id")): row for row in gold}
            print("criterion\tslice\tn\tmean_diff\tci95\twins\tlosses\tsign_test_p")
            for r in compare(read_jsonl(args.judge), by_id, *args.compare):
                ci = "-" if r["ci95"] is None else f"{r['ci95'][0]:.2f}..{r['ci95'][1]:.2f}"
                diff = "-" if r["mean_diff"] is None else f"{r['mean_diff']:.2f}"
                print(f"{r['criterion']}\t{r['slice']}\t{r['n']}\t{diff}\t{ci}\t{r['wins']}\t{r['losses']}\t{r['sign_test_p']:.3f}")

if __name__ == "__main__":
    main()
