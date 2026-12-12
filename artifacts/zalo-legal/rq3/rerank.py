#!/usr/bin/env python3
"""RQ3 step 3: rerank the top 30 of a pools file with a fine-tuned folder or a public code, write a ranking for eval/score.py.

  python rerank.py --model bgererank|<folder> --pools-file pools/pools-dev.jsonl --dataset-root /tmp/zalo-dev --out run.jsonl
  --latency N: instead, time N questions one at a time (30 pairs per call, as in deployment), write ms to --out (json)
  --maxp: a passage longer than the pair limit is cut into windows overlapping by half, scored as max over windows
"""
import argparse
import json
import statistics
import sys
from time import perf_counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "rq1"))
import torch  # noqa: E402
from sentence_transformers import CrossEncoder  # noqa: E402

from run import Z, load, rerank, setup_inference  # noqa: E402


def load_ce(model, device, max_len=None):
    """Public code from Z.RERANKERS (pinned revision) or a local folder; fp16 on cuda, as in RQ1. Scores are raw logits:
    the default sigmoid of single-label rerankers (aiteamrr, bgererank) saturates in fp16 and ties candidates."""
    pin, max_len = Z.RERANKERS.get(model), max_len or Z.RERANK_MAX_LENGTH
    kw = dict(max_length=max_len, device=device, activation_fn=torch.nn.Identity())
    ce = CrossEncoder(pin["name"], revision=pin["revision"], **kw) if pin else CrossEncoder(model, **kw)
    ce.model.eval()
    if device == "cuda":
        ce.model.half()
    return ce


def rerank_pools(ce, pool_rows, data):
    """Top 30 of each pool reranked (methods/rerank.py), rest of the pool after them. Returns (rankings, scores)."""
    base = {r["query_id"]: r["ranked"] for r in pool_rows}
    queries = [q for q in data["queries"] if q["query_id"] in base]
    ranked, _, _, _, scores = rerank.rerank_candidates(base, data["docs"], queries, data["evidence"], ce, Z.CANDIDATE_K, include_scores=True)
    return ranked, scores


def score_question(ce, q, passages, max_len, maxp):
    """One predict call for a question's candidates. maxp: MaxP (Dai & Callan 2019), windows of the passage that fit the
    pair limit, overlapping by half; a candidate's score is its best window."""
    pairs, owner = [(q, p) for p in passages], list(range(len(passages)))
    if maxp:
        tok = ce.tokenizer
        budget = max_len - len(tok(q, add_special_tokens=False)["input_ids"]) - 4  # 4 = <s> </s></s> </s>
        pairs, owner, h = [], [], budget // 2
        for j, p in enumerate(passages):
            ids = tok(p, add_special_tokens=False)["input_ids"]
            for s in range(0, len(ids) - budget + h, h) if len(ids) > budget else [0]:
                pairs.append((q, tok.decode(ids[s:s + budget]) if len(ids) > budget else p))
                owner.append(j)
    raw = ce.predict(pairs, batch_size=32, show_progress_bar=False)
    best = [float("-inf")] * len(passages)
    for j, v in zip(owner, raw):
        best[j] = max(best[j], float(v))
    return best, len(pairs)


def rerank_maxp(ce, pool_rows, data, max_len):
    """Same output as rerank_pools; exact score ties keep pool order."""
    text = {d["_id"]: d["text"] for d in data["docs"]}
    qtext = {q["query_id"]: q["text"] for q in data["queries"]}
    ranked, scores = {}, {}
    for r in pool_rows:
        q, cands = r["query_id"], r["ranked"][: Z.CANDIDATE_K]
        best, _ = score_question(ce, qtext[q], [text[c] for c in cands], max_len, True)
        order = sorted(range(len(cands)), key=lambda i: (-best[i], i))
        ranked[q] = [cands[i] for i in order] + [c for c in r["ranked"] if c not in set(cands)]
        scores[q] = dict(zip(cands, best))
    return ranked, scores


def latency(ce, pool_rows, data, n, device, max_len, maxp=False):
    """Per-question wall time of scoring its top 30 in one predict call, after 3 warm-up questions."""
    text = {d["_id"]: d["text"] for d in data["docs"]}
    qtext = {q["query_id"]: q["text"] for q in data["queries"]}
    ms, npairs = [], []
    for i, r in enumerate(pool_rows[: n + 3]):
        passages = [text[c] for c in r["ranked"][: Z.CANDIDATE_K]]
        if device == "cuda":
            torch.cuda.synchronize()
        t = perf_counter()
        npairs.append(score_question(ce, qtext[r["query_id"]], passages, max_len, maxp)[1])
        if device == "cuda":
            torch.cuda.synchronize()
        if i >= 3:
            ms.append((perf_counter() - t) * 1000)
    ms.sort()
    return {"n": len(ms), "maxp": maxp, "pairs_per_question_mean": statistics.fmean(npairs[3:]), "median_ms": statistics.median(ms), "p95_ms": ms[int(0.95 * (len(ms) - 1))], "mean_ms": statistics.fmean(ms),
            "params_m": round(sum(p.numel() for p in ce.model.parameters()) / 1e6, 1), "device": device,
            "dtype": str(next(ce.model.parameters()).dtype), "torch_threads": torch.get_num_threads(),
            "cpu": next((l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name")), None),
            "gpu": torch.cuda.get_device_name() if device == "cuda" else None}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", required=True)
    ap.add_argument("--pools-file", type=Path, required=True)
    ap.add_argument("--dataset-root", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--device", choices=["auto", "cuda", "cpu"], default="auto")
    ap.add_argument("--max-len", type=int, help="pair token limit (default Z.RERANK_MAX_LENGTH = 512; ablation only)")
    ap.add_argument("--maxp", action="store_true", help="score long passages as max over half-overlapping windows")
    ap.add_argument("--latency", type=int, default=0, help="time this many questions instead of ranking all")
    args = ap.parse_args()
    device = setup_inference(args.device)["device"]
    max_len = args.max_len or Z.RERANK_MAX_LENGTH
    rows = [json.loads(l) for l in args.pools_file.read_text(encoding="utf-8").splitlines() if l]
    if args.latency:
        r = {"model": args.model, "max_len": max_len, **latency(load_ce(args.model, device, max_len), rows, load(args.dataset_root),
                                                                args.latency, device, max_len, args.maxp)}
        args.out.write_text(json.dumps(r, indent=1))
        print(r)
        return
    ce, data = load_ce(args.model, device, max_len), load(args.dataset_root)
    ranked, scores = rerank_maxp(ce, rows, data, max_len) if args.maxp else rerank_pools(ce, rows, data)
    with args.out.open("w", encoding="utf-8") as f:
        for r in rows:
            q = r["query_id"]
            top5 = {c: scores[q][c] for c in ranked[q][:5]}
            f.write(json.dumps({"query_id": q, "ranked": ranked[q], "scores": top5}) + "\n")
    print("wrote", args.out, len(rows), "questions")


if __name__ == "__main__":
    main()
