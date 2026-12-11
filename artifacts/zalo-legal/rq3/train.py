#!/usr/bin/env python3
"""RQ3 step 2: fine-tune a cross-encoder on train pools, pick the epoch on dev, never read test.

  python train.py --pools pools/ --train-root /tmp/zalo-train --dev-root /tmp/zalo-dev --base bgererank --seed 42 --out run42/
Positives = gold articles of a train question; negatives = its top-30 pool minus gold minus the first --skip-top ranks.
Plain loop (not CrossEncoderTrainer): per-epoch negative resampling and per-epoch dev scoring need control of epoch boundaries,
which the Trainer does not give (it shuffles one fixed dataset). Loss = BCE-with-logits, the same as BinaryCrossEntropyLoss.
"""
import argparse
import json
import random
import sys
from pathlib import Path
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "rq1"))
import numpy as np  # noqa: E402
import sentence_transformers  # noqa: E402
import torch  # noqa: E402
import transformers  # noqa: E402
from sentence_transformers import CrossEncoder  # noqa: E402

from rerank import rerank_pools  # noqa: E402
from run import Z, load, query_metrics, setup_inference  # noqa: E402

read = lambda p: [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l]


def dev_score(ce, rows, data, cuda):
    with torch.autocast("cuda", dtype=torch.float16, enabled=cuda):
        ranked, scores = rerank_pools(ce, rows, data)
    qids = [r["query_id"] for r in rows]
    per = [query_metrics(ranked[q], {c: scores[q][c] for c in ranked[q][:5]}, data["qrels"][q], data["evidence"][q]) for q in qids]
    return {"full_evidence_questions": int(sum(p["full_evidence@5"] for p in per)), "n": len(qids),
            "full_evidence@5": float(np.mean([p["full_evidence@5"] for p in per])), "ndcg@10": float(np.mean([p["ndcg@10"] for p in per]))}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pools", type=Path, required=True)
    ap.add_argument("--train-root", type=Path, required=True)
    ap.add_argument("--dev-root", type=Path, required=True)
    ap.add_argument("--base", required=True, choices=list(Z.RERANKERS))
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--neg-per-query", type=int, default=7)
    ap.add_argument("--skip-top", type=int, default=0, help="pool ranks 1..N are never negatives (unlabeled positives)")
    ap.add_argument("--epochs", type=int, default=2)
    ap.add_argument("--lr", type=float, default=2e-5)
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--max-len", type=int, default=512)
    ap.add_argument("--grad-ckpt", action="store_true", help="gradient checkpointing, for the 568M bge reranker on a T4")
    ap.add_argument("--device", choices=["auto", "cuda", "cpu"], default="auto")
    ap.add_argument("--limit-queries", type=int, default=0, help="smoke: first N train and dev questions")
    args = ap.parse_args()

    t0 = perf_counter()
    device = setup_inference(args.device)["device"]
    cuda = device == "cuda"
    args.out.mkdir(parents=True, exist_ok=True)
    random.seed(args.seed)
    torch.manual_seed(args.seed)
    train, dev = load(args.train_root), load(args.dev_root)
    tpools = read(args.pools / "pools-train.jsonl")[: args.limit_queries or None]
    dpools = read(args.pools / "pools-dev.jsonl")[: args.limit_queries or None]
    qtext = {q["query_id"]: q["text"] for q in train["queries"]}
    dtext = {d["_id"]: d["text"] for d in train["docs"]}

    m = Z.RERANKERS[args.base]
    ce = CrossEncoder(m["name"], revision=m["revision"], num_labels=1, max_length=args.max_len, device=device)
    model, tok = ce.model, ce.tokenizer
    if args.grad_ckpt:
        model.gradient_checkpointing_enable()
    n_train = sum(len(train["qrels"][r["query_id"]]) * (1 + args.neg_per_query) for r in tpools)
    steps = args.epochs * -(-n_train // args.batch)
    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=0.01)
    sched = transformers.get_linear_schedule_with_warmup(opt, int(0.1 * steps), steps)
    scaler = torch.amp.GradScaler(enabled=cuda)
    bce = torch.nn.BCEWithLogitsLoss()

    log = {"args": {k: str(v) if isinstance(v, Path) else v for k, v in vars(args).items()}, "base": m,
           "versions": {"sentence_transformers": sentence_transformers.__version__, "transformers": transformers.__version__,
                        "torch": torch.__version__}, "training_api": "manual loop, BCEWithLogitsLoss, AdamW, linear warmup 10%",
           "train_pairs_per_epoch": n_train, "epochs": []}
    log["dev_before_training"] = dev_score(ce, dpools, dev, cuda)
    print("dev before training", log["dev_before_training"], flush=True)
    best = None
    for epoch in range(1, args.epochs + 1):
        rng = random.Random(args.seed + epoch)
        ex = []
        for r in tpools:
            q, gold = r["query_id"], train["qrels"][r["query_id"]]
            cand = [d for i, d in enumerate(r["ranked"][: Z.CANDIDATE_K]) if i >= args.skip_top and d not in gold]
            ex += [(q, d, 1.0) for d in sorted(gold)] + [(q, d, 0.0) for d in rng.sample(cand, min(args.neg_per_query, len(cand)))]
        rng.shuffle(ex)
        model.train()
        total = 0.0
        for i in range(0, len(ex), args.batch):
            b = ex[i : i + args.batch]
            enc = tok([qtext[q] for q, _, _ in b], [dtext[d] for _, d, _ in b], padding=True, truncation=True,
                      max_length=args.max_len, return_tensors="pt").to(device)
            with torch.autocast("cuda", dtype=torch.float16, enabled=cuda):
                logits = model(**enc).logits.squeeze(-1)
            loss = bce(logits.float(), torch.tensor([y for *_, y in b], device=device))
            opt.zero_grad()
            scaler.scale(loss).backward()
            scaler.unscale_(opt)
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            scaler.step(opt)
            scaler.update()
            sched.step()
            total += loss.item() * len(b)
        model.eval()
        d = dev_score(ce, dpools, dev, cuda)
        log["epochs"].append({"epoch": epoch, "train_loss": total / len(ex), "n_examples": len(ex), "dev": d})
        print("epoch", epoch, log["epochs"][-1], flush=True)
        if best is None or (d["full_evidence@5"], d["ndcg@10"]) > (best["dev"]["full_evidence@5"], best["dev"]["ndcg@10"]):
            best = log["epochs"][-1]
            ce.save_pretrained(str(args.out / "best"))
    log["chosen_epoch"] = best["epoch"]
    log["seconds"] = round(perf_counter() - t0, 1)
    log["peak_gpu_mb"] = round(torch.cuda.max_memory_allocated() / 2**20, 1) if cuda else None
    (args.out / "train_log.json").write_text(json.dumps(log, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
