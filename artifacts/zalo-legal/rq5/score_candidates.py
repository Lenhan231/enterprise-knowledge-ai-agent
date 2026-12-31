#!/usr/bin/env python3
"""Pair D with more candidates, with BM25, and with more passages for the language model: scores and size of the prompts.

  python score_candidates.py --src <src of the application, commit 1f458e78> > results/candidates/scores.txt

30 candidates with the embedding alone are the runs of parts 1 and 2 (results/home, results/home-rewrite)."""
import argparse
import csv
import json
import statistics as st
import sys
from pathlib import Path

import score

HERE = Path(__file__).parent
CHARS_PER_TOKEN, LIMIT = 2.4, 7000  # the application's own estimate, and the input tokens Groq's free plan accepts
ap = argparse.ArgumentParser()
ap.add_argument("--src", required=True)
sys.path.insert(0, ap.parse_args().src)
from core.prompts.Knowledge import DEFAULT_INSTRUCTION, answer_prompt  # noqa: E402
from core.prompts.knowledge_search import REWRITE_FORMAT, REWRITE_INSTRUCTION  # noqa: E402

read = lambda name: list(csv.DictReader(open(HERE / name, encoding="utf-8-sig")))
questions = [q for q in read("questions.csv") if q["type"] not in ("none", "forbidden")]
typed = {q["question_id"]: q["question"] for q in read("questions.csv")}
ids, groups, evidence = [q["question_id"] for q in questions], score.clusters(questions), json.load(open(HERE / "evidence.json"))
chunks = {c["chunk_id"]: c for c in map(json.loads, open(HERE / "chunks-512-256-fixed-ocr.jsonl", encoding="utf-8"))}
RUNS = {"embedding 30": "home", "embedding 50": "candidates/embedding-50", "embedding 30, rewriting": "home-rewrite",
        **{f"{kind} {n}, rewriting": f"candidates/{kind}-{n}-rewrite" for kind, n in
           (("embedding", 40), ("embedding", 50), ("hybrid", 30), ("hybrid", 40), ("hybrid", 50))}}
load = lambda folder: {r["question_id"]: r for r in map(json.loads, open(HERE / "results" / folder / "D-cuda.jsonl", encoding="utf-8"))}
complete = lambda ranked, q, k: float(all(set(quote) & set(ranked[:k]) for quote in evidence[q]))
runs = {name: load(folder) for name, folder in RUNS.items()}
ranked = {name: {q: [c for c, _ in r["ranked"]] for q, r in run.items()} for name, run in runs.items()}
fe = lambda name, k: [complete(ranked[name][q], q, k) for q in ids]
ndcg = lambda name: [score.question_metrics(ranked[name][q], score.from_evidence(evidence)[q], evidence[q])["ndcg@10"] for q in ids]


def compare(label, a, b):
    d = [x - y for x, y in zip(a, b)]
    low, high = score.bootstrap(d, groups)
    print(f"{label}: {st.mean(d):+.3f} [{low:+.3f}, {high:+.3f}], {sum(x > 0 for x in d)} questions better, {sum(x < 0 for x in d)} worse")


print("Pair D, 85 questions with an answer. FE@k: questions with all their evidence in the first k passages.\n")
for name in RUNS:
    print(f"{name}: nDCG@10 {st.mean(ndcg(name)):.3f}; FE " + ", ".join(f"@{k} {sum(fe(name, k)):.0f}" for k in (5, 6, 7, 10))
          + f"; evidence among the candidates {sum(fe(name, 100)):.0f}; GPU median {st.median(r['ms']['total'] for r in runs[name].values()):.0f} ms")
print("\nThe runs that return 6 or 7 passages give the first 6 or 7 of the 30:")
for folder, base, k in (("embedding-30-top6-rewrite", "embedding 30, rewriting", 6), ("embedding-30-top7", "embedding 30", 7),
                        ("embedding-30-top7-rewrite", "embedding 30, rewriting", 7)):
    same = sum([c for c, _ in r["ranked"]] == ranked[base][q][:k] for q, r in load(f"candidates/{folder}").items())
    print(f"  {folder}: {same} of 100 questions")
print("\nDifferences, 95% interval by document cluster:")
report, rewrite, hybrid = "embedding 30", "embedding 30, rewriting", "hybrid 30, rewriting"
compare("FE, rewriting and 6 passages against the report's D (5 passages)", fe(rewrite, 6), fe(report, 5))
for n in (30, 40, 50):
    compare(f"nDCG@10, hybrid against embedding, {n} candidates", ndcg(f"hybrid {n}, rewriting"), ndcg(f"embedding {n}, rewriting"))
    compare(f"FE@6, hybrid against embedding, {n} candidates", fe(f"hybrid {n}, rewriting", 6), fe(f"embedding {n}, rewriting", 6))
for n in (40, 50):
    compare(f"nDCG@10, hybrid {n} against hybrid 30", ndcg(f"hybrid {n}, rewriting"), ndcg(hybrid))
compare("nDCG@10, hybrid 30 with rewriting against the report's D", ndcg(hybrid), ndcg(report))
compare("FE, hybrid 30 with rewriting and 6 passages against the report's D", fe(hybrid, 6), fe(report, 5))

print(f"\nInput tokens of one question (rewriting call and answer call), at {CHARS_PER_TOKEN} characters a token, passages not cut:")


def block(place, c):  # the layout of the application's _format_contexts
    page = [f"Trang: {c['page']}"] if c.get("page") is not None else []
    return "\n".join([f"[S{place}]", f"Tài liệu: {c['file_name']}", "Mã tài liệu: " + "0" * 36, f"Đoạn: {c['chunk_index']}",
                      "Độ tương đồng: 0.1234", *page, "Nội dung: " + c["text"]])


print(f"  instructions: rewriting {len(REWRITE_INSTRUCTION + REWRITE_FORMAT) / CHARS_PER_TOKEN:.0f}, answer {len(DEFAULT_INSTRUCTION) / CHARS_PER_TOKEN:.0f}")
for name in (rewrite, hybrid):
    for k in (5, 6, 7, 10):
        size = [(len(REWRITE_INSTRUCTION + REWRITE_FORMAT + json.dumps(typed[q], ensure_ascii=False))
                 + len(answer_prompt(DEFAULT_INSTRUCTION, "\n\n".join(block(i, chunks[c]) for i, c in enumerate(ranked[name][q][:k], 1)),
                                     "\n".join(r["queries"])))) / CHARS_PER_TOKEN for q, r in runs[name].items()]
        print(f"  {name}, {k} passages: median {st.median(size):.0f}, longest {max(size):.0f}, over {LIMIT}: {sum(s > LIMIT for s in size)} of {len(size)}")

print("\nVPS CPU, ten questions, 30 candidates, rewriting, median ms (the rewriting call is not included):")
for kind, name in (("embedding", rewrite), ("hybrid", hybrid)):
    rows = [json.loads(line) for line in open(HERE / f"results/candidates/vps-{kind}-30-rewrite/D-cpu.jsonl", encoding="utf-8")]
    ms, middle = [r["ms"] for r in rows], lambda f: st.median(map(f, ms))
    same = sum({c for c, _ in r["ranked"][:6]} == set(ranked[name][r["question_id"]][:6]) for r in rows)
    print(f"  {kind}: total {middle(lambda m: m['total']):.0f}, reranking {middle(lambda m: m['rerank']):.0f}, search without the two models "
          f"{middle(lambda m: m['total'] - m['embed'] - m['rerank']):.0f}; same first six passages as on the GPU: {same} of {len(rows)}")
