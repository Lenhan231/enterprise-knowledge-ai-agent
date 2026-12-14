#!/usr/bin/env python3
"""Dense and hybrid (RQ1 BM25 + RRF) rankings for the base model and each checkpoint, scored by eval/score.py on
the full corpus; picks the checkpoint by dev nDCG@10 of dense alone (tie: full_evidence@5, then earlier epoch).
Every ranking is scored twice: as is ("table", used for selection) and with score.py --collapse-duplicates
("table_collapsed": identical-text articles count as one, ../dups.py), and both are reported.
train.py uses DevEval after every epoch (early stopping); this script re-scores saved models (and runs test once).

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
import numpy as np
from methods import fusion  # noqa: E402  (common put trunglam/rq1 on sys.path)
from methods.common import score_ordered  # noqa: E402

SCORE = C.ZL / "eval" / "score.py"


def write_run(path: Path, ranked, scores):
    path.write_text("".join(C.json.dumps({"query_id": q, "ranked": r[:100], "scores": scores[q]}) + "\n"
                            for q, r in ranked.items()), encoding="utf-8")


def score(root: Path, run: Path, ref: Path | None, out: Path, collapse=False):
    cmd = [sys.executable, str(SCORE), "--dataset-root", str(root), "--run", str(run), "--out", str(out)]
    cmd += (["--reference", str(ref)] if ref else []) + (["--collapse-duplicates"] if collapse else [])
    subprocess.run(cmd, check=True, stdout=subprocess.DEVNULL)
    return C.json.loads(out.read_text(encoding="utf-8"))


def select(results: dict, labels: list[str]) -> str:
    """Best fine-tuned label by dev dense nDCG@10, tie: dense full_evidence@5, then the earlier label (labels in epoch
    order). Same rule as rq3/train.py; also the early-stopping signal in train.py."""
    key = lambda l: (results[l]["dense"]["run"]["ndcg@10"], results[l]["dense"]["run"]["full_evidence_questions"])
    return max(labels, key=lambda l: (*key(l), -labels.index(l)))


RULE = "max dense nDCG@10 on dev; tie: dense full_evidence@5, then earlier epoch"


class DevEval:
    """Dense + hybrid rankings of one model at a time on dev (or, once, test), scored by eval/score.py against the
    base model. train.py calls it after every epoch; run() calls it for base + saved checkpoints."""

    def __init__(self, cfg, code, root: Path, split: Path, out: Path, device: str, cache: Path | None,
                 emb_cache: Path | None, final_test=False):
        data = C.load(root)
        self.cfg, self.code, self.root, self.out, self.device, self.final_test = cfg, code, root, out, device, final_test
        self.data, self.emb_cache = data, emb_cache
        self.qids = [q["query_id"] for q in data["queries"]]
        if not final_test:
            dev = set(C.json.loads(split.read_text(encoding="utf-8"))["dev"])
            bad = [q for q in self.qids if q not in dev]
            assert not bad, f"{len(bad)} questions are not dev questions; test stays closed (use --final-test only once)"
        out.mkdir(parents=True, exist_ok=True)
        t = perf_counter()
        self.bm, self.bm_pos = C.bm25(data["docs"], data["queries"],
                                      cache / f"bm25_{'test' if final_test else 'dev'}.pkl" if cache else None)
        self.bm25_ms = (perf_counter() - t) * 1000 / len(self.qids)
        self.labels, self.results, self.collapsed, self.cost = [], {}, {}, {}

    def __call__(self, label: str, model, checkpoint: str | None):
        import torch
        cfg, docs, qids, out = self.cfg, self.data["docs"], self.qids, self.out
        dv, corpus_secs = C.corpus_embeddings(model, cfg, docs,
                                              C.emb_file(self.emb_cache, cfg, self.data) if label == "base" else None)
        t = perf_counter()
        qv = C.encode(model, [q["text"] for q in self.data["queries"]], cfg["qp"])
        encode_ms = (perf_counter() - t) * 1000 / len(qids)
        t, sc = perf_counter(), []
        k = min(100, len(docs))
        for i in range(len(qids)):  # search = cosine + top 100 (argpartition), as latency.py
            sc.append(dv @ qv[i])
            top = np.argpartition(-sc[i], k - 1)[:k]
            top[np.argsort(-sc[i][top], kind="stable")]
        search_ms = (perf_counter() - t) * 1000 / len(qids)
        # full ranking (RRF reads all of it, as in RQ1): its Python sorted() over 61.425 ids is not a search cost, not timed
        doc_ids = [d["_id"] for d in docs]
        dense, dscores = {}, {}
        for i, q in enumerate(qids):
            dense[q] = score_ordered(doc_ids, sc[i], dscores.setdefault(q, {}))
        del sc
        dense_ms = encode_ms + search_ms
        self.cost[label] = {"checkpoint": checkpoint or f"{cfg['name']}@{cfg['revision']}", "peak_gpu_mb": C.peak_mb(),
                            "corpus_encode_seconds": None if corpus_secs is None else round(corpus_secs, 1),
                            "query_encode_ms_per_query": round(encode_ms, 2), "top100_search_ms_per_query": round(search_ms, 2),
                            "dense_ms_per_query": round(dense_ms, 2)}
        del dv
        gc.collect()
        if self.device == "cuda":
            torch.cuda.empty_cache()
        t = perf_counter()
        hyb, hscores = fusion.rrf_rank(self.bm, self.bm_pos, dense, qids)
        self.cost[label]["hybrid_ms_per_query"] = round(self.bm25_ms + dense_ms + (perf_counter() - t) * 1000 / len(qids), 1)
        write_run(out / f"{label}_dense.jsonl", dense, dscores)
        write_run(out / f"{label}_hybrid.jsonl", hyb, hscores)
        for res, tag, col in ((self.results, "", False), (self.collapsed, "_collapsed", True)):
            res[label] = {kind: score(self.root, out / f"{label}_{kind}.jsonl",
                                      None if label == "base" else out / f"base_{kind}.jsonl",
                                      out / f"{label}_{kind}_score{tag}.json", col) for kind in ("dense", "hybrid")}
        self.labels.append(label)
        r = self.results[label]
        print(label, "dense nDCG@10 %.4f FE %d" % (r["dense"]["run"]["ndcg@10"], r["dense"]["run"]["full_evidence_questions"]),
              "hybrid nDCG@10 %.4f FE %d" % (r["hybrid"]["run"]["ndcg@10"], r["hybrid"]["run"]["full_evidence_questions"]),
              "collapsed dense nDCG@10 %.4f" % self.collapsed[label]["dense"]["run"]["ndcg@10"],
              "/", len(qids), self.cost[label], flush=True)
        return r

    def summary(self, extra: dict | None = None):
        ft = [l for l in self.labels if l != "base"]
        chosen = select(self.results, ft) if ft else None
        keys = ("full_evidence_questions", "full_evidence@5", "hit@1", "recall@5", "mrr@10", "ndcg@10", "recall@30", "recall@100")
        ref = lambda r: {"mcnemar_vs_base": r["mcnemar_vs_reference"], "mcnemar_hit1_vs_base": r["mcnemar_hit1_vs_reference"],
                         "ndcg10_diff_vs_base": r["ndcg10_diff_vs_reference"]}
        summary = {"model": self.code, "base": f"{self.cfg['name']}@{self.cfg['revision']}", "n": len(self.qids),
                   "final_test": self.final_test, "dataset_sha256": self.data["file_hashes"],
                   "bm25_ms_per_query": round(self.bm25_ms, 1),
                   "selection": {"chosen": chosen, "checkpoint": self.cost[chosen]["checkpoint"] if chosen else None,
                                 "rule": RULE},
                   **{name: {l: {kind: {k: res[l][kind]["run"][k] for k in keys}
                                       | (ref(res[l][kind]) if l != "base" else {})
                                       for kind in ("dense", "hybrid")} for l in self.labels}
                      for name, res in (("table", self.results), ("table_collapsed", self.collapsed))},
                   "cost": self.cost, **(extra or {})}
        C.write_json(self.out / ("test_metrics.json" if self.final_test else "dev_metrics.json"), summary)
        return summary


def run(cfg, code, root: Path, split: Path, out: Path, checkpoints: list[str], device: str, cache: Path | None,
        emb_cache: Path | None, final_test=False):
    import torch
    ev = DevEval(cfg, code, root, split, out, device, cache, emb_cache, final_test)
    for label, path in zip(["base"] + [f"ep{i + 1}" for i in range(len(checkpoints))], [None] + checkpoints):
        if device == "cuda":
            torch.cuda.reset_peak_memory_stats()
        model = C.load_model(cfg, device, path)
        ev(label, model, path)
        del model
        gc.collect()
    return ev.summary()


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
