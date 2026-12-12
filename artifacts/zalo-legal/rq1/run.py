#!/usr/bin/env python3
"""Zalo Legal RQ1: 33 retrieval configurations, fixed in README.md. Reuses the frozen trunglam/rq1 code unchanged."""
from __future__ import annotations

import argparse
import gc
import importlib.util
import json
import math
import os
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from unittest import mock

HERE = Path(__file__).resolve().parent
TL = HERE.parents[1] / "trunglam" / "rq1"
sys.path.insert(0, str(TL))  # first, so frozen modules' `from config import ...` finds trunglam's config, not ours
os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")
spec = importlib.util.spec_from_file_location("zconfig", HERE / "config.py")
Z = importlib.util.module_from_spec(spec)
spec.loader.exec_module(Z)

import numpy as np  # noqa: E402
import torch  # noqa: E402
from sentence_transformers import CrossEncoder, SentenceTransformer  # noqa: E402

import config as tl_cfg  # noqa: E402
from evaluation.metrics import shared_tie_metrics  # noqa: E402
from methods import fusion, lexical, rerank  # noqa: E402
from methods.common import score_ordered  # noqa: E402
from tools.data import load  # noqa: E402
from tools.runtime import setup_inference  # noqa: E402

assert tl_cfg.RRF_K == Z.RRF_K and tl_cfg.SEED == Z.SEED
METRICS = ["full_evidence@5", "hit@1", "recall@5", "mrr@5", "mrr@10", "ndcg@5", "ndcg@10", "recall@30", "recall@100"]


def mb_peak(cuda):
    return round(torch.cuda.max_memory_allocated() / 2**20, 1) if cuda else None


def free(cuda):
    gc.collect()
    if cuda:
        torch.cuda.empty_cache()


def query_metrics(ranked, scores, rel, ev):
    m = shared_tie_metrics(ranked, scores, rel, ev)
    out = {k: m[k] for k in ("full_evidence@5", "recall@5", "mrr@5", "ndcg@5")}
    out["hit@1"] = float(ranked[0] in rel)
    first = next((r for r, c in enumerate(ranked[:10], 1) if c in rel), None)
    out["mrr@10"] = 1 / first if first else 0.0
    dcg = sum(1 / math.log2(r + 1) for r, c in enumerate(ranked[:10], 1) if c in rel)
    out["ndcg@10"] = dcg / sum(1 / math.log2(r + 1) for r in range(1, min(len(rel), 10) + 1))
    for k in (30, 100):
        out[f"recall@{k}"] = len(rel & set(ranked[:k])) / len(rel)
    return out


