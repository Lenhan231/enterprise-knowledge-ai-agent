#!/usr/bin/env python3
"""RQ5 part 2: what main's rewrite switch turns every question into, saved once so all later runs use the same text.

  GROQ_API_KEY=... python rewrite.py --src prod-src/src --questions questions.csv --out questions-rewritten.csv

Calls main's own RAGService._search_questions with the switch on and the default instruction. That method searches the
typed question when the model fails or answers badly; here a failed call stops the script instead, so a rate limit
cannot pass for "rewriting did not help". Rerun to continue: finished questions are kept. Give the output to
run_retrieval.py --questions, with --configs set to the chosen one.
"""
import argparse
import csv
import json
import os
import sys
from pathlib import Path
from time import perf_counter

FIELDS = ["question_id", "question", "asker_role", "type", "doc_ids", "queries", "fallback", "llm_ms", "model"]


class Recorder:
    """Passes calls to the real model and keeps the outcome that _search_questions would hide."""

    def __init__(self, llm):
        self.llm, self.model_name, self.error, self.raw, self.ms = llm, llm.model_name, None, None, 0.0

    def generate(self, prompt, **options):
        self.error = self.raw = None
        started = perf_counter()
        try:
            self.raw = self.llm.generate(prompt, **options)
            return self.raw
        except Exception as error:
            self.error = error
            raise
        finally:
            self.ms = (perf_counter() - started) * 1e3


def rewrite(service, question):
    queries = service._search_questions(question)
    if service.llm.error is not None or service.llm.raw is None:
        raise SystemExit(f"The model call failed ({type(service.llm.error).__name__}); run again later to continue")
    try:
        valid = bool(json.loads(service.llm.raw)["questions"])
    except (ValueError, KeyError, TypeError):
        valid = False
    return queries or [question], not valid  # as in production: no usable plan means the typed question is searched


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("--src", "--questions", "--out"):
        ap.add_argument(name, required=True)
    args = ap.parse_args()
    os.environ.update(DATABASE_URL="", RETRIEVAL_SERVICE_URL="")
    sys.path.insert(0, args.src)
    from core.agents.knowledge.rag_service import RAGService
    from core.database import search_settings
    from core.llm.groq_provider import GroqProvider
    search_settings._saved = lambda: {"rewrite_question": True}  # the administrator's switch, everything else default
    service = RAGService(retrieval_service=object(), llm=Recorder(GroqProvider()))
    done = {r["question_id"] for r in csv.DictReader(open(args.out, encoding="utf-8"))} if Path(args.out).exists() else set()
    with open(args.out, "a", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, FIELDS, extrasaction="ignore", restval="")
        if not done:
            w.writeheader()
        for q in csv.DictReader(open(args.questions, encoding="utf-8-sig")):
            if q["question_id"] in done:
                continue
            queries, fallback = rewrite(service, q["question"])
            w.writerow({**q, "queries": json.dumps(queries, ensure_ascii=False), "fallback": int(fallback),
                        "llm_ms": round(service.llm.ms), "model": service.llm.model_name})
            f.flush()
            print(q["question_id"], q["question"], "->", queries, flush=True)


if __name__ == "__main__":
    main()
