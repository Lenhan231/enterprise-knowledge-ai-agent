"""Score UIT-ViQuAD 2.0 side-check predictions: EM, token F1 and token recall against the best gold text, plus refusal rates.
No judge. Usage: python -m evaluation.viquad_score --pred P.jsonl --rows viquad-rows.jsonl [--compare BASE.jsonl FT.jsonl]"""
import argparse
import json
import re
import unicodedata
from collections import Counter
from pathlib import Path

from config import INSUFFICIENT_ANSWER
from evaluation.stats import bootstrap_ci, sign_test


def normalize(text):
    """SQuAD-style, adapted to Vietnamese: NFC, lowercase, punctuation removed, whitespace collapsed; no article removal."""
    text = unicodedata.normalize("NFC", text).lower()
    text = "".join(" " if unicodedata.category(c).startswith(("P", "S")) else c for c in text)
    return " ".join(text.split())


def _overlap(pred, gold):
    return sum((Counter(pred) & Counter(gold)).values())


def best_scores(prediction, golds):
    """(em, f1, recall), each the best over gold texts."""
    pred_norm = normalize(prediction)
    pred = pred_norm.split()
    best = (0.0, 0.0, 0.0)
    for gold_text in golds:
        gold_norm = normalize(gold_text)
        gold = gold_norm.split()
        same = _overlap(pred, gold)
        f1 = 2 * same / (len(pred) + len(gold)) if pred and gold and same else 0.0
        recall = same / len(gold) if gold else 0.0
        best = tuple(max(a, b) for a, b in zip(best, (float(pred_norm == gold_norm), f1, recall)))
    return best


def read_jsonl(path):
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]


def per_question(predictions, rows):
    """id -> dict of per-question values; every row needs exactly one prediction."""
    gold = {r["id"]: r for r in rows}
    preds = {}
    for p in predictions:
        if p["id"] in preds or p["id"] not in gold:
            raise ValueError("Duplicate or unknown prediction: " + p["id"])
        preds[p["id"]] = p
    if set(preds) != set(gold):
        raise ValueError(f"Predictions cover {len(preds)} of {len(gold)} rows")
    out = {}
    for i, p in preds.items():
        refused = INSUFFICIENT_ANSWER in p["answer"]
        answerable = bool(gold[i]["answerable"])
        em = f1 = recall = 0.0
        if answerable and not refused:
            em, f1, recall = best_scores(p["judge_answer"], gold[i]["gold_texts"])
        out[i] = {"answerable": answerable, "refused": refused, "em": em, "f1": f1, "recall": recall,
                  "chars": len(p["judge_answer"]), "cited": bool(p.get("cited_ids"))}
    return out


def _mean(values):
    values = list(values)
    return sum(values) / len(values) if values else None


def summary(per):
    ans = [v for v in per.values() if v["answerable"]]
    unans = [v for v in per.values() if not v["answerable"]]
    return {"n_answerable": len(ans), "n_unanswerable": len(unans),
            "EM": _mean(v["em"] for v in ans), "F1": _mean(v["f1"] for v in ans), "recall": _mean(v["recall"] for v in ans),
            "false_refusal_rate": _mean(v["refused"] for v in ans),
            "correct_refusal_rate": _mean(v["refused"] for v in unans),
            "mean_answer_chars": _mean(v["chars"] for v in per.values()),
            "citation_presence": _mean(v["cited"] for v in per.values())}


def format_summary(name, s):
    fmt = lambda v: "-" if v is None else f"{v:.3f}"
    lines = [f"{name}: {s['n_answerable']} answerable, {s['n_unanswerable']} unanswerable"]
    lines += [f"  {k}\t{fmt(s[k])}" for k in ("EM", "F1", "recall", "false_refusal_rate", "correct_refusal_rate", "citation_presence")]
    lines.append(f"  mean_answer_chars\t{s['mean_answer_chars']:.0f}")
    return "\n".join(lines)


def compare(base, other):
    """Paired differences other - base per metric on the questions where it applies."""
    lines = ["metric\tn\tmean_diff\tci95\twins\tlosses\tsign_test_p"]
    for metric, answerable in (("em", True), ("f1", True), ("recall", True), ("refused", True), ("refused", False)):
        ids = [i for i in base if base[i]["answerable"] is answerable]
        diffs = [float(other[i][metric]) - float(base[i][metric]) for i in ids]
        ci = bootstrap_ci(diffs)
        wins, losses, p = sign_test(diffs)
        name = metric if metric != "refused" else ("false_refusal" if answerable else "correct_refusal")
        lines.append(f"{name}\t{len(diffs)}\t{_mean(diffs):.3f}\t{'-' if ci is None else f'{ci[0]:.3f}..{ci[1]:.3f}'}\t{wins}\t{losses}\t{p:.3f}")
    diffs = [other[i]["chars"] - base[i]["chars"] for i in base]
    lines.append(f"mean_answer_chars\t{len(diffs)}\t{_mean(diffs):.1f}\t-\t-\t-\t-")
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pred", type=Path, required=True)
    parser.add_argument("--rows", type=Path, required=True)
    parser.add_argument("--compare", nargs=2, type=Path, metavar=("BASE", "FINETUNED"))
    args = parser.parse_args(argv)
    rows = read_jsonl(args.rows)
    print(format_summary(args.pred.name, summary(per_question(read_jsonl(args.pred), rows))))
    if args.compare:
        base, other = (per_question(read_jsonl(p), rows) for p in args.compare)
        print(f"\npaired difference ({args.compare[1].name} - {args.compare[0].name}), bootstrap 95% CI and sign test")
        print(compare(base, other))


if __name__ == "__main__":
    main()
