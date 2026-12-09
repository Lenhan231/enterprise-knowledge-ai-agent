"""Tiered judging (JUDGE_SELECTION.md): Gemma judges every case; Ministral and Llama are called only when Gemma
is not 2/2/2/2 or returns bad JSON; a person settles what the machines cannot. No mean or median of judges."""
import random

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
