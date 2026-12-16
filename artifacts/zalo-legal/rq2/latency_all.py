#!/usr/bin/env python3
"""Timing of every RQ2 configuration on ONE machine (README "Thời gian: đo trên cùng một máy", 2026-12-16).
Timing only: no accuracy number, no test question (103 dev questions: 3 warm-up + 100 timed, one at a time).
One process per (row, part), so load time and peak RAM are per configuration.

  --part gpu  : load time, real corpus encoding (GPU FP16: seconds, peak GPU MB, index size), per-question latency
  --part cpu  : load time, per-question latency FP32 at 4 and 1 threads (+ int8 for INT8 rows), peak RAM
  --part bm25 : RQ1 BM25 index build and per-question search (Python, as used for accuracy) + RRF / weighted fusion
                on top of e5 (c), from the real e5 (c) window vectors written by its gpu part
  --part report: one markdown table from every json

Per-question search = cosine with the corpus (or window) matrix [+ max per article for MaxP] + topk 100, as
latency.py / small_g.time_maxp (random unit vectors of the real shape: search time does not depend on values).
"""
import argparse
import copy
import gc
import json
import resource
import sys
from pathlib import Path
from time import perf_counter

import common as C
import numpy as np
from latency import stats
from small_g import STUDENT, TEACHER, article_windows, maxp, time_maxp

BGEM3 = C.MODELS["bgem3"]
# row -> (config, model folder or None = published model at its pinned revision, reading)
ROWS = {
    "aiteam512": (TEACHER, None, "trunc"),
    "aiteam_ft": (TEACHER, "aiteam_ft", "trunc"),
    "bgem3": (BGEM3, None, "trunc"),
    "bgem3_ft": (BGEM3, "bgem3_ft", "trunc"),
    "aiteam_maxp512": (TEACHER, None, "maxp"),
    "aiteam1024": ({**TEACHER, "max_len": 1024}, None, "trunc"),
    "aiteam2048": ({**TEACHER, "max_len": 2048}, None, "trunc"),
    "e5_base": (STUDENT, None, "maxp"),
    "e5_b": (STUDENT, "e5_b", "maxp"),
    "e5_c": (STUDENT, "e5_c", "maxp"),
}
INT8 = {"aiteam512", "e5_c"}  # README rows 5 and 12
W_HYB = 0.3


def layout(cfg, reading, docs, cache):
    """(corpus texts, starts): one text per article (trunc) or MaxP 512 windows of each article."""
    if reading == "trunc":
        return [d["text"] for d in docs], np.arange(len(docs))
    from transformers import AutoTokenizer
    tok = AutoTokenizer.from_pretrained(cfg["name"], revision=cfg["revision"])
    return article_windows(tok, docs, cfg, cache)


def ram_mb():
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 1)  # Linux: KiB


# shortcut: trunc rows also go through time_maxp (scatter max over identity owners, ~0.1-0.3 ms extra); kept so
# every row is timed by the same code.
def part_gpu(row, a, data):
    import torch
    cfg, folder, reading = ROWS[row]
    texts, starts = layout(cfg, reading, data["docs"], a.cache)
    t = perf_counter()
    m = C.load_model(cfg, "cuda", folder and str(a.models / folder))
    load_s = perf_counter() - t
    torch.cuda.reset_peak_memory_stats()
    torch.cuda.synchronize()
    t = perf_counter()
    wv = C.encode(m, texts, cfg["dp"])
    enc_s = perf_counter() - t
    if row == "e5_c":
        np.save(a.cache / "e5_c_windows.npy", wv)
    n, dim = wv.shape
    q = [x["text"] for x in data["queries"][: a.n + 3]]
    return {"load_s": round(load_s, 1), "corpus_encode_s": round(enc_s, 1), "peak_gpu_mb": C.peak_mb(),
            "n_vectors": n, "dim": dim, "index_fp16_mb": round(n * dim * 2 / 2**20, 1),
            "index_fp32_mb": round(n * dim * 4 / 2**20, 1),
            "params_m": round(sum(p.numel() for p in m.parameters()) / 1e6, 1),
            "latency": time_maxp(m, cfg, q, n, starts, len(data["docs"]), "cuda"), "gpu": torch.cuda.get_device_name()}


def part_cpu(row, a, data):
    import torch
    cfg, folder, reading = ROWS[row]
    texts, starts = layout(cfg, reading, data["docs"], a.cache)
    n_w = len(texts)
    del texts
    q = [x["text"] for x in data["queries"][: a.n + 3]]
    t = perf_counter()
    m = C.load_model(cfg, "cpu", folder and str(a.models / folder))
    out = {"load_s": round(perf_counter() - t, 1)}
    variants = {"fp32": m}
    if row in INT8:
        variants["int8"] = torch.ao.quantization.quantize_dynamic(copy.deepcopy(m), {torch.nn.Linear}, dtype=torch.qint8)
    for name, mm in variants.items():
        for th in (4, 1):
            torch.set_num_threads(th)
            out[f"{name}_t{th}"] = time_maxp(mm, cfg, q, n_w, starts, len(data["docs"]), "cpu")
            print(row, name, th, "threads", round(out[f"{name}_t{th}"]["total"]["median_ms"], 1), "ms", flush=True)
    out["peak_ram_mb"] = ram_mb()
    return out


