#!/usr/bin/env python3
"""RQ2 speed experiment C (no training): make AITeamVN answer faster without fine-tuning.
Corpus vectors are encoded once, offline, by the full model (GPU FP16, max_len 512, as RQ1); only the question side
changes, because only question encoding is paid per search. Variants: device (GPU FP16 / CPU FP32 / CPU int8 dynamic
quantization of Linear layers) x question max_len (512 / 128 / 64). Each variant: dev nDCG@10 etc. by eval/score.py
(raw and --collapse-duplicates, reference = GPU FP16 512 = RQ1 baseline) and per-question latency (latency.py timing).

  python speed_c.py --dataset-root /tmp/zalo-dev --split split.json --out out/ [--threads 4 0]
"""
from __future__ import annotations

import argparse
import copy
from pathlib import Path

import common as C
import numpy as np
from evaluate import score, score_ordered, write_run
from latency import stats, time_questions


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset-root", type=Path, required=True)
    ap.add_argument("--split", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--n", type=int, default=100, help="questions timed per variant")
    ap.add_argument("--threads", type=int, nargs="+", default=[4, 0], help="CPU torch threads to time (0 = all cores)")
    a = ap.parse_args()
    import torch
    a.out.mkdir(parents=True, exist_ok=True)
    cfg = C.MODELS["aiteam"]
    data = C.load(a.dataset_root)
    dev = set(C.json.loads(a.split.read_text(encoding="utf-8"))["dev"])
    qs = data["queries"]
    assert all(q["query_id"] in dev for q in qs), "dev questions only"
    qids, texts, doc_ids = [q["query_id"] for q in qs], [q["text"] for q in qs], [d["_id"] for d in data["docs"]]

    gpu = C.load_model(cfg, "cuda")
    dv, corpus_secs = C.corpus_embeddings(gpu, cfg, data["docs"], None)
    tok = gpu.tokenizer
    lens = sorted(len(tok(cfg["qp"] + t)["input_ids"]) for t in texts)
    qlen = {"min": lens[0], "median": lens[len(lens) // 2], "p95": lens[int(0.95 * (len(lens) - 1))], "max": lens[-1],
            "over_64": sum(l > 64 for l in lens), "over_128": sum(l > 128 for l in lens)}
    print("question tokens", qlen, flush=True)

    cpu32 = C.load_model(cfg, "cpu")
    int8 = torch.ao.quantization.quantize_dynamic(copy.deepcopy(cpu32), {torch.nn.Linear}, dtype=torch.qint8)
    models = {"gpu_fp16": (gpu, "cuda"), "cpu_fp32": (cpu32, "cpu"), "cpu_int8": (int8, "cpu")}

    results, ref = {}, a.out / "run_gpu_fp16_q512.jsonl"
    for name, (model, device) in models.items():
        for ql in (512, 128, 64):
            model.max_seq_length = ql
            tag = f"{name}_q{ql}"
            qv = C.encode(model, texts, cfg["qp"])
            ranked, scores = {}, {}
            for i, q in enumerate(qids):
                ranked[q] = score_ordered(doc_ids, dv @ qv[i], scores.setdefault(q, {}))
            run = a.out / f"run_{tag}.jsonl"
            write_run(run, ranked, scores)
            r = {"raw": score(a.dataset_root, run, None if run == ref else ref, a.out / f"score_{tag}.json"),
                 "collapsed": score(a.dataset_root, run, None if run == ref else ref, a.out / f"score_{tag}_c.json", True)}
            timing = {}
            for th in (a.threads if device == "cpu" else [None]):
                if th is not None:
                    torch.set_num_threads(th or __import__("os").cpu_count())
                enc, search = time_questions(model, cfg, texts[: a.n + 3], dv, device)
                timing[f"threads_{th}" if th is not None else "gpu"] = {
                    "total": stats([e + s for e, s in zip(enc, search)]), "query_encode": stats(enc),
                    "top100_search": stats(search), "torch_threads": torch.get_num_threads()}
            results[tag] = {"device": device, "question_max_len": ql, "metrics": r, "latency": timing}
            m = r["raw"]["metrics"] if "metrics" in r["raw"] else r["raw"]
            print(tag, {k: m.get(k) for k in ("ndcg@10", "full_evidence@5", "hit@1")},
                  {k: round(v["total"]["median_ms"], 1) for k, v in timing.items()}, flush=True)
        model.max_seq_length = cfg["max_len"]
    meta = {"model": f"{cfg['name']}@{cfg['revision']}", "corpus_max_len": cfg["max_len"],
            "corpus_encode_seconds_gpu_fp16": round(corpus_secs, 1), "question_tokens": qlen, "n_dev": len(qids),
            "n_timed": a.n, "gpu": torch.cuda.get_device_name(), "cpu_count": __import__("os").cpu_count(),
            "cpu": next((l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name")), None),
            "torch": torch.__version__}
    C.write_json(a.out / "speed_c.json", {"meta": meta, "results": results})
    print("DONE", meta, flush=True)


if __name__ == "__main__":
    main()
