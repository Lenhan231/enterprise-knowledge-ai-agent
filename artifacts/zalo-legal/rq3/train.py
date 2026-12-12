#!/usr/bin/env python3
"""RQ3 step 2: fine-tune a cross-encoder on train pools, pick the epoch on dev by nDCG@10 (tie: full_evidence@5), never read test.

  python train.py --pools pools/ --train-root /tmp/zalo-train --dev-root /tmp/zalo-dev --base bgererank --seed 42 --out run42/
Positives = gold articles of a train question; negatives = its top-30 pool minus gold, minus identical-text copies of gold
(../dups.py), minus the first --skip-top ranks.
Plain loop (not CrossEncoderTrainer): per-epoch negative resampling and per-epoch dev scoring need control of epoch boundaries,
which the Trainer does not give (it shuffles one fixed dataset).
Each question is one group (its gold + sampled negatives); a step takes --batch // (1 + --neg-per-query) groups, so every loss
sees the same batches. Losses (ablations, README):
  bce      binary cross-entropy per pair (BinaryCrossEntropyLoss);
  listnet  softmax over the group, target = gold share (ListNet, arXiv 2608.09650);
  distill  softmax over the group, target = softmax of a teacher reranker's scores on the same pairs (--teacher; arXiv 2507.08336);
  lambda   LambdaRank: logistic loss on every (gold, negative) pair of the group, weighted by |delta nDCG| of swapping the
           two at their current ranks in the group (Burges 2006), so mistakes near the top cost most. Targets nDCG@10.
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

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from dups import canonical  # noqa: E402

read = lambda p: [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l]


def dev_score(ce, rows, data, cuda):
    with torch.autocast("cuda", dtype=torch.float16, enabled=cuda):
        ranked, scores = rerank_pools(ce, rows, data)
    qids = [r["query_id"] for r in rows]
    per = [query_metrics(ranked[q], {c: scores[q][c] for c in ranked[q][:5]}, data["qrels"][q], data["evidence"][q]) for q in qids]
    return {"full_evidence_questions": int(sum(p["full_evidence@5"] for p in per)), "n": len(qids),
            "full_evidence@5": float(np.mean([p["full_evidence@5"] for p in per])), "ndcg@10": float(np.mean([p["ndcg@10"] for p in per]))}


def lambda_loss(scores, labels):
    """LambdaRank on one group. rank = position by current score (1 = best); swapping gold i and negative j changes
    nDCG by |1/log2(1+r_i) - 1/log2(1+r_j)| / IDCG; each pair's logistic loss is weighted by that amount."""
    rank = torch.empty_like(scores).scatter_(0, scores.detach().argsort(descending=True),
                                              torch.arange(1, len(scores) + 1, device=scores.device, dtype=scores.dtype))
    disc = 1.0 / torch.log2(1.0 + rank)
    pos, neg = labels > 0, labels == 0
    idcg = (1.0 / torch.log2(torch.arange(2, int(pos.sum()) + 2, device=scores.device, dtype=scores.dtype))).sum()
    w = (disc[pos][:, None] - disc[neg][None, :]).abs() / idcg
    return (w * torch.nn.functional.softplus(scores[neg][None, :] - scores[pos][:, None])).sum()


