"""Supplementary (post-freeze): the latency test of latency_pipeline.py repeated on every RQ4 cross-domain set.
Per set: encode the set's own corpus into MaxP windows (510 / 512-prefix tokens, stride 256) with each embedder, then time
one question at a time (batch 1, 3 warm-up + N timed questions, GPU T4 FP16) through 5 configurations:
  B  aiteam MaxP + aiteamrr MaxP (chosen)   C  aiteam MaxP + RQ3 MaxP   D  RQ2 MaxP + RQ3 MaxP (compact)
  F  aiteam MaxP, no rerank                 G  RQ2 MaxP, no rerank
No accuracy is computed here (accuracy = frozen RQ4 runs). ALQAC 2024 is skipped: same 2,249-article corpus as ALQAC 2023.
Kernel inputs: anquocc/crossdomain-data-prep (legal-crossdomain-eval/*), ltrngnhn/zalo-rq3-test (RQ3 student)."""
import glob, json, statistics, subprocess, sys
from pathlib import Path
from time import perf_counter

BRANCH = "claude/project-thread-n0xsal"
N_GPU, WARM, K, STRIDE = 100, 3, 30, 256
SKIP = {"alqac2024"}
work = Path("/kaggle/working"); repo = Path("/tmp/src")
subprocess.run(["git", "clone", "-q", "--depth", "1", "-b", BRANCH, "https://github.com/Lenhan231/enterprise-knowledge-ai-agent.git", str(repo)], check=True)
print("commit", subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True).stdout)
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pyvi==0.1.1", "pytrec-eval-terrier"], check=True)
Z = repo / "artifacts/zalo-legal"

import numpy as np, torch
assert torch.cuda.is_available(), "Khong co GPU: Settings > Accelerator = GPU T4 x1 roi chay lai"
from huggingface_hub import snapshot_download
from sentence_transformers import SentenceTransformer
sys.path.insert(0, str(Z / "rq3")); sys.path.insert(0, str(repo / "artifacts/trunglam/rq1/tools")); sys.path.insert(0, str(repo / "artifacts/trunglam/rq1"))
import rerank as R  # rq3/rerank.py: load_ce, score_question (the code the accuracy runs used)
from data import load

roots = {Path(p).parent.name: Path(p).parent for p in glob.glob("/kaggle/input/**/legal-crossdomain-eval/*/corpus.jsonl", recursive=True)}
roots = {k: v for k, v in sorted(roots.items()) if k not in SKIP}
print("sets", list(roots)); assert roots, "attach kernel output anquocc/crossdomain-data-prep"

def find(pattern):
    hits = sorted({str(Path(p).parent) for p in glob.glob(f"/kaggle/input/**/{pattern}/model.safetensors", recursive=True)}); assert hits, pattern
    return hits[0]
RQ3 = find("7_distill-seed42/best")
RQ2 = f"{snapshot_download('EroEroz/zalo-legal-e5small-distill', allow_patterns=['s42/*'])}/s42"
EMB = {"aiteam": dict(path="AITeamVN/Vietnamese_Embedding", rev="dea33aa1ab339f38d66ae0a40e6c40e0a9249568", qp="", dp=""),
       "rq2": dict(path=RQ2, rev=None, qp="query: ", dp="passage: ")}
RERANK = {"aiteamrr": "aiteamrr", "rq3": RQ3}

def load_emb(name, device):
    e = EMB[name]; kw = {"revision": e["rev"]} if e["rev"] else {}
    m = SentenceTransformer(e["path"], device=device, **kw); m.max_seq_length = 512
    return m.half() if device == "cuda" else m.float()

CONFIGS = {"B": ("aiteam", "aiteamrr", True), "C": ("aiteam", "rq3", True), "D": ("rq2", "rq3", True), "F": ("aiteam", None, True), "G": ("rq2", None, True)}

def build_index(texts):
    index = {}
    for name in EMB:
        m = load_emb(name, "cuda"); tok = m.tokenizer; e = EMB[name]
        size = 512 - 2 - len(tok(e["dp"], add_special_tokens=False)["input_ids"])
        wins, owner = [], []
        for i, t in enumerate(texts):
            ids = tok(t, add_special_tokens=False)["input_ids"]
            starts = [0] if len(ids) <= size else list(range(0, len(ids) - size, STRIDE)) + [len(ids) - size]
            for s0 in starts: wins.append(t if len(starts) == 1 else tok.decode(ids[s0: s0 + size])); owner.append(i)
        torch.cuda.synchronize(); torch.cuda.reset_peak_memory_stats(); t0 = perf_counter()
        wv = m.encode([e["dp"] + w for w in wins], batch_size=64, normalize_embeddings=True, convert_to_tensor=True, show_progress_bar=False).half().cpu()
        torch.cuda.synchronize(); enc_s = perf_counter() - t0
        index[name] = dict(wv=wv, owner=torch.tensor(owner), first=torch.tensor(np.searchsorted(owner, np.arange(len(texts)))),
                           info=dict(windows=len(wins), dim=int(wv.shape[1]), corpus_encode_s=round(enc_s, 1), peak_gpu_mb_encode=round(torch.cuda.max_memory_allocated() / 2**20),
                                     index_fp16_mb=round(wv.numel() * 2 / 2**20, 1)))
        print(name, index[name]["info"], flush=True); del m; torch.cuda.empty_cache()
    return index