def part_bm25(a, data):
    """RQ1 bm25_rank (index build + scoring in one call): per-question = (T(n+3) - T(3)) / n, build = T(3) - 3 x that.
    Fusion: real e5 (c) MaxP top 100 + BM25, timed per question with RQ1 rrf_rank and hybrid_g.weighted."""
    import methods.common as mc
    from hybrid_g import weighted
    from methods import fusion, lexical
    mc.TOP_K = 100  # keep BM25 scores of the top 100 (weighted fusion needs them); ranking itself unchanged
    docs, qs = data["docs"], data["queries"][: a.n + 3]
    t = perf_counter()
    lexical.bm25_rank(docs, qs[:3], deterministic_terms=True)
    t3 = perf_counter() - t
    t = perf_counter()
    bm, top, pos = lexical.bm25_rank(docs, qs, deterministic_terms=True)
    tn = perf_counter() - t
    per_q = (tn - t3) / a.n
    out = {"bm25_index_build_s": round(t3 - 3 * per_q, 1), "bm25_search_ms_per_question": round(per_q * 1000, 1),
           "bm25_ram_mb": ram_mb()}
    from transformers import AutoTokenizer
    tok = AutoTokenizer.from_pretrained(STUDENT["name"], revision=STUDENT["revision"])
    _, starts = article_windows(tok, docs, STUDENT, a.cache)
    m = C.load_model(STUDENT, "cpu", str(a.models / "e5_c"))
    qv = C.encode(m, [q["text"] for q in qs], STUDENT["qp"])
    ids = [d["_id"] for d in docs]
    scores = maxp(np.load(a.cache / "e5_c_windows.npy"), qv, starts)
    qids = [q["query_id"] for q in qs]
    dense = {q: [ids[j] for j in np.argsort(-s, kind="stable")[:100]] for q, s in zip(qids, scores)}
    dsc = {q: {ids[j]: float(s[j]) for j in np.argsort(-s, kind="stable")[:100]} for q, s in zip(qids, scores)}
    rrf, wt = [], []
    for i, q in enumerate(qids):
        t = perf_counter()
        fusion.rrf_rank(bm, pos, {q: dense[q]}, [q])
        m1 = perf_counter()
        weighted(top, {q: dsc[q]}, W_HYB)
        if i >= 3:
            rrf.append((m1 - t) * 1000)
            wt.append((perf_counter() - m1) * 1000)
    out.update(rrf_fusion=stats(rrf), weighted_fusion=stats(wt))
    return out


def report(a):
    r = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(a.out.glob("*.json"))}
    med = lambda d: d and round(d["total"]["median_ms"], 1)
    lines = ["| Dòng | GPU ms/câu | CPU FP32 4 luồng | CPU FP32 1 luồng | CPU int8 4 / 1 luồng | Mã hoá kho GPU (s) | Kho FP16 (MB) | "
             "Model (triệu tham số) | Nạp model GPU / CPU (s) | RAM đỉnh CPU (MB) |", "|---" * 10 + "|"]
    for row in ROWS:
        gp, cp = r.get(f"{row}_gpu", {}), r.get(f"{row}_cpu", {})
        i8 = f"{med(cp.get('int8_t4'))} / {med(cp.get('int8_t1'))}" if "int8_t4" in cp else "–"
        lines.append(f"| {row} | {med(gp.get('latency'))} | {med(cp.get('fp32_t4'))} | {med(cp.get('fp32_t1'))} | {i8} | "
                     f"{gp.get('corpus_encode_s')} | {gp.get('index_fp16_mb')} | {gp.get('params_m')} | "
                     f"{gp.get('load_s')} / {cp.get('load_s')} | {cp.get('peak_ram_mb')} |")
    b = r.get("bm25", {})
    lines += ["", f"BM25 (RQ1, Python): dựng chỉ mục {b.get('bm25_index_build_s')} s, tìm {b.get('bm25_search_ms_per_question')} "
              f"ms/câu, RAM {b.get('bm25_ram_mb')} MB; gộp RRF {round(b.get('rrf_fusion', {}).get('median_ms') or 0, 2)} ms, "
              f"gộp có trọng số {round(b.get('weighted_fusion', {}).get('median_ms') or 0, 2)} ms (trung vị, mỗi câu)."]
    meta = r.get("meta", {})
    lines += ["", f"Máy: {meta}"]
    (a.out / "latency_all.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--part", choices=["gpu", "cpu", "bm25", "report", "meta"], required=True)
    ap.add_argument("--row", choices=sorted(ROWS))
    ap.add_argument("--dev-root", type=Path)
    ap.add_argument("--models", type=Path, help="folders aiteam_ft, bgem3_ft, e5_b, e5_c (SentenceTransformer)")
    ap.add_argument("--cache", type=Path)
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args()
    a.out.mkdir(parents=True, exist_ok=True)
    if a.part == "report":
        return report(a)
    if a.part == "meta":
        import platform
        import sentence_transformers
        import torch
        cpu = next((l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name")), None)
        import os
        return C.write_json(a.out / "meta.json", {"cpu": cpu, "cpu_count": os.cpu_count(), "python": platform.python_version(),
                            "gpu": torch.cuda.get_device_name() if torch.cuda.is_available() else None,
                            "torch": torch.__version__, "sentence_transformers": sentence_transformers.__version__})
    a.cache.mkdir(parents=True, exist_ok=True)
    data = C.load(a.dev_root)
    assert len(data["queries"]) >= a.n + 3, "need n + 3 dev questions"
    if a.part == "bm25":
        res = part_bm25(a, data)
        C.write_json(a.out / "bm25.json", res)
    else:
        res = (part_gpu if a.part == "gpu" else part_cpu)(a.row, a, data)
        C.write_json(a.out / f"{a.row}_{a.part}.json", res)
    print(a.part, a.row, json.dumps(res)[:400], flush=True)


if __name__ == "__main__":
    sys.exit(main())
