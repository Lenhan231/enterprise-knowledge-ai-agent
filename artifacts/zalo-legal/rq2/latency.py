#!/usr/bin/env python3
"""Per-question search latency of one embedding (base or fine-tuned), the way rq3/rerank.py --latency times rerankers:
one question at a time, 3 warm-up questions first, median / p95 / mean ms, params, device, threads, CPU/GPU name.

  python latency.py --model aiteam [--checkpoint out/model] --dataset-root /tmp/zalo-dev --split split.json \
      --n 100 --device cpu --threads 8 --out lat.json
Timed per question: encode the question (batch 1, FP16 on GPU as in RQ1) + cosine against the 61.425 corpus vectors
(numpy, as evaluate.py) + top-100 sort. The corpus vectors are random unit vectors of the model's size: the time does
not depend on their values, and it spares a full corpus encoding. Hybrid adds BM25 + RRF, which do not depend on the
embedding (bm25_ms_per_query in dev_metrics.json). Dev questions only.
"""
from __future__ import annotations

import argparse
import statistics
from pathlib import Path
from time import perf_counter

import common as C
import numpy as np


def time_questions(model, cfg, texts, n_docs, device):
    import torch
    dim = model.get_sentence_embedding_dimension()
    dv = np.random.default_rng(C.SEED).standard_normal((n_docs, dim), dtype=np.float32)
    dv /= np.linalg.norm(dv, axis=1, keepdims=True)
    ms = []
    for i, t in enumerate(texts):
        if device == "cuda":
            torch.cuda.synchronize()
        s = perf_counter()
        qv = C.encode(model, [t], cfg["qp"])[0]
        sc = dv @ qv
        top = np.argpartition(-sc, 99)[:100]
        top[np.argsort(-sc[top], kind="stable")]
        if i >= 3:
            ms.append((perf_counter() - s) * 1000)
    return ms


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", choices=sorted(C.MODELS), required=True)
    ap.add_argument("--checkpoint", help="fine-tuned folder; default: base model at its pinned revision")
    ap.add_argument("--dataset-root", type=Path, required=True)
    ap.add_argument("--split", type=Path, required=True)
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--threads", type=int, default=0, help="torch CPU threads (0 = library default); always reported")
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    import torch
    if a.threads:
        torch.set_num_threads(a.threads)
    cfg = C.MODELS[a.model]
    data = C.load(a.dataset_root)
    dev = set(C.json.loads(a.split.read_text(encoding="utf-8"))["dev"])
    qs = data["queries"][: a.n + 3]
    assert all(q["query_id"] in dev for q in qs), "dev questions only"
    model = C.load_model(cfg, a.device, a.checkpoint)
    ms = sorted(time_questions(model, cfg, [q["text"] for q in qs], len(data["docs"]), a.device))
    r = {"model": a.model, "checkpoint": a.checkpoint or f"{cfg['name']}@{cfg['revision']}", "n": len(ms),
         "median_ms": statistics.median(ms), "p95_ms": ms[int(0.95 * (len(ms) - 1))], "mean_ms": statistics.fmean(ms),
         "n_docs": len(data["docs"]), "params_m": round(sum(p.numel() for p in model.parameters()) / 1e6, 1),
         "device": a.device, "dtype": str(next(model.parameters()).dtype), "torch_threads": torch.get_num_threads(),
         "cpu": next((l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name")), None),
         "gpu": torch.cuda.get_device_name() if a.device == "cuda" else None, "peak_gpu_mb": C.peak_mb()}
    C.write_json(a.out, r)
    print("latency", r, flush=True)


if __name__ == "__main__":
    main()