sync = lambda dev: torch.cuda.synchronize() if dev == "cuda" else None
stats = lambda xs: {"median_ms": round(statistics.median(xs), 1), "p95_ms": round(sorted(xs)[int(0.95 * (len(xs) - 1))], 1), "mean_ms": round(statistics.fmean(xs), 1), "n": len(xs)}

def time_config(key, device, n, index, docs, texts, questions):
    emb_name, rr_name, maxp = CONFIGS[key]; e = EMB[emb_name]; ix = index[emb_name]
    if device == "cuda": torch.cuda.empty_cache(); torch.cuda.reset_peak_memory_stats()
    m = load_emb(emb_name, device)
    ce = R.load_ce(RERANK[rr_name], device) if rr_name else None
    wv = ix["wv"].to(device) if device == "cuda" else ix["wv"].float()
    owner, first, nd = ix["owner"].to(device), ix["first"].to(device), len(docs)
    enc, srch, rer, tot, pairs = [], [], [], [], []
    for i, q in enumerate(questions[: n + WARM]):
        sync(device); t0 = perf_counter()
        qv = m.encode([e["qp"] + q], normalize_embeddings=True, convert_to_tensor=True, show_progress_bar=False)[0].to(wv.dtype)
        sync(device); t1 = perf_counter()
        sc = (wv @ qv).float()
        sc = torch.full((nd,), -2.0, device=device).scatter_reduce_(0, owner, sc, "amax") if maxp else sc[first]
        cand = torch.topk(sc, K).indices.cpu().tolist()  # .cpu() waits for the GPU
        t2 = perf_counter()
        if ce:
            best, npair = R.score_question(ce, q, [texts[j] for j in cand], 512, rr_name != "aiteamrr" or maxp)
            cand = [cand[j] for j in sorted(range(K), key=lambda j: -best[j])]
        else: npair = 0
        top5 = cand[:5]; t3 = perf_counter()
        if i >= WARM: enc.append((t1 - t0) * 1e3); srch.append((t2 - t1) * 1e3); rer.append((t3 - t2) * 1e3); tot.append((t3 - t0) * 1e3); pairs.append(npair)
    out = {"emb": emb_name, "reranker": rr_name, "maxp_rerank": bool(ce) and (rr_name != "aiteamrr" or maxp), "device": device, "total": stats(tot), "query_encode": stats(enc),
           "search_top30": stats(srch), "rerank": stats(rer) if ce else None, "pairs_per_question": round(statistics.fmean(pairs), 1)}
    if device == "cuda": out["peak_gpu_mb_query"] = round(torch.cuda.max_memory_allocated() / 2**20)
    else: out["torch_threads"] = torch.get_num_threads()
    del m, ce, wv; torch.cuda.empty_cache(); return out

res = {"machine": {"gpu": torch.cuda.get_device_name()}, "sets": {}}
for set_name, root in roots.items():
    data = load(root); docs = data["docs"]; texts = [d["text"] for d in docs]
    questions = [q["text"] for q in data["queries"][: N_GPU + WARM]]
    print("==", set_name, "units", len(docs), "timing questions", len(questions), flush=True)
    index = build_index(texts)
    r = res["sets"][set_name] = {"units": len(docs), "index": {k: v["info"] for k, v in index.items()}, "gpu": {}}
    for k in CONFIGS:
        r["gpu"][k] = time_config(k, "cuda", N_GPU, index, docs, texts, questions); print(set_name, k, r["gpu"][k]["total"], flush=True)
        (work / "latency-rq4.json").write_text(json.dumps(res, indent=1))
    del index; torch.cuda.empty_cache()

print("\n| Bộ | Đơn vị | Cấu hình | median ms | p95 | rerank median | cặp/câu |\n|---|---:|---|---:|---:|---:|---:|")
for s, r in res["sets"].items():
    for k, g in r["gpu"].items():
        print(f"| {s} | {r['units']} | {k} | {g['total']['median_ms']} | {g['total']['p95_ms']} | {g['rerank']['median_ms'] if g['rerank'] else '–'} | {g['pairs_per_question']} |")
print(json.dumps({s: r["index"] for s, r in res["sets"].items()}))
