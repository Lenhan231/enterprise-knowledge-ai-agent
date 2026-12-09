"""Style measures that the four-criterion rubric does not capture, computed on answers that are not refusals:
mean word count, share of answer 4-grams copied verbatim from the gold context, and answers of six words or fewer.

python -m evaluation.style_metrics --data validation.jsonl --run "Qwen FT=finetuned.jsonl" [--run ...]
The gold answers themselves are always reported as the first row."""
import argparse
import json
import re

from config import INSUFFICIENT_ANSWER

CITATION = re.compile(r"\[S\d+\]")


def words(text):
    return re.findall(r"\w+", text.lower())


def ngrams(tokens, n=4):
    return {tuple(tokens[i:i + n]) for i in range(len(tokens) - n + 1)}


def context_text(sample):
    """Chunk bodies only: the production headers (Tài liệu, Mã tài liệu, ...) are not source text."""
    return " ".join(chunk["text"].split("Nội dung:", 1)[-1] for chunk in sample["context"])


def measure(answers, samples):
    """answers: id -> raw answer. Refusals (the standard refusal sentence) are left out."""
    counts, copied, short = [], [], 0
    for sample_id, answer in answers.items():
        if INSUFFICIENT_ANSWER in answer:
            continue
        tokens = words(CITATION.sub("", answer))
        grams = ngrams(tokens)
        source = ngrams(words(context_text(samples[sample_id])))
        counts.append(len(tokens))
        copied.append(len(grams & source) / len(grams) if grams else 1.0)
        short += len(tokens) <= 6
    n = len(counts)
    return {"n": n, "mean_words": sum(counts) / n if n else None,
            "copy_4gram": sum(copied) / n if n else None, "six_words_or_fewer": short}


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", required=True)
    parser.add_argument("--run", action="append", default=[], help="NAME=path to a generation jsonl")
    args = parser.parse_args(argv)
    samples = {s["id"]: s for s in map(json.loads, open(args.data, encoding="utf-8"))}
    runs = [("gold", {i: s["answer"] for i, s in samples.items()})]
    for item in args.run:
        name, path = item.split("=", 1)
        runs.append((name, {r["id"]: r["answer"] for r in map(json.loads, open(path, encoding="utf-8"))}))
    for name, answers in runs:
        print(json.dumps({"run": name, **measure(answers, samples)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
