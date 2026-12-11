#!/usr/bin/env python3
"""Dense and hybrid (RQ1 BM25 + RRF) rankings for the base model and each checkpoint, scored by eval/score.py on
the full corpus; picks the checkpoint by dev full_evidence@5 of dense alone (tie: earlier epoch).

  python evaluate.py --model bgem3 --dataset-root /tmp/zalo-dev --split split.json --out dev-bgem3 \
      --checkpoints /tmp/ckpt-bgem3/checkpoint-68 /tmp/ckpt-bgem3/checkpoint-136 ...
Only dev questions are accepted unless --final-test (the one test run, after the group agrees to open test).
"""
from __future__ import annotations

import argparse
import gc
import subprocess
import sys
from pathlib import Path
from time import perf_counter

import common as C
from methods import fusion  # noqa: E402  (common put trunglam/rq1 on sys.path)
from methods.common import score_ordered  # noqa: E402

SCORE = C.ZL / "eval" / "score.py"


def write_run(path: Path, ranked, scores):
    path.write_text("".join(C.json.dumps({"query_id": q, "ranked": r[:100], "scores": scores[q]}) + "\n"
                            for q, r in ranked.items()), encoding="utf-8")


def score(root: Path, run: Path, ref: Path | None, out: Path):
    cmd = [sys.executable, str(SCORE), "--dataset-root", str(root), "--run", str(run), "--out", str(out)]
    subprocess.run(cmd + (["--reference", str(ref)] if ref else []), check=True, stdout=subprocess.DEVNULL)
    return C.json.loads(out.read_text(encoding="utf-8"))


def select(results: dict, labels: list[str]) -> str:
    """Highest dense full_evidence questions among fine-tuned labels; first label wins ties (labels in epoch order)."""
    return max(labels, key=lambda l: (results[l]["dense"]["run"]["full_evidence_questions"], -labels.index(l)))


def run(cfg, code, root: Path, split: Path, out: Path, checkpoints: list[str], device: str, cache: Path | None,
        emb_cache: Path | None, final_test=False):
    import torch
    data = C.load(root)
    docs, queries = data["docs"], data["queries"]
    qids = [q["query_id"] for q in queries]
    if not final_test:
        dev = set(C.json.loads(split.read_text(encoding="utf-8"))["dev"])
        bad = [q for q in qids if q not in dev]
        assert not bad, f"{len(bad)} questions are not dev questions; test stays closed (use --final-test only once)"
    out.mkdir(parents=True, exist_ok=True)
    t = perf_counter()
    bm, bm_pos = C.bm25(docs, queries, cache / f"bm25_{'test' if final_test else 'dev'}.pkl" if cache else None)
    bm25_ms = (perf_counter() - t) * 1000 / len(qids)
    doc_ids = [d["_id"] for d in docs]
    labels = ["base"] + [f"ep{i + 1}" for i in range(len(checkpoints))]
    results, cost = {}, {}
    for label, path in zip(labels, [None] + checkpoints):
        if device == "cuda":
            torch.cuda.reset_peak_memory_stats()
        model = C.load_model(cfg, device, path)
        dv, corpus_secs = C.corpus_embeddings(model, cfg, docs, C.emb_file(emb_cache, cfg, data) if label == "base" else None)
        t = perf_counter()
        qv = C.encode(model, [q["text"] for q in queries], cfg["qp"])
        dense, dscores = {}, {}
        for i, q in enumerate(qids):
            dense[q] = score_ordered(doc_ids, dv @ qv[i], dscores.setdefault(q, {}))
        dense_ms = (perf_counter() - t) * 1000 / len(qids)
        cost[label] = {"checkpoint": path or f"{cfg['name']}@{cfg['revision']}", "peak_gpu_mb": C.peak_mb(),
                       "corpus_encode_seconds": None if corpus_secs is None else round(corpus_secs, 1),
                       "dense_ms_per_query": round(dense_ms, 1)}
        del model, dv
        gc.collect()
        if device == "cuda":
            torch.cuda.empty_cache()
        t = perf_counter()
        hyb, hscores = fusion.rrf_rank(bm, bm_pos, dense, qids)
        cost[label]["hybrid_ms_per_query"] = round(bm25_ms + dense_ms + (perf_counter() - t) * 1000 / len(qids), 1)
        write_run(out / f"{label}_dense.jsonl", dense, dscores)
        write_run(out / f"{label}_hybrid.jsonl", hyb, hscores)
        del dense, hyb
        results[label] = {kind: score(root, out / f"{label}_{kind}.jsonl",
                                      None if label == "base" else out / f"base_{kind}.jsonl",
                                      out / f"{label}_{kind}_score.json") for kind in ("dense", "hybrid")}
        r = results[label]
        print(label, "dense", r["dense"]["run"]["full_evidence_questions"], "hybrid",
              r["hybrid"]["run"]["full_evidence_questions"], "/", len(qids), cost[label], flush=True)
    chosen = select(results, labels[1:]) if checkpoints else None
    summary = {"model": code, "base": f"{cfg['name']}@{cfg['revision']}", "n": len(qids), "final_test": final_test,
               "dataset_sha256": data["file_hashes"], "bm25_ms_per_query": round(bm25_ms, 1),
               "selection": {"chosen": chosen, "checkpoint": cost[chosen]["checkpoint"] if chosen else None,
                             "rule": "max dense full_evidence@5 on dev; tie: earlier epoch"},
               "table": {l: {kind: {k: results[l][kind]["run"][k] for k in
                                    ("full_evidence_questions", "full_evidence@5", "hit@1", "recall@5", "mrr@10",
                                     "ndcg@10", "recall@30", "recall@100")}
                             | ({"mcnemar_vs_base": results[l][kind]["mcnemar_vs_reference"]} if l != "base" else {})
                             for kind in ("dense", "hybrid")} for l in labels},
               "cost": cost}
    C.write_json(out / "dev_metrics.json" if not final_test else out / "test_metrics.json", summary)
    return summary


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", choices=sorted(C.MODELS), required=True)
    ap.add_argument("--dataset-root", type=Path, required=True)
    ap.add_argument("--split", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--checkpoints", nargs="*", default=[], help="fine-tuned folders in epoch order")
    ap.add_argument("--cache", type=Path, help="folder for the BM25 pickle")
    ap.add_argument("--emb-cache", type=Path, help="folder of base corpus vectors (written by mine.py)")
    ap.add_argument("--device", default="cuda")
    ap.add_argument("--final-test", action="store_true", help="the single test run; not before RQ1 results + OK")
    a = ap.parse_args()
    run(C.MODELS[a.model], a.model, a.dataset_root, a.split, a.out, a.checkpoints, a.device, a.cache, a.emb_cache,
        a.final_test)


if __name__ == "__main__":
    main()
