"""Paired comparison of two models on the same questions: mean difference with a bootstrap CI, an exact sign test,
and the same numbers per slice (refusal, evidence size, boundary). Judge rows: id, model, criterion, score."""
import random
from collections import defaultdict
from math import comb

CRITERIA = ("factual_accuracy", "relevance", "completeness", "clarity")


def paired(rows, criterion, a, b):
    """Differences b - a per question that both models have a score for."""
    scores = defaultdict(dict)
    for row in rows:
        if row["criterion"] == criterion:
            scores[row["id"]][row["model"]] = float(row["score"])
    return {i: s[b] - s[a] for i, s in scores.items() if a in s and b in s}


def bootstrap_ci(diffs, resamples=2000, seed=42):
    """95% percentile interval of the mean difference; None for fewer than two questions."""
    values = list(diffs)
    if len(values) < 2:
        return None
    rng = random.Random(seed)
    means = sorted(sum(rng.choices(values, k=len(values))) / len(values) for _ in range(resamples))
    return means[int(0.025 * resamples)], means[int(0.975 * resamples) - 1]


def sign_test(diffs):
    """Exact two-sided sign test on non-zero differences; ties are dropped. Returns (wins, losses, p)."""
    wins, losses = sum(d > 0 for d in diffs), sum(d < 0 for d in diffs)
    n = wins + losses
    if n == 0:
        return wins, losses, 1.0
    tail = sum(comb(n, k) for k in range(min(wins, losses) + 1)) / 2 ** n
    return wins, losses, min(1.0, 2 * tail)


def slice_of(sample_id, gold):
    """Slices follow DATA_METHOD.md: refusal, number of evidence chunks, and the boundary questions."""
    names = []
    if "boundary" in sample_id:
        names.append("boundary")
    count = len(gold[sample_id]["gold_evidence_ids"])
    names.append("refusal" if not gold[sample_id]["answerable"] else
                 "1 evidence chunk" if count == 1 else "2 evidence chunks" if count == 2 else "3+ evidence chunks")
    return names


def compare(rows, gold, a="base", b="finetuned"):
    """gold: id -> metadata row with answerable and gold_evidence_ids. Returns a flat list of result rows."""
    out = []
    for criterion in CRITERIA:
        diffs = paired(rows, criterion, a, b)
        groups = {"all": list(diffs)}
        for sample_id in diffs:
            for name in slice_of(sample_id, gold):
                groups.setdefault(name, []).append(sample_id)
        for name, ids in groups.items():
            values = [diffs[i] for i in ids]
            wins, losses, p = sign_test(values)
            out.append({"criterion": criterion, "slice": name, "n": len(values),
                        "mean_diff": sum(values) / len(values) if values else None,
                        "ci95": bootstrap_ci(values), "wins": wins, "losses": losses, "sign_test_p": p})
    return out
