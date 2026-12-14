#!/usr/bin/env python3
"""Per-question search latency of one embedding (base or fine-tuned), the way rq3/rerank.py --latency times rerankers:
one question at a time, 3 warm-up questions first, median / p95 / mean ms, params, device, threads, CPU/GPU name.

  python latency.py --model aiteam [--checkpoint out/model] --dataset-root /tmp/zalo-dev --split split.json \
      --n 100 --device cpu --threads 8 --out lat.json
Timed separately, per question (2026-12-12, An's review: the old dense ms/question was mostly a Python sorted() over
the whole corpus): (a) encode the question (batch 1, FP16 on GPU as in RQ1), (b) search = cosine against the 61.425
corpus vectors + torch.topk(100) on the same device, the matrix already there; total = a + b. (c) corpus encoding is a
one-off cost, as RQ1 reports it: --encode-corpus times the real corpus (and searches those vectors); without it the
vectors are random unit vectors of the model's size (search time does not depend on their values) and the corpus time
is in mine_stats.json / dev_metrics.json. Hybrid adds BM25 + RRF, which do not depend on the embedding
(bm25_ms_per_query in dev_metrics.json). Dev questions only.
"""
from __future__ import annotations

import argparse
import statistics
from pathlib import Path
from time import perf_counter

import common as C
import numpy as np


def time_questions(model, cfg, texts, dv, device, k=100):
    """(encode ms, search ms) per question after 3 warm-up questions; dv: (n_docs, dim) float32 corpus vectors."""
    import torch
    dvt = torch.from_numpy(dv).to(device)
    enc, search = [], []
    for i, t in enumerate(texts):
        s = perf_counter()
        qv = C.encode(model, [t], cfg["qp"])[0]  # returns numpy: the GPU work is finished
        m = perf_counter()
        torch.topk(dvt @ torch.from_numpy(qv).to(device), min(k, len(dv))).indices.cpu()  # .cpu() waits for the GPU
        if i >= 3:
            enc.append((m - s) * 1000)
            search.append((perf_counter() - m) * 1000)
    return enc, search


def stats(ms):
    ms = sorted(ms)
    return {"median_ms": statistics.median(ms), "p95_ms": ms[int(0.95 * (len(ms) - 1))], "mean_ms": statistics.fmean(ms)}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", choices=sorted(C.MODELS), required=True)
    ap.add_argument("--checkpoint", help="fine-tuned folder; default: base model at its pinned revision")
    ap.add_argument("--dataset-root", type=Path, required=True)
    ap.add_argument("--split", type=Path, required=True)
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--threads", type=int, default=0, help="torch CPU threads (0 = library default); always reported")
    ap.add_argument("--encode-corpus", action="store_true", help="time encoding the real corpus and search its vectors")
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
    corpus_secs = None
    if a.encode_corpus:
        dv, corpus_secs = C.corpus_embeddings(model, cfg, data["docs"], None)
    else:
        dv = np.random.default_rng(C.SEED).standard_normal((len(data["docs"]), model.get_sentence_embedding_dimension()),
                                                           dtype=np.float32)
        dv /= np.linalg.norm(dv, axis=1, keepdims=True)
    enc, search = time_questions(model, cfg, [q["text"] for q in qs], dv, a.device)
    total = [e + s for e, s in zip(enc, search)]
    r = {"model": a.model, "checkpoint": a.checkpoint or f"{cfg['name']}@{cfg['revision']}", "n": len(total),
         **stats(total), "query_encode": stats(enc), "top100_search": stats(search),
         "search_method": "torch.topk on the corpus matrix, same device", "max_len": cfg["max_len"],
         "corpus_encode_seconds": None if corpus_secs is None else round(corpus_secs, 1),
         "n_docs": len(data["docs"]), "params_m": round(sum(p.numel() for p in model.parameters()) / 1e6, 1),
         "device": a.device, "dtype": str(next(model.parameters()).dtype), "torch_threads": torch.get_num_threads(),
         "cpu": next((l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name")), None),
         "gpu": torch.cuda.get_device_name() if a.device == "cuda" else None, "peak_gpu_mb": C.peak_mb()}
    C.write_json(a.out, r)
    print("latency", r, flush=True)


if __name__ == "__main__":
    main()
