#!/usr/bin/env python3
"""Whole RQ2 chain on train + dev only: data -> mine -> train (dev eval every epoch, early stop) -> best model saved FP16.

  python pipeline.py --models aiteam --lr 2e-5 --skip-top 3 --seed 42 --work /tmp/rq2 --out /kaggle/working/rq2 [--smoke]
Output folder per run: <out>/<model>-lr<lr>-skip<skip-top>-s<seed>/.
--smoke: same code on a small slice (dev 24 / train 64 questions, their gold + 1.500 other articles, 1 epoch) to catch
library errors in minutes. Smoke numbers mean nothing.
"""
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path
from time import perf_counter

import common as C

PY = sys.executable


def sh(*args):
    print("+", " ".join(map(str, args)), flush=True)
    subprocess.run([PY, *map(str, args)], check=True)


def subset(src: Path, dst: Path, n_queries: int, n_docs: int):
    """First n_queries questions, their gold articles + the first n_docs other articles, same 4-file layout."""
    dst.mkdir(parents=True, exist_ok=True)
    queries = C.jsonl(src / "queries.jsonl")[:n_queries]
    keep_q = {q["query_id"] for q in queries}
    lines = (src / "qrels.tsv").read_text(encoding="utf-8").splitlines()
    qrels = [l for l in lines[1:] if l.split("\t")[0] in keep_q]
    gold = {l.split("\t")[1] for l in qrels}
    docs = C.jsonl(src / "corpus.jsonl")
    docs = [d for d in docs if d["_id"] in gold] + [d for d in docs if d["_id"] not in gold][:n_docs]
    w = lambda name, rows: (dst / name).write_text("".join(C.json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    w("corpus.jsonl", docs)
    w("queries.jsonl", queries)
    w("evidence_bundles.jsonl", [r for r in C.jsonl(src / "evidence_bundles.jsonl") if r["query_id"] in keep_q])
    (dst / "qrels.tsv").write_text("\n".join([lines[0], *qrels]) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", choices=sorted(C.MODELS), required=True)
    ap.add_argument("--work", type=Path, required=True, help="data, caches, checkpoints (not published)")
    ap.add_argument("--out", type=Path, required=True, help="what to keep: metrics, runs, stats, FP16 models")
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--smoke", action="store_true")
    ap.add_argument("--lr", type=float, help="default: per-model value in common.HP")
    ap.add_argument("--skip-top", type=int, default=C.SKIP_TOP)
    ap.add_argument("--seed", type=int, default=C.SEED, help="training seed (split and mining stay at 42)")
    a = ap.parse_args()
    here, w = C.HERE, a.work
    w.mkdir(parents=True, exist_ok=True)
    split = w / "split.json"
    if not split.exists():
        sh(C.ZL / "split.py", split)
    for part in ("dev", "train"):
        if not (w / part / "queries.jsonl").exists():
            sh(C.ZL / "eval" / "dev_data.py", split, w / part, "--part", part)
    dev, train, out, cache = w / "dev", w / "train", a.out, w / "cache"
    epochs = C.EPOCHS
    if a.smoke:
        subset(dev, w / "smoke-dev", 24, 1500)
        subset(train, w / "smoke-train", 64, 1500)
        dev, train, out, cache, epochs = w / "smoke-dev", w / "smoke-train", a.out / "smoke", w / "smoke-cache", 1
    for code in a.models:
        lr = a.lr or C.MODELS[code]["lr"]
        name = f"{code}-lr{lr:g}-skip{a.skip_top}-s{a.seed}"
        o, ck = out / name, w / f"{'smoke-' if a.smoke else ''}ckpt-{name}"
        o.mkdir(parents=True, exist_ok=True)
        times = {}
        t = perf_counter()
        sh(here / "mine.py", "--model", code, "--train-root", train, "--out", o / "negatives.jsonl", "--cache", cache,
           "--emb-cache", cache, "--device", a.device, "--skip-top", a.skip_top)
        times["mine"] = perf_counter() - t
        t = perf_counter()
        sh(here / "train.py", "--model", code, "--train-root", train, "--negatives", o / "negatives.jsonl", "--out", ck,
           "--dev-root", dev, "--split", split, "--dev-out", o / "dev", "--cache", cache, "--emb-cache", cache,
           "--device", a.device, "--epochs", epochs, "--lr", lr, "--seed", a.seed)
        times["train_with_dev_eval"] = perf_counter() - t
        shutil.copy(ck / "train_stats.json", o / "train_stats.json")
        m = C.json.loads((o / "dev" / "dev_metrics.json").read_text(encoding="utf-8"))
        shutil.copy(o / "dev" / "dev_metrics.json", o / "dev_metrics.json")
        model = C.load_model(C.MODELS[code], a.device, m["selection"]["checkpoint"])
        mdir = w / "smoke-model" / name if a.smoke else o / "model"
        model.half().save(str(mdir))  # chosen checkpoint, FP16 safetensors
        del model
        shutil.rmtree(ck)
        t = perf_counter()
        # ms/question as rq3/rerank.py --latency, on this kernel's GPU and its CPU (threads and CPU name recorded)
        for dev_ in dict.fromkeys([a.device, "cpu"]):
            for tag, path in (("base", None), ("ft", mdir)):
                if not a.smoke or tag == "ft":
                    sh(here / "latency.py", "--model", code, *(["--checkpoint", path] if path else []), "--dataset-root", dev,
                       "--split", split, "--n", 5 if a.smoke else 100, "--device", dev_, "--out", o / f"latency_{tag}_{dev_}.json")
        times["latency"] = perf_counter() - t
        import torch
        C.write_json(o / "run_config.json", {
            "model": code, "base": C.MODELS[code], "smoke": a.smoke, "max_epochs": epochs, "patience": C.PATIENCE,
            "global_batch": C.BATCH, "lr": lr, "warmup_ratio": C.WARMUP, "weight_decay": C.WEIGHT_DECAY,
            "scale": C.SCALE, "max_len": C.MAX_LEN, "n_neg": C.N_NEG, "pool": C.POOL, "margin": C.MARGIN,
            "skip_top": a.skip_top, "seed": a.seed, "chosen": m["selection"],
            "step_seconds": {k: round(v, 1) for k, v in times.items()},
            "gpu": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
            "split_counts": C.json.loads(split.read_text(encoding="utf-8"))["counts"]})
        print("DONE", name, m["selection"], {l: (r["dense"]["ndcg@10"], r["hybrid"]["ndcg@10"])
                                            for l, r in m["table"].items()}, flush=True)


if __name__ == "__main__":
    main()
