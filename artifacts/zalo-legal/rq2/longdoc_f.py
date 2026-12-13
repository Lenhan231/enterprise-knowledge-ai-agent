#!/usr/bin/env python3
"""RQ2 experiment F (no training): AITeamVN reads only the first 512 tokens of each article, and about half of the gold
articles are longer. Same base model, same questions; only how the corpus side reads an article changes:
  trunc512  : first 512 tokens (RQ1 baseline, reference)
  maxp512   : article cut into 512-token windows overlapping by half; article score = max window cosine (MaxP)
  full1024 / full2048 : one vector from the first 1024 / 2048 tokens (the model was trained at 2048)
Scored on dev by eval/score.py (raw and --collapse-duplicates, reference = trunc512); corpus encoding time and vector
count reported; per-question search cost grows only with the number of vectors.

  python longdoc_f.py --dataset-root /tmp/zalo-dev --split split.json --out out/
"""
from __future__ import annotations

import argparse
from pathlib import Path
from time import perf_counter

import common as C
import numpy as np
from evaluate import score, score_ordered, write_run


def windows(tok, text: str, size: int, stride: int) -> list[str]:
    """Token windows of `size` (special tokens excluded) every `stride` tokens, decoded back to text; one window if short."""
    ids = tok(text, add_special_tokens=False)["input_ids"]
    if len(ids) <= size:
        return [text]
    starts = list(range(0, len(ids) - size, stride)) + [len(ids) - size]
    return [tok.decode(ids[s: s + size]) for s in starts]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dataset-root", type=Path, required=True)
    ap.add_argument("--split", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    import torch
    a.out.mkdir(parents=True, exist_ok=True)
    cfg = C.MODELS["aiteam"]
    data = C.load(a.dataset_root)
    dev = set(C.json.loads(a.split.read_text(encoding="utf-8"))["dev"])
    qs = data["queries"]
    assert all(q["query_id"] in dev for q in qs), "dev questions only"
    qids, texts = [q["query_id"] for q in qs], [q["text"] for q in qs]
    docs, doc_ids = data["docs"], [d["_id"] for d in data["docs"]]
    model = C.load_model(cfg, "cuda")
    tok = model.tokenizer
    lens = np.array([len(tok(d["text"], add_special_tokens=False)["input_ids"]) for d in docs])
    gold = {d for q in qids for d in data["qrels"][q]}
    glens = np.array([lens[i] for i, d in enumerate(doc_ids) if d in gold])
    meta = {"model": f"{cfg['name']}@{cfg['revision']}", "n_docs": len(docs), "gpu": torch.cuda.get_device_name(),
            "doc_tokens": {"median": int(np.median(lens)), "p90": int(np.percentile(lens, 90)), "over_510": int((lens > 510).sum())},
            "dev_gold_tokens": {"n": len(glens), "median": int(np.median(glens)), "over_510": int((glens > 510).sum()),
                                "over_1022": int((glens > 1022).sum()), "over_2046": int((glens > 2046).sum())}}
    print("lengths", meta, flush=True)
    qv = C.encode(model, texts, cfg["qp"])  # questions are short (<= 47 tokens): max_len does not matter for them

    variants = {"trunc512": (512, None), "maxp512": (512, 256), "full1024": (1024, None), "full2048": (2048, None)}
    ref, results = a.out / "run_trunc512.jsonl", {}
    for tag, (size, stride) in variants.items():
        model.max_seq_length = size
        if stride:
            parts = [windows(tok, d["text"], size - 2, stride) for d in docs]
            owner = np.repeat(np.arange(len(docs)), [len(p) for p in parts])
            texts_c = [t for p in parts for t in p]
        else:
            owner, texts_c = np.arange(len(docs)), [d["text"] for d in docs]
        torch.cuda.synchronize()
        t = perf_counter()
        dv = C.encode(model, texts_c, cfg["dp"])
        torch.cuda.synchronize()
        secs = perf_counter() - t
        starts = np.flatnonzero(np.r_[True, owner[1:] != owner[:-1]])
        ranked, scores = {}, {}
        for i, q in enumerate(qids):
            s = np.maximum.reduceat(dv @ qv[i], starts)  # MaxP; identity when one vector per article
            ranked[q] = score_ordered(doc_ids, s, scores.setdefault(q, {}))
        run = a.out / f"run_{tag}.jsonl"
        write_run(run, ranked, scores)
        r = {"raw": score(a.dataset_root, run, None if run == ref else ref, a.out / f"score_{tag}.json"),
             "collapsed": score(a.dataset_root, run, None if run == ref else ref, a.out / f"score_{tag}_c.json", True)}
        results[tag] = {"max_len": size, "stride": stride, "n_vectors": len(dv), "corpus_encode_seconds": round(secs, 1),
                        "peak_gpu_mb": C.peak_mb(), "metrics": r}
        m = r["raw"]["run"]
        print(tag, {k: round(m[k], 4) for k in ("ndcg@10", "full_evidence@5", "hit@1", "recall@30", "recall@100") if k in m},
              {"vectors": len(dv), "encode_s": round(secs, 1)}, r["raw"].get("ndcg10_diff_vs_reference"), flush=True)
        del dv
        torch.cuda.empty_cache()
    C.write_json(a.out / "longdoc_f.json", {"meta": meta, "results": results})
    print("DONE", flush=True)


if __name__ == "__main__":
    main()
