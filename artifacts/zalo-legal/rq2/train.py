#!/usr/bin/env python3
"""Fine-tune one base model with Cached MNRL on mined negatives; one checkpoint per epoch (README.md, "Train").

  python train.py --model bgem3 --train-root /tmp/zalo-train --negatives negatives.jsonl --out /tmp/ckpt-bgem3
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path
from time import perf_counter

import common as C


def build_rows(neg_rows, docs, queries, cfg):
    text = {d["_id"]: d["text"] for d in docs}
    qtext = {q["query_id"]: q["text"] for q in queries}
    cols = {"anchor": [], "positive": [], **{f"negative_{i + 1}": [] for i in range(C.N_NEG)}}
    for r in neg_rows:
        assert r["positive_id"] not in r["negative_ids"] and len(r["negative_ids"]) == C.N_NEG
        cols["anchor"].append(cfg["qp"] + qtext[r["query_id"]])
        cols["positive"].append(cfg["dp"] + text[r["positive_id"]])
        for i, n in enumerate(r["negative_ids"]):
            cols[f"negative_{i + 1}"].append(cfg["dp"] + text[n])
    return cols


def run(cfg, train_root: Path, negatives: Path, out: Path, device: str, epochs: int = C.EPOCHS):
    import torch
    from datasets import Dataset
    from sentence_transformers import (SentenceTransformer, SentenceTransformerTrainer,
                                       SentenceTransformerTrainingArguments)
    from sentence_transformers.losses import CachedMultipleNegativesRankingLoss
    from sentence_transformers.training_args import BatchSamplers
    from transformers import set_seed

    set_seed(C.SEED)
    data = C.load(train_root)
    ds = Dataset.from_dict(build_rows(C.jsonl(negatives), data["docs"], data["queries"], cfg))
    model = SentenceTransformer(cfg["name"], revision=cfg["revision"], device=device)
    model.max_seq_length = cfg["max_len"]
    loss = CachedMultipleNegativesRankingLoss(model, scale=C.SCALE, mini_batch_size=cfg["mini_batch"])
    total = epochs * math.ceil(len(ds) / C.BATCH)
    args = SentenceTransformerTrainingArguments(
        output_dir=str(out), num_train_epochs=epochs, per_device_train_batch_size=C.BATCH, learning_rate=cfg["lr"],
        warmup_steps=int(C.WARMUP * total), weight_decay=C.WEIGHT_DECAY, fp16=device == "cuda",
        batch_sampler=BatchSamplers.NO_DUPLICATES, save_strategy="epoch", save_only_model=True, logging_steps=10,
        seed=C.SEED, data_seed=C.SEED, report_to="none", use_cpu=device == "cpu")
    if device == "cuda":
        torch.cuda.reset_peak_memory_stats()
    t = perf_counter()
    trainer = SentenceTransformerTrainer(model=model, args=args, train_dataset=ds, loss=loss)
    trainer.train()
    secs = perf_counter() - t
    ckpts = sorted((str(p) for p in out.glob("checkpoint-*")), key=lambda p: int(p.rsplit("-", 1)[1]))
    assert len(ckpts) == epochs, ckpts
    import sentence_transformers
    import transformers
    stats = {"model": cfg["name"], "revision": cfg["revision"], "rows": len(ds), "epochs": epochs, "batch": C.BATCH,
             "lr": cfg["lr"], "warmup_steps": int(C.WARMUP * total), "planned_steps": total,
             "steps": trainer.state.global_step, "weight_decay": C.WEIGHT_DECAY, "scale": C.SCALE,
             "mini_batch": cfg["mini_batch"], "max_len": cfg["max_len"], "fp16": device == "cuda", "seed": C.SEED,
             "train_seconds": round(secs, 1), "peak_gpu_mb": C.peak_mb(), "checkpoints": ckpts,
             "versions": {"sentence_transformers": sentence_transformers.__version__,
                          "transformers": transformers.__version__, "torch": torch.__version__},
             "log_history": trainer.state.log_history}
    C.write_json(out / "train_stats.json", stats)
    print("train", {k: v for k, v in stats.items() if k != "log_history"}, flush=True)
    return stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", choices=sorted(C.MODELS), required=True)
    ap.add_argument("--train-root", type=Path, required=True)
    ap.add_argument("--negatives", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--epochs", type=int, default=C.EPOCHS, help="smoke only; the plan is 3")
    a = ap.parse_args()
    run(C.MODELS[a.model], a.train_root, a.negatives, a.out, a.device, a.epochs)


if __name__ == "__main__":
    main()
