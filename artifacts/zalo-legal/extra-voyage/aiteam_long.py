"""Supplementary (post-freeze, 22/12): aiteam reading the first 1,024 / 2,048 tokens of each article as ONE vector, for the RQ4 table.
  H  aiteam 1024, no rerank      I  aiteam 2048, no rerank      J  aiteam 2048 + aiteamrr MaxP
Zalo test quality for the three (I must reproduce RQ2's f_full2048 = 0.8720) and dev quality (dev H 0.842, I 0.845 in RQ2 experiment F),
corpus-encoding time / peak memory / index size as in encode_a.py, and ms per question as in latency_pipeline.py (3 warm-up + 100 dev
questions, batch 1). Control for the machine: RQ2 MaxP index and configuration G (21/12: 180.6 s, 599 MB, 24 ms).
Kaggle: GPU T4 x1, Internet on, no kernel input, no secret. About 1.5 hours. Rankings are saved, so B is compared pairwise later."""
import json, statistics, subprocess, sys
from pathlib import Path
from time import perf_counter

BRANCH, N, WARM, K, STRIDE = "claude/project-thread-n0xsal", 100, 3, 30, 256
work = Path("/kaggle/working"); repo = Path("/tmp/src")
if not repo.exists():
    subprocess.run(["git", "clone", "-q", "--depth", "1", "-b", BRANCH, "https://github.com/Lenhan231/enterprise-knowledge-ai-agent.git", str(repo)], check=True)
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pyvi==0.1.1", "pytrec-eval-terrier"], check=True)
Z = repo / "artifacts/zalo-legal"
run = lambda *a: subprocess.run([sys.executable, *map(str, a)], check=True)
root = {"dev": work / "dev", "test": Path("/tmp/zalo-test")}
run(Z / "split.py", work / "split.json")
run(Z / "eval/dev_data.py", work / "split.json", root["dev"], "--part", "dev")
run(repo / "artifacts/trunglam/rq1/tools/zalo.py", root["test"])

import numpy as np, torch
assert torch.cuda.is_available(), "Khong co GPU: Settings > Accelerator = GPU T4 x1 roi chay lai"
from huggingface_hub import snapshot_download
from sentence_transformers import SentenceTransformer
sys.path[:0] = [str(Z / "rq3"), str(repo / "artifacts/trunglam/rq1/tools"), str(repo / "artifacts/trunglam/rq1")]
import rerank as R
from data import load

data = {p: load(r) for p, r in root.items()}
docs = data["test"]["docs"]; ids, texts = [d["_id"] for d in docs], [d["text"] for d in docs]
assert ids == [d["_id"] for d in data["dev"]["docs"]] and len(ids) == 61425
AITEAM = ("AITeamVN/Vietnamese_Embedding", "dea33aa1ab339f38d66ae0a40e6c40e0a9249568")
RQ2 = (f"{snapshot_download('EroEroz/zalo-legal-e5small-distill', allow_patterns=['s42/*'])}/s42", None)

def load_emb(spec, max_len):
    path, rev = spec
    m = SentenceTransformer(path, device="cuda", **({"revision": rev} if rev else {})).half(); m.max_seq_length = max_len; return m

def windows(tok, prefix):  # same cut as latency_pipeline.py
    size = 512 - 2 - len(tok(prefix, add_special_tokens=False)["input_ids"]); wins, owner = [], []
    for i, t in enumerate(texts):
        x = tok(t, add_special_tokens=False)["input_ids"]
        starts = [0] if len(x) <= size else list(range(0, len(x) - size, STRIDE)) + [len(x) - size]
        wins += [t] if len(starts) == 1 else [tok.decode(x[s: s + size]) for s in starts]; owner += [i] * len(starts)
    return [prefix + w for w in wins], owner

def encode_corpus(m, items):
    for bs in (64, 16, 4):  # smaller batches give the same vectors, only the time changes; the batch used is reported
        try:
            torch.cuda.empty_cache(); torch.cuda.synchronize(); torch.cuda.reset_peak_memory_stats(); t0 = perf_counter()
            v = m.encode(items, batch_size=bs, normalize_embeddings=True, convert_to_tensor=True, show_progress_bar=False).half().cpu()
            torch.cuda.synchronize(); s = perf_counter() - t0; break
        except torch.cuda.OutOfMemoryError: print("OOM at batch", bs, flush=True)
    else: raise RuntimeError("OOM at batch 4")
    return v, dict(vectors=len(items), dim=int(v.shape[1]), batch=bs, corpus_encode_s=round(s, 1),
                   peak_gpu_mb_encode=round(torch.cuda.max_memory_allocated() / 2**20), index_fp16_mb=round(v.numel() * 2 / 2**20, 1))

