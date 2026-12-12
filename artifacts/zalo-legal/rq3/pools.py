#!/usr/bin/env python3
"""RQ3 step 1: candidate pools (hybrid BM25 + dense, RRF k=60, top 100; or dense alone with --no-bm25) for train, dev and test,
one corpus encoding. Since 2026-12-12 the RQ1 baseline chosen on dev is `aiteam` alone, so RQ3 uses --dense aiteam --no-bm25.

  python pools.py --dense bgem3 --train-root /tmp/zalo-train --dev-root /tmp/zalo-dev --test-root /tmp/zalo --out pools/
Same code path as rq1/run.py (lexical.bm25_rank, fusion.rrf_rank over the full dense ranking), so the test pools equal RQ1's hyb_<dense>.
"""
import argparse
import json
import sys
from pathlib import Path
from time import perf_counter

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "rq1"))
import numpy as np  # noqa: E402
import torch  # noqa: E402
from sentence_transformers import SentenceTransformer  # noqa: E402

from run import Z, free, fusion, lexical, load, score_ordered, setup_inference  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dense", required=True, choices=list(Z.DENSE))
    ap.add_argument("--train-root", type=Path)
    ap.add_argument("--dev-root", type=Path)
    ap.add_argument("--test-root", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--no-bm25", action="store_true", help="dense ranking alone (= RQ1 config <dense>), no BM25/RRF")
    ap.add_argument("--device", choices=["auto", "cuda", "cpu"], default="auto")
    ap.add_argument("--limit-queries", type=int, default=0, help="smoke: first N queries per split")
    ap.add_argument("--limit-docs", type=int, default=0, help="smoke: gold docs of kept queries + first N other docs")
    args = ap.parse_args()
    roots = {s: r for s, r in (("train", args.train_root), ("dev", args.dev_root), ("test", args.test_root)) if r}
    m = Z.DENSE[args.dense]
    t0 = perf_counter()

    data = {s: load(r) for s, r in roots.items()}
    hashes = {s: d["file_hashes"] for s, d in data.items()}
    first = next(iter(data.values()))
    assert all(d["file_hashes"]["corpus.jsonl"] == first["file_hashes"]["corpus.jsonl"] for d in data.values()), "corpora differ"
    queries = {s: d["queries"][: args.limit_queries or None] for s, d in data.items()}
    qids = {s: [q["query_id"] for q in qs] for s, qs in queries.items()}
    assert len(set(sum(qids.values(), []))) == sum(map(len, qids.values())), "a question is in two splits"
    docs = first["docs"]
    if args.limit_docs:
        gold = set().union(*(d["qrels"][q] for s, d in data.items() for q in qids[s]))
        keep = gold | {d["_id"] for d in [d for d in docs if d["_id"] not in gold][: args.limit_docs]}
        docs = [d for d in docs if d["_id"] in keep]
    doc_ids = [d["_id"] for d in docs]
    all_q = sum(queries.values(), [])

    runtime = setup_inference(args.device)
    cuda = runtime["device"] == "cuda"
    if not args.no_bm25:
        bm25, _, bm25_pos = lexical.bm25_rank(docs, all_q, deterministic_terms=True)
    if m["seg"]:
        from pyvi import ViTokenizer
        seg = ViTokenizer.tokenize
    else:
        seg = lambda x: x
    model = SentenceTransformer(m["name"], revision=m["revision"], device=runtime["device"])
    if cuda:
        model.half()
    model.max_seq_length = m["max_len"]
    model.eval()
    enc = lambda texts, p: model.encode([p + seg(x) for x in texts], batch_size=Z.DENSE_BATCH_SIZE, normalize_embeddings=True,
                                        convert_to_numpy=True, show_progress_bar=False).astype(np.float32)
    dv = enc([d["text"] for d in docs], m["dp"])
    qv = {q["query_id"]: v for q, v in zip(all_q, enc([q["text"] for q in all_q], m["qp"]))}
    del model
    free(cuda)

    args.out.mkdir(parents=True, exist_ok=True)
    meta = {"dense": args.dense, "dense_name": m["name"], "dense_revision": m["revision"], "rrf_k": None if args.no_bm25 else Z.RRF_K,
            "bm25": not args.no_bm25, "pool_size": 100,
            "counts": {"docs": len(docs)}, "dataset_sha256": hashes, "recall@30": {}, "sufficient@30": {},
            "smoke": {"limit_queries": args.limit_queries or None, "limit_docs": args.limit_docs or None}}
    for s, d in data.items():
        rows, rec, suf = [], [], []
        for q in qids[s]:
            dense = score_ordered(doc_ids, dv @ qv[q], {})
            if args.no_bm25:
                ranked = dense[:100]
            else:
                hr, _ = fusion.rrf_rank({q: bm25.pop(q)}, {q: bm25_pos[q]}, {q: dense}, [q])
                ranked = hr[q][:100]
            rows.append({"query_id": q, "ranked": ranked})
            top = set(ranked[:Z.CANDIDATE_K])
            rec.append(len(d["qrels"][q] & top) / len(d["qrels"][q]))
            suf.append(float(any(b <= top for b in d["evidence"][q])))
        (args.out / f"pools-{s}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
        meta["counts"][s] = len(rows)
        meta["recall@30"][s], meta["sufficient@30"][s] = float(np.mean(rec)), float(np.mean(suf))
        print(s, len(rows), "recall@30", round(meta["recall@30"][s], 4), "sufficient@30", round(meta["sufficient@30"][s], 4), flush=True)
    meta["seconds"] = round(perf_counter() - t0, 1)
    (args.out / "pools-meta.json").write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
