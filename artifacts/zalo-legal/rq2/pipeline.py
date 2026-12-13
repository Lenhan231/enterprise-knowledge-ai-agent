#!/usr/bin/env python3
"""Whole RQ2 chain on train + dev only: data -> mine -> train (dev eval every epoch, early stop) -> best model saved FP16.

  python pipeline.py --models aiteam --lr 2e-5 --skip-top 3 --seed 42 --work /tmp/rq2 --out /kaggle/working/rq2 [--smoke]
Output folder per run: <out>/<model>-lr<lr>-skip<skip-top>-s<seed>/.
--smoke: same code on a small slice (dev 24 / train 64 questions, their gold + 1.500 other articles, 1 epoch) to catch
library errors in minutes. Smoke numbers mean nothing.
--seeds A B (pair mode, README "Thay đổi sau khi chạy" 2026-12-13): one model, two training seeds in parallel, one GPU
each (CUDA_VISIBLE_DEVICES 0 / 1, all 64 rows of the global batch on it). Data, BM25, base corpus vectors and mining
(none depend on the training seed) are done once first; each cell then runs this script with --negatives, no latency.
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import threading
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


def run_cells(cells: dict[str, tuple[list, dict]]) -> list[str]:
    """Start every cell at once (cmd, env), each output line prefixed by its tag; wait for all. Returns failed tags."""
    def relay(p, tag):
        with p.stdout:
            for line in p.stdout:
                print(f"[{tag}] {line}", end="", flush=True)

    procs, readers = {}, []
    for tag, (cmd, env) in cells.items():
        print("+", tag, " ".join(map(str, cmd)), flush=True)
        p = procs[tag] = subprocess.Popen(list(map(str, cmd)), env=env, stdout=subprocess.PIPE,
                                          stderr=subprocess.STDOUT, text=True, bufsize=1)
        readers.append(threading.Thread(target=relay, args=(p, tag)))
        readers[-1].start()
    for t in readers:
        t.join()
    return [tag for tag, p in procs.items() if p.wait() != 0]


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
    ap.add_argument("--seeds", type=int, nargs=2, help="pair mode: two training seeds, one GPU each, shared prep")
    ap.add_argument("--negatives", type=Path, help="mined once by pair mode: copied with its mine_stats.json, no mining")
    ap.add_argument("--mini-batch", type=int, help="Cached MNRL chunk; default common.HP (pair mode: see README)")
    ap.add_argument("--no-latency", action="store_true")
    a = ap.parse_args()
    assert not a.seeds or len(a.models) == 1, "pair mode takes one model"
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
        if not a.negatives:  # a pair-mode cell reads the slice its parent wrote
            subset(dev, w / "smoke-dev", 24, 1500)
            subset(train, w / "smoke-train", 64, 1500)
        dev, train, out, cache, epochs = w / "smoke-dev", w / "smoke-train", a.out / "smoke", w / "smoke-cache", 1
    if a.seeds:
        code = a.models[0]
        shared = w / f"{'smoke-' if a.smoke else ''}mine-{code}-skip{a.skip_top}"
        # mining uses only the base model, BM25 and C.SEED (test_rq2.Pair): both cells get the same negatives
        sh(here / "mine.py", "--model", code, "--train-root", train, "--out", shared / "negatives.jsonl", "--cache", cache,
           "--emb-cache", cache, "--device", a.device, "--skip-top", a.skip_top)
        # base dev eval once here writes the dev BM25 pickle (and the dev corpus vectors if the corpus is not the train
        # one, as in smoke), so both cells only read caches and never write the same file
        sh(here / "evaluate.py", "--model", code, "--dataset-root", dev, "--split", split, "--out", shared / "dev-base",
           "--cache", cache, "--emb-cache", cache, "--device", a.device)
        # seed-42 cells ran DataParallel on 2 GPUs: each Cached MNRL chunk of 4 was split 2 + 2. One GPU per cell: chunk 2
        # keeps that per-GPU memory; the loss is the same (GradCache: chunking changes only float rounding)
        mini = C.MODELS[code]["mini_batch"] // 2 if a.device == "cuda" else C.MODELS[code]["mini_batch"]
        base = [here / "pipeline.py", "--models", code, "--skip-top", a.skip_top, "--work", w, "--out", a.out,
                "--device", a.device, "--negatives", shared / "negatives.jsonl", "--mini-batch", mini, "--no-latency",
                *(["--lr", a.lr] if a.lr else []), *(["--smoke"] if a.smoke else [])]
        failed = run_cells({f"s{s}": ([PY, *base, "--seed", s], {**os.environ, "CUDA_VISIBLE_DEVICES": str(i)})
                            for i, s in enumerate(a.seeds)})
        if failed:
            sys.exit(f"pair mode: cell(s) {failed} failed; the other cell's output is kept")
        return
    for code in a.models:
        lr = a.lr or C.MODELS[code]["lr"]
        name = f"{code}-lr{lr:g}-skip{a.skip_top}-s{a.seed}"
        o, ck = out / name, w / f"{'smoke-' if a.smoke else ''}ckpt-{name}"
        o.mkdir(parents=True, exist_ok=True)
        times = {}
        t = perf_counter()
        if a.negatives:
            for f in (a.negatives, a.negatives.with_name("mine_stats.json")):
                shutil.copy(f, o / f.name)
        else:
            sh(here / "mine.py", "--model", code, "--train-root", train, "--out", o / "negatives.jsonl", "--cache", cache,
               "--emb-cache", cache, "--device", a.device, "--skip-top", a.skip_top)
            times["mine"] = perf_counter() - t
        t = perf_counter()
        sh(here / "train.py", "--model", code, "--train-root", train, "--negatives", o / "negatives.jsonl", "--out", ck,
           "--dev-root", dev, "--split", split, "--dev-out", o / "dev", "--cache", cache, "--emb-cache", cache,
           "--device", a.device, "--epochs", epochs, "--lr", lr, "--seed", a.seed,
           *(["--mini-batch", a.mini_batch] if a.mini_batch else []))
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
        for dev_ in [] if a.no_latency else dict.fromkeys([a.device, "cpu"]):  # pair mode: cost numbers from seed 42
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
            "mini_batch": a.mini_batch or C.MODELS[code]["mini_batch"], "shared_negatives": a.negatives and str(a.negatives),
            "step_seconds": {k: round(v, 1) for k, v in times.items()},
            "gpu": torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
            "split_counts": C.json.loads(split.read_text(encoding="utf-8"))["counts"]})
        print("DONE", name, m["selection"], {l: (r["dense"]["ndcg@10"], r["hybrid"]["ndcg@10"])
                                            for l, r in m["table"].items()}, flush=True)


if __name__ == "__main__":
    main()