def teacher_scores(args, tpools, train, qtext, dtext, device):
    """Teacher reranker scores for every train question's gold + top-30 pool, computed once and cached next to the pools."""
    cache = args.pools / f"teacher-{Path(args.teacher).name}-logit-train{'-limit' + str(args.limit_queries) if args.limit_queries else ''}.json"
    if cache.exists():
        return json.loads(cache.read_text(encoding="utf-8"))
    from rerank import load_ce

    t = load_ce(args.teacher, device)
    pairs = [(r["query_id"], d) for r in tpools
             for d in dict.fromkeys(sorted(train["qrels"][r["query_id"]]) + r["ranked"][: Z.CANDIDATE_K])]
    raw = t.predict([(qtext[q], dtext[d]) for q, d in pairs], batch_size=Z.RERANK_BATCH_SIZE * 4, show_progress_bar=False)
    out = {}
    for (q, d), v in zip(pairs, raw):
        out.setdefault(q, {})[d] = float(v)
    cache.write_text(json.dumps(out) + "\n", encoding="utf-8")
    del t
    return out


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
    ap.add_argument("--epochs", type=int, default=5, help="maximum; early stopping usually ends sooner")
    ap.add_argument("--patience", type=int, default=1, help="stop after this many epochs without a better dev score")
    ap.add_argument("--lr", type=float, default=2e-5)
    ap.add_argument("--batch", type=int, default=16)
    ap.add_argument("--max-len", type=int, default=512)
    ap.add_argument("--loss", choices=["bce", "listnet", "distill", "lambda"], default="bce")
    ap.add_argument("--teacher", help="--loss distill: teacher = public code in Z.RERANKERS or a fine-tuned folder (scores cached in --pools)")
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
    canon = canonical(train["docs"])  # an identical-text copy of a gold article is never a negative (../dups.py)
    tpools = read(args.pools / "pools-train.jsonl")[: args.limit_queries or None]
    dpools = read(args.pools / "pools-dev.jsonl")[: args.limit_queries or None]
    qtext = {q["query_id"]: q["text"] for q in train["queries"]}
    dtext = {d["_id"]: d["text"] for d in train["docs"]}

    m = Z.RERANKERS[args.base]
    ce = CrossEncoder(m["name"], revision=m["revision"], num_labels=1, max_length=args.max_len, device=device,
                    activation_fn=torch.nn.Identity())  # logits: fp16 sigmoid ties candidates on dev
    model, tok = ce.model, ce.tokenizer
    if args.grad_ckpt:
        model.gradient_checkpointing_enable()
    if (args.loss == "distill") != bool(args.teacher):
        ap.error("--teacher is required with --loss distill and only then")
    teacher = teacher_scores(args, tpools, train, qtext, dtext, device) if args.teacher else None
    per_group = 1 + args.neg_per_query
    groups_per_step = max(1, args.batch // per_group)
    steps = args.epochs * -(-len(tpools) // groups_per_step)
    opt = torch.optim.AdamW(model.parameters(), lr=args.lr, weight_decay=0.01)
    sched = transformers.get_linear_schedule_with_warmup(opt, int(0.1 * steps), steps)
    scaler = torch.amp.GradScaler(enabled=cuda)

    log = {"args": {k: str(v) if isinstance(v, Path) else v for k, v in vars(args).items()}, "base": m,
           "teacher": Z.RERANKERS.get(args.teacher, args.teacher), "groups_per_step": groups_per_step,
           "versions": {"sentence_transformers": sentence_transformers.__version__, "transformers": transformers.__version__,
                        "torch": torch.__version__}, "training_api": f"manual loop, {args.loss}, AdamW, linear warmup 10%",
           "epochs": []}
    log["dev_before_training"] = dev_score(ce, dpools, dev, cuda)
    print("dev before training", log["dev_before_training"], flush=True)
    best = None
    for epoch in range(1, args.epochs + 1):
        rng = random.Random(args.seed + epoch)
        groups = []
        for r in tpools:
            q, gold = r["query_id"], train["qrels"][r["query_id"]]
            gold_c = {canon[g] for g in gold}
            cand = [d for i, d in enumerate(r["ranked"][: Z.CANDIDATE_K]) if i >= args.skip_top and canon[d] not in gold_c]
            docs = sorted(gold) + rng.sample(cand, min(args.neg_per_query, len(cand)))
            groups.append((q, docs, [1.0] * len(gold) + [0.0] * (len(docs) - len(gold))))
        rng.shuffle(groups)
        model.train()
        total, n_pairs = 0.0, 0
        for i in range(0, len(groups), groups_per_step):
            b = groups[i : i + groups_per_step]
            pairs = [(q, d) for q, docs, _ in b for d in docs]
            enc = tok([qtext[q] for q, _ in pairs], [dtext[d] for _, d in pairs], padding=True, truncation=True,
                      max_length=args.max_len, return_tensors="pt").to(device)
            with torch.autocast("cuda", dtype=torch.float16, enabled=cuda):
                logits = model(**enc).logits.squeeze(-1).float()
            if args.loss == "bce":
                y = torch.tensor([v for *_, ys in b for v in ys], device=device)
                loss = torch.nn.functional.binary_cross_entropy_with_logits(logits, y)
            else:
                losses, at = [], 0
                for q, docs, ys in b:
                    lg = logits[at : at + len(docs)]
                    at += len(docs)
                    if args.loss == "lambda":
                        losses.append(lambda_loss(lg, torch.tensor(ys, device=device)))
                        continue
                    if args.loss == "listnet":
                        target = torch.tensor(ys, device=device) / sum(ys)
                    else:
                        target = torch.softmax(torch.tensor([teacher[q][d] for d in docs], device=device), 0)
                    losses.append(-(target * torch.log_softmax(lg, 0)).sum())
                loss = torch.stack(losses).mean()
            opt.zero_grad()
            scaler.scale(loss).backward()
            scaler.unscale_(opt)
            torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
            scaler.step(opt)
            scaler.update()
            sched.step()
            total += loss.item() * len(pairs)
            n_pairs += len(pairs)
        model.eval()
        d = dev_score(ce, dpools, dev, cuda)
        log["epochs"].append({"epoch": epoch, "train_loss": total / n_pairs, "n_pairs": n_pairs, "dev": d})
        print("epoch", epoch, log["epochs"][-1], flush=True)
        if best is None or (d["ndcg@10"], d["full_evidence@5"]) > (best["dev"]["ndcg@10"], best["dev"]["full_evidence@5"]):
            best = log["epochs"][-1]
            ce.save_pretrained(str(args.out / "best"))
        elif epoch - best["epoch"] >= args.patience:
            log["stopped_early_after_epoch"] = epoch
            print("early stop: no dev gain for", args.patience, "epoch(s)", flush=True)
            break
    log["chosen_epoch"] = best["epoch"]
    log["seconds"] = round(perf_counter() - t0, 1)
    log["peak_gpu_mb"] = round(torch.cuda.max_memory_allocated() / 2**20, 1) if cuda else None
    (args.out / "train_log.json").write_text(json.dumps(log, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
