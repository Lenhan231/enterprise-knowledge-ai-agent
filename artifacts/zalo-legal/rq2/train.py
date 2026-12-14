#!/usr/bin/env python3
"""Fine-tune one base model with Cached MNRL on mined negatives; dev score after every epoch, early stopping on dev
nDCG@10, keep the best epoch (README.md, "Train" and "Thay đổi sau khi chạy").

  python train.py --model aiteam --train-root /tmp/zalo-train --negatives negatives.jsonl --out /tmp/ckpt \
      --dev-root /tmp/zalo-dev --split split.json --dev-out dev/ --cache c --emb-cache c --lr 2e-5 --seed 42
"""
from __future__ import annotations

import argparse
import math
from pathlib import Path
from time import perf_counter

import common as C
import evaluate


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


def best_and_stop(results: dict, labels: list[str], patience: int) -> tuple[str, bool]:
    """labels = fine-tuned epochs so far, in order. Best by evaluate.select (dev nDCG@10, tie FE@5, then earlier);
    stop once `patience` epochs have passed without a better one (as rq3/train.py)."""
    best = evaluate.select(results, labels)
    return best, len(labels) - 1 - labels.index(best) >= patience


def run(cfg, train_root: Path, negatives: Path, out: Path, device: str, ev, epochs: int = C.EPOCHS,
        lr: float | None = None, seed: int = C.SEED, patience: int = C.PATIENCE, mini_batch: int | None = None):
    """ev: evaluate.DevEval on dev. Scores the base model, then every epoch; keeps only the best epoch's folder."""
    import gc
    import shutil

    import torch
    from datasets import Dataset
    from sentence_transformers import (SentenceTransformer, SentenceTransformerTrainer,
                                       SentenceTransformerTrainingArguments)
    from sentence_transformers.losses import CachedMultipleNegativesRankingLoss
    from sentence_transformers.training_args import BatchSamplers
    from transformers import TrainerCallback, set_seed

    lr, mini_batch = lr or cfg["lr"], mini_batch or cfg["mini_batch"]
    base = C.load_model(cfg, device)
    ev("base", base, None)
    del base
    gc.collect()
    set_seed(seed)
    data = C.load(train_root)
    ds = Dataset.from_dict(build_rows(C.jsonl(negatives), data["docs"], data["queries"], cfg))
    model = SentenceTransformer(cfg["name"], revision=cfg["revision"], device=device)
    model.max_seq_length = cfg["max_len"]
    loss = CachedMultipleNegativesRankingLoss(model, scale=C.SCALE, mini_batch_size=mini_batch)
    n_gpu = torch.cuda.device_count() if device == "cuda" else 1
    total = epochs * math.ceil(len(ds) / C.BATCH)  # optimizer steps of the full schedule at global batch C.BATCH
    args = SentenceTransformerTrainingArguments(
        output_dir=str(out), num_train_epochs=epochs, per_device_train_batch_size=C.per_device_batch(n_gpu),
        learning_rate=lr, warmup_steps=int(C.WARMUP * total), weight_decay=C.WEIGHT_DECAY, fp16=device == "cuda",
        batch_sampler=BatchSamplers.NO_DUPLICATES, save_strategy="no", logging_steps=10,
        seed=seed, data_seed=seed, report_to="none", use_cpu=device == "cpu")

    epoch_seconds = []  # wall time per epoch: training part, then dev eval (pair mode vs DataParallel)

    class DevEarlyStop(TrainerCallback):
        def on_epoch_begin(self, args, state, control, **kw):
            self.t = perf_counter()

        def on_train_begin(self, args, state, control, **kw):  # fail in minutes, not after hours, if batch/steps drift
            assert state.max_steps == total, ("global batch is not", C.BATCH, state.max_steps, total)

        def on_epoch_end(self, args, state, control, model=None, **kw):
            label = f"ep{len(ev.labels)}"  # ev.labels = base, ep1, ...
            t_eval = perf_counter()
            path = out / label
            model.save(str(path))
            m = C.load_model(cfg, device, str(path))  # scored exactly as a reloaded FP16 checkpoint
            ev(label, m, str(path))
            del m
            gc.collect()
            if device == "cuda":
                torch.cuda.empty_cache()
            epoch_seconds.append({"epoch": label, "train": round(t_eval - self.t, 1), "dev_eval": round(perf_counter() - t_eval, 1)})
            print("epoch seconds", epoch_seconds[-1], flush=True)
            best, stop = best_and_stop(ev.results, ev.labels[1:], patience)
            for l in ev.labels[1:]:
                if l != best and (out / l).exists():
                    shutil.rmtree(out / l)
            if stop:
                print("early stop: no dev nDCG@10 gain for", patience, "epoch(s); best", best, flush=True)
                control.should_training_stop = True

    if device == "cuda":
        torch.cuda.reset_peak_memory_stats()
    t = perf_counter()
    trainer = SentenceTransformerTrainer(model=model, args=args, train_dataset=ds, loss=loss, callbacks=[DevEarlyStop()])
    trainer.train()
    secs = perf_counter() - t
    import sentence_transformers
    import transformers
    ft = ev.labels[1:]
    best, _ = best_and_stop(ev.results, ft, patience)
    stats = {"model": cfg["name"], "revision": cfg["revision"], "rows": len(ds), "max_epochs": epochs,
             "epochs_run": len(ft), "patience": patience, "chosen_epoch": best, "global_batch": C.BATCH, "n_gpu": n_gpu,
             "per_device_batch": C.per_device_batch(n_gpu), "lr": lr, "warmup_steps": int(C.WARMUP * total),
             "planned_steps": total, "steps": trainer.state.global_step, "weight_decay": C.WEIGHT_DECAY,
             "scale": C.SCALE, "mini_batch": mini_batch, "max_len": cfg["max_len"], "fp16": device == "cuda",
             "seed": seed, "train_seconds_incl_dev_eval": round(secs, 1), "epoch_seconds": epoch_seconds, "peak_gpu_mb": C.peak_mb(),
             "gpus": [torch.cuda.get_device_name(i) for i in range(n_gpu)] if device == "cuda" else None,
             "versions": {"sentence_transformers": sentence_transformers.__version__,
                          "transformers": transformers.__version__, "torch": torch.__version__},
             "log_history": trainer.state.log_history}
    C.write_json(out / "train_stats.json", stats)
    ev.summary({"train": {k: v for k, v in stats.items() if k != "log_history"}})
    print("train", {k: v for k, v in stats.items() if k != "log_history"}, flush=True)
    return stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", choices=sorted(C.MODELS), required=True)
    ap.add_argument("--train-root", type=Path, required=True)
    ap.add_argument("--negatives", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True, help="epoch folders (only the best kept) + train_stats.json")
    ap.add_argument("--dev-root", type=Path, required=True)
    ap.add_argument("--split", type=Path, required=True)
    ap.add_argument("--dev-out", type=Path, required=True, help="dev rankings, scores, dev_metrics.json")
    ap.add_argument("--cache", type=Path, help="folder for the BM25 dev pickle")
    ap.add_argument("--emb-cache", type=Path, help="folder of base corpus vectors (written by mine.py)")
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--epochs", type=int, default=C.EPOCHS, help="maximum; early stopping usually ends sooner")
    ap.add_argument("--patience", type=int, default=C.PATIENCE)
    ap.add_argument("--lr", type=float, help="default: per-model value in common.HP")
    ap.add_argument("--seed", type=int, default=C.SEED)
    ap.add_argument("--mini-batch", type=int, help="Cached MNRL chunk; default common.HP")
    a = ap.parse_args()
    cfg = C.MODELS[a.model]
    ev = evaluate.DevEval(cfg, a.model, a.dev_root, a.split, a.dev_out, a.device, a.cache, a.emb_cache)
    run(cfg, a.train_root, a.negatives, a.out, a.device, ev, a.epochs, a.lr, a.seed, a.patience, a.mini_batch)


if __name__ == "__main__":
    main()
