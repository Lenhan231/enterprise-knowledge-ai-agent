"""Copy of latency_pipeline.py with only GPU_RUN/CPU_RUN/OUT changed: CPU timing of C, E, F, G (same 10 dev questions).
Supplementary (post-freeze): latency of the WHOLE retrieval pipeline on one machine, which RQ4 left unmeasured.
One question at a time (batch 1), 3 warm-up + N timed dev questions (no accuracy is computed, no test question is read):
  encode question -> cosine with every window + max per article (MaxP) + top 30 -> rerank the 30 (MaxP windows) -> top 5.
Real corpus index (61,425 articles), real top-30 candidates, real article texts. Configurations (embedding + reranker):
  A  aiteam (first 510 tokens) + aiteamrr 512          B  aiteam MaxP + aiteamrr MaxP  (chosen configuration, 0.887)
  C  aiteam MaxP + RQ3 MaxP                            D  RQ2 MaxP + RQ3 MaxP          (compact pair)
  E  RQ2 MaxP + aiteamrr MaxP                          F  aiteam MaxP, no rerank    G  RQ2 MaxP, no rerank
GPU (T4, FP16): every configuration, N=100. CPU (FP32, 4 threads): A, B, D with N=10 (a 568M reranker over ~100 windows is slow).
Also reports corpus-encoding time, index size, parameters and peak GPU memory per configuration.
shortcut: configuration A uses window 0 of each article (first 510 tokens) as its vector instead of a separate 512-token
encoding; window 0 is the same text up to special tokens. Kernel inputs: ltrngnhn/zalo-rq3-test (RQ3 student)."""
import glob, json, statistics, subprocess, sys
from pathlib import Path
from time import perf_counter

BRANCH = "claude/project-thread-n0xsal"
N_GPU, N_CPU, WARM, K, STRIDE = 100, 10, 3, 30, 256
GPU_RUN, CPU_RUN, OUT = "", "FGCE", "latency-cpu-rest.json"  # CPU for the 4 configurations latency_pipeline.py v3 skipped; cheap first, E last
work = Path("/kaggle/working"); repo = Path("/tmp/src")
subprocess.run(["git", "clone", "-q", "--depth", "1", "-b", BRANCH, "https://github.com/Lenhan231/enterprise-knowledge-ai-agent.git", str(repo)], check=True)
print("commit", subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True).stdout)
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pyvi==0.1.1", "pytrec-eval-terrier"], check=True)
Z = repo / "artifacts/zalo-legal"
run = lambda *a: subprocess.run([sys.executable, *map(str, a)], check=True)
run(Z / "split.py", work / "split.json")
run(Z / "eval/dev_data.py", work / "split.json", work / "dev", "--part", "dev")

import numpy as np, torch
assert torch.cuda.is_available(), "Khong co GPU: Settings > Accelerator = GPU T4 x1 roi chay lai"
from huggingface_hub import snapshot_download
from sentence_transformers import SentenceTransformer
sys.path.insert(0, str(Z / "rq3")); sys.path.insert(0, str(repo / "artifacts/trunglam/rq1/tools")); sys.path.insert(0, str(repo / "artifacts/trunglam/rq1"))
import rerank as R  # rq3/rerank.py: load_ce, score_question (the code the accuracy runs used)
from data import load

data = load(work / "dev"); docs = data["docs"]; texts = [d["text"] for d in docs]
questions = [q["text"] for q in data["queries"][: N_GPU + WARM]]
print("articles", len(docs), "timing questions", len(questions))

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

# index: MaxP windows (510 / 512-prefix tokens, stride 256) with each model's tokenizer; encoded once, kept on CPU in FP16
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
    index[name] = dict(wv=wv, owner=torch.tensor(owner), first=torch.tensor(np.searchsorted(owner, np.arange(len(docs)))),
                       info=dict(windows=len(wins), dim=int(wv.shape[1]), corpus_encode_s=round(enc_s, 1), peak_gpu_mb_encode=round(torch.cuda.max_memory_allocated() / 2**20),
                                 index_fp16_mb=round(wv.numel() * 2 / 2**20, 1), params_m=round(sum(p.numel() for p in m.parameters()) / 1e6, 1)))
    print(name, index[name]["info"], flush=True); del m; torch.cuda.empty_cache()

CONFIGS = {"A": ("aiteam", "aiteamrr", False), "B": ("aiteam", "aiteamrr", True), "C": ("aiteam", "rq3", True), "D": ("rq2", "rq3", True),
           "E": ("rq2", "aiteamrr", True), "F": ("aiteam", None, True), "G": ("rq2", None, True)}
sync = lambda dev: torch.cuda.synchronize() if dev == "cuda" else None
stats = lambda xs: {"median_ms": round(statistics.median(xs), 1), "p95_ms": round(sorted(xs)[int(0.95 * (len(xs) - 1))], 1), "mean_ms": round(statistics.fmean(xs), 1), "n": len(xs)}

def time_config(key, device, n):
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

res = {"index": {k: v["info"] for k, v in index.items()}, "gpu": {}, "cpu": {}, "machine": {"gpu": torch.cuda.get_device_name(),
       "cpu": next((l.split(":", 1)[1].strip() for l in open("/proc/cpuinfo") if l.startswith("model name")), None)}}
for k in GPU_RUN:
    res["gpu"][k] = time_config(k, "cuda", N_GPU); print("gpu", k, res["gpu"][k]["total"], flush=True)
    (work / OUT).write_text(json.dumps(res, indent=1))
torch.set_num_threads(4)
for k in CPU_RUN:
    res["cpu"][k] = time_config(k, "cpu", N_CPU); print("cpu", k, res["cpu"][k]["total"], flush=True)
    (work / OUT).write_text(json.dumps(res, indent=1))

names = {"A": "aiteam 512 + aiteamrr 512", "B": "aiteam MaxP + aiteamrr MaxP", "C": "aiteam MaxP + RQ3 MaxP", "D": "RQ2 MaxP + RQ3 MaxP (compact)",
         "E": "RQ2 MaxP + aiteamrr MaxP", "F": "aiteam MaxP, no rerank", "G": "RQ2 MaxP, no rerank"}
print("\n| Cấu hình | Thiết bị | Tổng (median ms) | p95 | Mã hoá câu hỏi | Tìm top 30 | Rerank | Cặp/câu | GPU đỉnh (MB) |\n|---|---|---:|---:|---:|---:|---:|---:|---:|")
for dev in ("gpu", "cpu"):
    for k, r in res[dev].items():
        print(f"| {k} {names[k]} | {dev} | {r['total']['median_ms']} | {r['total']['p95_ms']} | {r['query_encode']['median_ms']} | {r['search_top30']['median_ms']} | "
              f"{r['rerank']['median_ms'] if r['rerank'] else '–'} | {r['pairs_per_question']} | {r.get('peak_gpu_mb_query', '–')} |")
print(json.dumps(res["index"]))
