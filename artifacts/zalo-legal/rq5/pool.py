#!/usr/bin/env python3
"""RQ5: the passages to label. Top 10 of every run plus the chunks that hold the evidence quotes, without duplicates,
shuffled, with nothing that says which run found them.

  python pool.py --questions questions.csv --chunks chunks.jsonl --evidence evidence.json --runs runs/*-cuda.jsonl --out labels.csv
  --known labels.csv   only write pairs that file does not have (for a run added later, such as the rewrite test)

--evidence: {question_id: [[chunk ids that hold quote 1], [chunk ids that hold quote 2], ...]}
"""
import argparse
import csv
import json
import random


def pool(questions, runs, evidence, known=frozenset(), seed=42):
    rng, pairs = random.Random(seed), []
    for q in questions:
        qid = q["question_id"]
        found = {c for run in runs for c, _ in run[qid]["ranked"][:10]} | {c for quote in evidence.get(qid, []) for c in quote}
        found = sorted(c for c in found if (qid, c) not in known)
        rng.shuffle(found)
        pairs += [(qid, c) for c in found]
    return pairs


def shared_questions(questions, n=30, seed=42):
    """The questions all three raters label: drawn from each type in proportion to its size."""
    rng, by_type = random.Random(seed), {}
    for q in questions:
        by_type.setdefault(q["type"], []).append(q["question_id"])
    total, picked = sum(map(len, by_type.values())), []
    quota = {t: n * len(ids) / total for t, ids in by_type.items()}
    count = {t: int(v) for t, v in quota.items()}
    for t in sorted(quota, key=lambda t: (count[t] - quota[t], t))[:n - sum(count.values())]:
        count[t] += 1
    for t in sorted(by_type):
        picked += rng.sample(sorted(by_type[t]), count[t])
    return sorted(picked)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--questions", required=True)
    ap.add_argument("--chunks", required=True)
    ap.add_argument("--evidence", required=True)
    ap.add_argument("--runs", required=True, nargs="+")
    ap.add_argument("--known")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    questions = [q for q in csv.DictReader(open(args.questions, encoding="utf-8-sig")) if q["type"] not in ("none", "forbidden")]
    runs = [{r["question_id"]: r for r in map(json.loads, open(path, encoding="utf-8"))} for path in args.runs]
    known = {(r["question_id"], r["passage_id"]) for r in csv.DictReader(open(args.known, encoding="utf-8-sig"))} if args.known else set()
    text = {c["chunk_id"]: f"[{c['file_name']}] {c['text']}" for c in map(json.loads, open(args.chunks, encoding="utf-8"))}
    pairs = pool(questions, runs, json.load(open(args.evidence)), known)
    with open(args.out, "x", encoding="utf-8-sig", newline="") as f:  # "x": never overwrite labels
        w = csv.writer(f)
        w.writerow(["question_id", "passage_id", "passage_text", "rater_1", "rater_2", "rater_3"])
        w.writerows([qid, c, text[c], "", "", ""] for qid, c in pairs)
    both = shared_questions(questions)
    print(f"{len(pairs)} pairs, {len(questions)} questions; shared by all raters: {len(both)} questions, {sum(q in both for q, _ in pairs)} pairs")
    print(" ".join(both))


if __name__ == "__main__":
    main()