def mcnemar_p(a_only, b_only):
    n = a_only + b_only
    return min(1.0, 2 * sum(math.comb(n, i) for i in range(min(a_only, b_only) + 1)) / 2**n) if n else 1.0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset-root", type=Path, required=True)
    ap.add_argument("--output-root", type=Path, required=True)
    ap.add_argument("--device", choices=["auto", "cuda", "cpu"], default="auto")
    ap.add_argument("--only", help="smoke: comma list of dense and reranker codes to keep (lexical always runs)")
    ap.add_argument("--limit-queries", type=int, default=0, help="smoke: first N queries")
    ap.add_argument("--limit-docs", type=int, default=0, help="smoke: gold docs of kept queries + first N other docs")
    ap.add_argument("--nostop-check", action="store_true",
                    help="post-hoc (2026-12-12): add bm25_nostop and hyb_nostop_aiteam; never selected, outside the Holm family")
    args = ap.parse_args()

    data = load(args.dataset_root)
    docs, queries, evidence, qrels = data["docs"], data["queries"], data["evidence"], data["qrels"]
    if args.limit_queries:
        queries = queries[: args.limit_queries]
    if args.limit_docs:
        gold = set().union(*(qrels[q["query_id"]] for q in queries))
        keep = gold | {d["_id"] for d in [d for d in docs if d["_id"] not in gold][: args.limit_docs]}
        docs = [d for d in docs if d["_id"] in keep]
    qids, n = [q["query_id"] for q in queries], len(queries)
    doc_ids = [d["_id"] for d in docs]
    text_of = {d["_id"]: d["text"] for d in docs}
    only = set(args.only.split(",")) if args.only else None
    dense_cfg = {k: v for k, v in Z.DENSE.items() if only is None or k in only}
    rr_cfg = {k: v for k, v in Z.RERANKERS.items() if only is None or k in only}

    runtime = setup_inference(args.device)
    cuda = runtime["device"] == "cuda"
    runtime["dtype"] = "float16 (neural models)" if cuda else "float32"
    run_id = "zalo-rq1-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
    out = args.output_root / run_id
    out.mkdir(parents=True)

    # Overlap = share of the query's word set found in the union of its gold articles; tertiles of the data only.
    overlap = {}
    for q in queries:
        qt = set(lexical.tokenize(q["text"]))
        gt = set().union(*(set(lexical.tokenize(text_of[d])) for d in qrels[q["query_id"]]))
        overlap[q["query_id"]] = len(qt & gt) / len(qt) if qt else 0.0
    c1, c2 = (float(x) for x in np.quantile(list(overlap.values()), [1 / 3, 2 / 3]))
    bucket = {q: "low" if o <= c1 else "mid" if o <= c2 else "high" for q, o in overlap.items()}

    R, COST = {}, {}  # R[config] = (ranked, scores); COST[config] = ms/query parts and extras

    def add(name, ranked, scores, **cost):
        ranked = {q: r[:100] for q, r in ranked.items()}  # metrics need at most 100; full 61k lists x 33 configs would not fit in RAM
        R[name], COST[name] = (ranked, scores), cost
        print(name, sum(shared_tie_metrics(ranked[q], scores[q], qrels[q], evidence[q])["full_evidence@5"] for q in qids), "/", n, flush=True)

    # --- lexical
    t = perf_counter()
    bm25, bm25_s, bm25_pos = lexical.bm25_rank(docs, queries, deterministic_terms=True)
    bm25_ms = (perf_counter() - t) * 1000 / n
    add("bm25", bm25, bm25_s, ms_per_query=bm25_ms)

    seg_cache = {}

    def segmented():
        if not seg_cache:
            from pyvi import ViTokenizer
            t = perf_counter()
            seg_cache["docs"] = [ViTokenizer.tokenize(d["text"]) for d in docs]
            seg_cache["queries"] = [ViTokenizer.tokenize(q["text"]) for q in queries]
            seg_cache["seconds"] = perf_counter() - t
        return seg_cache

    s = segmented()
    t = perf_counter()
    r, sc, _ = lexical.bm25_rank([{**d, "text": x} for d, x in zip(docs, s["docs"])],
                                 [{**q, "text": x} for q, x in zip(queries, s["queries"])], deterministic_terms=True)
    add("bm25_seg", r, sc, ms_per_query=(perf_counter() - t) * 1000 / n, segment_seconds=round(s["seconds"], 1))
    t = perf_counter()
    r, sc, _ = lexical.tfidf_rank(docs, queries)
    add("tfidf", r, sc, ms_per_query=(perf_counter() - t) * 1000 / n)

    if args.nostop_check:  # same BM25 without the stopword list inherited from the enterprise project (review 2026-12-12)
        t = perf_counter()
        with mock.patch.object(lexical, "lexical_tsquery", lambda q: q or ""):
            bm25_ns, bm25_ns_s, bm25_ns_pos = lexical.bm25_rank(docs, queries, deterministic_terms=True)
        bm25_ns_ms = (perf_counter() - t) * 1000 / n
        add("bm25_nostop", bm25_ns, bm25_ns_s, ms_per_query=bm25_ns_ms)

    # --- dense, then hybrid
    hybrid, dense_top = {}, {}
    for code, m in dense_cfg.items():
        if cuda:
            torch.cuda.reset_peak_memory_stats()
        dtexts = segmented()["docs"] if m["seg"] else [d["text"] for d in docs]
        qtexts = segmented()["queries"] if m["seg"] else [q["text"] for q in queries]
        model = SentenceTransformer(m["name"], revision=m["revision"], device=runtime["device"])
        if cuda:
            model.half()
        model.max_seq_length = m["max_len"]
        model.eval()
        enc = lambda texts, p: model.encode([p + x for x in texts], batch_size=Z.DENSE_BATCH_SIZE, normalize_embeddings=True,
                                            convert_to_numpy=True, show_progress_bar=False).astype(np.float32)
        t = perf_counter()
        dv = enc(dtexts, m["dp"])
        corpus_s = perf_counter() - t
        t = perf_counter()
        qv = enc(qtexts, m["qp"])
        peak = mb_peak(cuda)
        scores, ranked = {}, {}
        for i, q in enumerate(qids):
            ranked[q] = score_ordered(doc_ids, dv @ qv[i], scores.setdefault(q, {}))
        ms = (perf_counter() - t) * 1000 / n
        del model, dv
        free(cuda)
        add(code, ranked, scores, ms_per_query=ms, corpus_encode_seconds=round(corpus_s, 1), peak_gpu_mb=peak)
        t = perf_counter()
        hr, hs = fusion.rrf_rank(bm25, bm25_pos, ranked, qids)  # full dense ranking in, as in RQ1
        hybrid[code] = ({q: r[:100] for q, r in hr.items()}, hs)
        dense_top[code] = {q: r[:100] for q, r in ranked.items()}
        if args.nostop_check and code == "aiteam":
            hr2, hs2 = fusion.rrf_rank(bm25_ns, bm25_ns_pos, ranked, qids)
            add("hyb_nostop_aiteam", {q: r[:100] for q, r in hr2.items()}, hs2, ms_per_query=bm25_ns_ms + ms)
            del hr2
        del hr, ranked
        free(cuda)
        fuse_ms = (perf_counter() - t) * 1000 / n
        add(f"hyb_{code}", *hybrid[code], ms_per_query=bm25_ms + ms + fuse_ms)

    # --- rerank top 30 of each hybrid
    for rcode, m in rr_cfg.items():
        if cuda:
            torch.cuda.reset_peak_memory_stats()
        # logits, not the default sigmoid: in fp16 the sigmoid saturates and ties candidates (review 2026-12-12)
        ce = CrossEncoder(m["name"], revision=m["revision"], max_length=Z.RERANK_MAX_LENGTH, device=runtime["device"],
                          activation_fn=torch.nn.Identity())
        ce.model.eval()
        if cuda:
            ce.model.half()
        new = []
        for code, base in [(c, f"hyb_{c}") for c in dense_cfg] + [(c, c) for c in dense_cfg]:  # hybrid, then dense alone
            pool = hybrid[code][0] if base.startswith("hyb_") else dense_top[code]
            ranked, _, _, secs, scores = rerank.rerank_candidates(pool, docs, queries, evidence, ce,
                                                                  Z.CANDIDATE_K, include_scores=True)
            rr_ms = secs * 1000 / n
            name = f"{base}+{rcode}"
            add(name, ranked, scores, ms_per_query=COST[base]["ms_per_query"] + rr_ms, rerank_ms_per_query=rr_ms)
            new.append(name)
        for name in new:
            COST[name]["peak_gpu_mb"] = mb_peak(cuda)  # peak of the reranker model across its three or six hybrids
        del ce
        free(cuda)

    # --- per-query metrics, predictions, summaries
    per_q, preds = {}, []
    for name, (ranked, scores) in R.items():
        per_q[name] = {q: query_metrics(ranked[q], scores[q], qrels[q], evidence[q]) for q in qids}
        for q in qids:
            preds.append({"config": name, "query_id": q, "overlap": round(overlap[q], 4), "bucket": bucket[q],
                          "top30": ranked[q][:30], "metrics": per_q[name][q]})
    idx = np.random.default_rng(Z.SEED).integers(n, size=(Z.BOOTSTRAP_RESAMPLES, n))  # same resamples for every config
    summaries = []
    for name in R:
        row = {"config": name, "leaked": "bkai" in name, "n": n}
        vals = {k: np.array([per_q[name][q][k] for q in qids]) for k in METRICS}
        row["full_evidence_questions"] = int(vals["full_evidence@5"].sum())
        for k, v in vals.items():
            row[k] = float(v.mean())
            row.setdefault("ci95", {})[k] = [float(x) for x in np.percentile(v[idx].mean(axis=1), [2.5, 97.5])]
        row["by_bucket_full_evidence@5"] = {b: {"n": sum(bucket[q] == b for q in qids),
                                                "full": int(sum(per_q[name][q]["full_evidence@5"] for q in qids if bucket[q] == b))}
                                            for b in ("low", "mid", "high")}
        row.update(COST[name])
        row.setdefault("peak_gpu_mb", None)
        summaries.append(row)
    for row in summaries:
        row["rank"] = 1 + sum(o["full_evidence_questions"] > row["full_evidence_questions"] for o in summaries)
    ok = sorted((r for r in summaries if not r["leaked"] and "nostop" not in r["config"]), key=lambda r: (-r["full_evidence_questions"], r["ms_per_query"]))
    best, second = ok[0]["config"], (ok[1]["config"] if len(ok) > 1 else None)

    # --- McNemar family (README), exact two-sided, Holm
    fam = {}
    def pair(a, b, f):
        if a in R and b in R and a != b:
            fam.setdefault((a, b), []).append(f)
    for c in R:
        if "bkai" not in c and "nostop" not in c:
            pair(c, "bm25", 1)
    pair("bm25_seg", "bm25", 2)
    pair("bkai_seg", "bkai_raw", 2)
    for c in R:
        if "+" in c:
            pair(c, c.split("+")[0], 3)
    pair(best, second, 4)
    pair(best, Z.OLD_PIPELINE, 4)
    tests = []
    for (a, b), f in fam.items():
        pa = {q for q in qids if per_q[a][q]["full_evidence@5"]}
        pb = {q for q in qids if per_q[b][q]["full_evidence@5"]}
        ao, bo = len(pa - pb), len(pb - pa)
        tests.append({"a": a, "b": b, "families": f, "a_only": ao, "b_only": bo, "both_pass": len(pa & pb),
                      "both_fail": n - len(pa | pb), "a_minus_b": len(pa) - len(pb), "p_exact": mcnemar_p(ao, bo)})
    adj = 0.0
    for i, row in enumerate(sorted(tests, key=lambda r: r["p_exact"])):
        adj = max(adj, min(1.0, (len(tests) - i) * row["p_exact"]))
        row["p_holm"] = adj

    import sentence_transformers
    try:
        import pyvi
        pyvi_version = getattr(pyvi, "__version__", None) or __import__("importlib.metadata").metadata.version("pyvi")
    except Exception:
        pyvi_version = None
    smoke = {"only": args.only, "limit_queries": args.limit_queries or None, "limit_docs": args.limit_docs or None}
    (out / "run_config.json").write_text(json.dumps({
        "run_id": run_id, "runtime": runtime, "sentence_transformers": sentence_transformers.__version__, "pyvi": pyvi_version,
        "dense": dense_cfg, "rerankers": rr_cfg, "candidate_k": Z.CANDIDATE_K, "rrf_k": Z.RRF_K, "dense_batch_size": Z.DENSE_BATCH_SIZE,
        "rerank_batch_size": Z.RERANK_BATCH_SIZE, "bootstrap": Z.BOOTSTRAP_RESAMPLES, "seed": Z.SEED,
        "dataset_sha256": data["file_hashes"], "counts": {"queries": n, "docs": len(docs)}, "smoke": smoke}, indent=1) + "\n", encoding="utf-8")
    (out / "metrics.json").write_text(json.dumps({
        "run_id": run_id, "smoke": smoke, "n": n, "summaries": summaries,
        "selection": {"best_non_leaked": best, "second_non_leaked": second, "rule": "max full_evidence_questions, tie: lower ms_per_query"},
        "mcnemar": tests, "overlap": {"cut_points": [c1, c2], "bucket_sizes": {b: sum(v == b for v in bucket.values()) for b in ("low", "mid", "high")}}},
        indent=1) + "\n", encoding="utf-8")
    (out / "predictions.jsonl").write_text("".join(json.dumps(p) + "\n" for p in preds), encoding="utf-8")
    print("DONE", out, flush=True)


if __name__ == "__main__":
    main()