res = {"gpu": torch.cuda.get_device_name(), "index": {}, "quality": {}, "latency": {}}
save = lambda: (work / "aiteam-long.json").write_text(json.dumps(res, indent=1))
stats = lambda xs: {"median_ms": round(statistics.median(xs), 1), "p95_ms": round(sorted(xs)[int(0.95 * (len(xs) - 1))], 1), "mean_ms": round(statistics.fmean(xs), 1), "n": len(xs)}

def quality(name, part, f, ref=None):
    out = work / f"score-{name}-{part}.json"
    run(Z / "eval/score.py", "--dataset-root", root[part], "--run", f, "--out", out, *(["--reference", ref] if ref else []))
    r = json.loads(out.read_text()); s = r["run"] if "run" in r else r
    res["quality"][f"{name}-{part}"] = {k: s.get(k) for k in ("ndcg@10", "full_evidence@5", "full_evidence_questions", "hit@1", "recall@30")}
    if ref: res["quality"][f"{name}-{part}"]["ndcg10_diff_vs_norerank"] = r.get("ndcg10_diff_vs_reference")
    print(name, part, res["quality"][f"{name}-{part}"], flush=True); save()

def time_config(m, qp, wv, owner, ce):
    """Question -> top 30 -> (aiteamrr MaxP) -> top 5, one question at a time; same steps and timer as latency_pipeline.py."""
    wv, owner, tot, pairs = wv.to("cuda"), torch.tensor(owner, device="cuda"), [], []
    for i, q in enumerate(x["text"] for x in data["dev"]["queries"][: N + WARM]):
        torch.cuda.synchronize(); t0 = perf_counter()
        qv = m.encode([qp + q], normalize_embeddings=True, convert_to_tensor=True, show_progress_bar=False)[0].to(wv.dtype)
        sc = torch.full((len(ids),), -2.0, device="cuda").scatter_reduce_(0, owner, (wv @ qv).float(), "amax")
        cand = torch.topk(sc, K).indices.cpu().tolist(); npair = 0
        if ce:
            best, npair = R.score_question(ce, q, [texts[j] for j in cand], 512, True)
            cand = [cand[j] for j in sorted(range(K), key=lambda j: -best[j])]
        t1 = perf_counter()
        if i >= WARM: tot.append((t1 - t0) * 1e3); pairs.append(npair)
    return {**stats(tot), "pairs_per_question": round(statistics.fmean(pairs), 1)}

# control, then H and I
m = load_emb(RQ2, 512); items, owner = windows(m.tokenizer, "passage: ")
wv, res["index"]["control_rq2_maxp"] = encode_corpus(m, items)
res["latency"]["G_control"] = time_config(m, "query: ", wv, owner, None); print(res, flush=True); save(); del m, wv

for name, max_len in (("H_aiteam1024", 1024), ("I_aiteam2048", 2048)):
    m = load_emb(AITEAM, max_len)
    wv, res["index"][name] = encode_corpus(m, texts); print(name, res["index"][name], flush=True); save()
    res["latency"][name] = time_config(m, "", wv, range(len(ids)), None); print(res["latency"][name], flush=True); save()
    dv = wv.float().numpy()
    for part in ("dev", "test"):
        qs = data[part]["queries"]
        qv = m.encode([q["text"] for q in qs], batch_size=64, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False).astype(np.float32)
        rows = [{"query_id": q["query_id"], "ranked": [ids[j] for j in np.argsort(-(dv @ v), kind="stable")[:100]]} for q, v in zip(qs, qv)]
        f = work / f"{name}-{part}.jsonl"; f.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8"); quality(name, part, f)
got = res["quality"]["I_aiteam2048-test"]["ndcg@10"]
print("CONTROL aiteam 2048 test:", got, "expected 0.8720", "OK" if abs(got - 0.8720) < 0.003 else "MISMATCH", flush=True)

# J on the aiteam 2048 index (m, wv are still the 2048 ones)
ce = R.load_ce("aiteamrr", "cuda")
res["latency"]["J_aiteam2048+aiteamrr_maxp"] = time_config(m, "", wv, range(len(ids)), ce); print(res["latency"], flush=True); save()
del m, ce, wv; torch.cuda.empty_cache()
for part in ("dev", "test"):
    pool, f = work / f"I_aiteam2048-{part}.jsonl", work / f"J_aiteam2048+aiteamrr_maxp-{part}.jsonl"
    run(Z / "rq3/rerank.py", "--model", "aiteamrr", "--pools-file", pool, "--dataset-root", root[part], "--out", f, "--device", "cuda", "--maxp")
    quality("J_aiteam2048+aiteamrr_maxp", part, f, pool)
print("KET QUA:", json.dumps(res))
