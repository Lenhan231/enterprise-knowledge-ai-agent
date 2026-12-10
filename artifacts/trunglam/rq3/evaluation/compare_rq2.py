"""RQ3 (retrieved top-5) against RQ2 (gold context) on the same 41 questions -> rq3-vs-rq2.txt and -seed44.txt."""
import argparse
import json
import random
from pathlib import Path

import config
from tools.build_context import data, hit

stats = config.rq2("evaluation/stats")
RESAMPLES, SEED = 5000, 42
CRITERIA = stats.CRITERIA
# name, RQ3 prefix, RQ2 score file, RQ2 prefix
CONFIGS = [("Qwen Base", "r3qb", "seed42", "base"), ("Qwen fewshot", "r3qs", "dot2", "fsq"),
           ("Qwen FT (RQ2 s42/RQ3 s44)", "r3qf", "seed42", "ft"), ("Llama Base", "r3lb", "dot2", "basel"),
           ("Llama fewshot", "r3ls", "dot2", "fsl"), ("Llama FT (RQ2 s42/RQ3 s44)", "r3lf", "dot2", "ftl")]
SEED44 = [("Qwen FT", "r3qf", "ft44q"), ("Llama FT", "r3lf", "ft44l")]


def bootstrap_ci(diffs):
    """95% percentile interval. Not rq2 stats.bootstrap_ci: the published numbers draw with rng.choice, not choices."""
    rng = random.Random(SEED)
    means = sorted(sum(rng.choice(diffs) for _ in diffs) / len(diffs) for _ in range(RESAMPLES))
    return means[int(0.025 * RESAMPLES)], means[int(0.975 * RESAMPLES) - 1]


def line(label, criterion, ids, rq3, rq2, prefix3, prefix2):
    new = [rq3[f"{prefix3}:{i}"][criterion] for i in ids]
    old = [rq2[f"{prefix2}:{i}"][criterion] for i in ids]
    diffs = [n - o for n, o in zip(new, old)]
    low, high = bootstrap_ci(diffs)
    wins, losses, p = stats.sign_test(diffs)
    return (f"{label} RQ2 {sum(old) / len(old):.2f} RQ3 {sum(new) / len(new):.2f} diff {sum(diffs) / len(diffs):+.2f} "
            f"CI[{low:+.2f},{high:+.2f}] up{wins}/down{losses} p={p:.3f}")


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python run.py compare", description=__doc__)
    ap.add_argument("--scores", type=Path, required=True, help="directory with the four *-final-scores.json files")
    ap.add_argument("--context", type=Path, required=True, help="rq3-context.jsonl")
    ap.add_argument("--validation-dir", type=Path, required=True, help="RQ2 clean package (validation.metadata.jsonl)")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    def load(name):  # the seed-42 file stores lists in CRITERIA order, the later ones dicts
        scores = json.loads((a.scores / f"{name}-final-scores.json").read_text(encoding="utf-8"))
        return {k: dict(zip(CRITERIA, v)) if isinstance(v, list) else v for k, v in scores.items()}

    rq3 = load("rq3")
    rq2 = {"seed42": load("rq2-gold-qwen2b-seed42"), "dot2": load("rq2-gold-dot2"), "ft44": load("rq2-gold-ft44")}
    context = data.read(a.context, config.CONTEXT_SHA256)
    gold = {m["id"]: m["gold_evidence_ids"]
            for m in data.read(a.validation_dir / "validation.metadata.jsonl", config.METADATA_SHA256)}
    hits = {r["query_id"]: hit([c["chunk_id"] for c in r["top5"]], gold[r["query_id"]]) for r in context}
    ids, kinds = sorted(hits), ("all", "part", "none")  # sorted: the order fixes the bootstrap draws
    groups = {k: [i for i in ids if hits[i] == k] for k in kinds}

    main_out = ["hit@5 of gold evidence: " + ", ".join(f"{k} {len(groups[k])}" for k in kinds) + f" (n={len(ids)})"]
    for name, prefix3, source, prefix2 in CONFIGS:
        for short, criterion in (("fact", "factual_accuracy"), ("comp", "completeness")):
            main_out.append(line(f"{name:<27} {short}", criterion, ids, rq3, rq2[source], prefix3, prefix2))
        main_out.append("   RQ3 acc by hit: " + " ".join(
            f"{k} {sum(rq3[f'{prefix3}:{i}']['factual_accuracy'] for i in groups[k]) / len(groups[k]):.2f}" for k in kinds))
    seed44 = [f"FT seed 44, {len(ids)} câu validation có đáp án; RQ2 = ngữ cảnh gold (đợt 5, trung vị 3 người), "
              "RQ3 = top-5 truy hồi"]
    seed44 += [line(f"{name} {c:<16}", c, ids, rq3, rq2["ft44"], prefix3, prefix2)
               for name, prefix3, prefix2 in SEED44 for c in CRITERIA]
    a.out.mkdir(parents=True, exist_ok=True)
    for name, lines in (("rq3-vs-rq2.txt", main_out), ("rq3-vs-rq2-seed44.txt", seed44)):
        body = ("\n".join(lines) + "\n").encode()
        (a.out / name).write_bytes(body)
        print(name, data.sha(body))
