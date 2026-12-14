"""RQ3 post-freeze appendix: zero-shot jina-reranker-v2 on the frozen RQ3 pool (Colab T4).
Kaggle (transformers 5.20) could not load jina's remote code, so jina runs here under transformers<5.
aiteamrr is rerun in the same VM as the reference and sanity check (test must give 0.8522 / 0.8837 / 0.8687)."""
import csv, json, subprocess, sys, time
from pathlib import Path
import numpy as np

REPO = "https://github.com/Lenhan231/enterprise-knowledge-ai-agent.git"
COMMIT = "9cdd0a6bb413890abd8dd7e9ebd9d4ebf5901ac0"   # code that ran the RQ3 test
JINA = ("jinaai/jina-reranker-v2-base-multilingual", "9cfeff2df7d40d1b78e75e5e9cebec92a99813c9")
work = Path("/content/rq3"); repo = work / "src"; data = Path("/tmp/zalo"); pools = Path("/tmp/pools")
def sh(*a):
    r = subprocess.run([str(x) for x in a], capture_output=True, text=True)
    if r.returncode:
        print("FAILED:", " ".join(map(str, a)), "\n--- stdout tail ---\n", r.stdout[-3000:], "\n--- stderr tail ---\n", r.stderr[-6000:], flush=True)
        raise SystemExit(1)
    return r
py = lambda *a: sh(sys.executable, *a)
log = lambda *a: print(time.strftime("%H:%M:%S"), *a, flush=True)

Z = repo / "artifacts/zalo-legal"
if not (work / "pool.done").exists():   # a re-run in a kept session skips setup
    import shutil; shutil.rmtree(repo, ignore_errors=True)
    repo.mkdir(parents=True); data.mkdir(exist_ok=True)
    for a in (["init", "-q"], ["remote", "add", "origin", REPO],
              ["sparse-checkout", "set", "artifacts/trunglam/rq1", "artifacts/zalo-legal", "src/core/retrieval"],
              ["fetch", "-q", "--depth=1", "--filter=blob:none", "origin", COMMIT], ["checkout", "-q", COMMIT]):
        sh("git", "-C", repo, *a)
    # Phase A: same library versions as the Kaggle RQ3 test kernel
    py("-m", "pip", "install", "-q", "pyvi==0.1.1", "pytrec-eval-terrier", "sentence-transformers==5.7.0", "transformers==5.20.2",
       "protobuf==7.36.1")  # Colab's preinstalled protobuf 6.x cannot load sentencepiece's generated module
    py(Z / "split.py", data / "split.json")
    py(repo / "artifacts/trunglam/rq1/tools/zalo.py", data / "test")
    py(Z / "eval/dev_data.py", data / "split.json", data / "dev")
    py(Z / "eval/dev_data.py", data / "split.json", data / "train", "--part", "train")
    log("data ready; building pool")
    py(Z / "rq3/pools.py", "--dense", "aiteam", "--no-bm25", "--train-root", data / "train", "--dev-root", data / "dev",
       "--test-root", data / "test", "--out", pools, "--device", "cuda")
    (work / "pool.done").write_text("ok")
log("pool ready")

wrap = work / "wrap.py"
wrap.write_text(f'''import sys, torch
sys.path.insert(0, {str(Z / "rq3")!r})
import rerank
from sentence_transformers import CrossEncoder
orig = rerank.load_ce
def load_ce(model, device, max_len=None):
    if model != "jina":
        return orig(model, device, max_len)
    ce = CrossEncoder({JINA[0]!r}, revision={JINA[1]!r}, max_length=max_len or rerank.Z.RERANK_MAX_LENGTH, device=device,
                      activation_fn=torch.nn.Identity(), trust_remote_code=True)
    ce.model.eval()
    if device == "cuda":
        ce.model.half()
    return ce
rerank.load_ce = load_ce
rerank.main()
''')
MODES = {"512": [], "1024": ["--max-len", 1024], "MaxP": ["--maxp"]}
RUNS, LAT = {}, {}
def go(m, mode, split):
    f = work / f"{split}-{m}-{mode}.jsonl"
    args = ["--model", m, "--pools-file", pools / f"pools-{split}.jsonl", "--dataset-root", data / split, "--device", "cuda", *MODES[mode]]
    t = time.time()
    py(wrap, *args, "--out", f)
    RUNS[m, mode, split] = f
    if split == "test":
        lat = work / f"lat-{m}-{mode}.json"
        py(wrap, *args, "--out", lat, "--latency", 50)
        LAT[m, mode] = json.loads(lat.read_text())
    log(split, m, mode, f"{time.time() - t:.0f}s")

for split in ("dev", "test"):
    for mode in MODES:
        go("aiteamrr", mode, split)
# Phase B: jina's remote code imports a helper removed in transformers 5
py("-m", "pip", "install", "-q", "transformers>=4.46,<5")
import importlib.metadata as md
log("phase B transformers", md.version("transformers"), "sentence-transformers", md.version("sentence-transformers"))
for split in ("dev", "test"):
    for mode in MODES:
        go("jina", mode, split)

# Scoring: score.py as in the main table + cluster bootstrap CI vs aiteamrr (same as Kaggle appendix 9.3)
import pytrec_eval
def score(f, split):
    a = [sys.executable, str(Z / "eval/score.py"), "--dataset-root", str(data / split), "--run", str(f)]
    return json.loads(subprocess.run(a, check=True, capture_output=True, text=True).stdout)["run"]
def gold(split):
    g = {}
    for r in csv.DictReader((data / split / "qrels.tsv").open(), delimiter="\t"):
        if int(r["score"]) > 0:
            g.setdefault(r["query_id"], {})[r["corpus_id"]] = int(r["score"])
    return g
rd = lambda p: {r["query_id"]: r["ranked"] for r in map(json.loads, Path(p).read_text().splitlines()) if r}
def perq(f, g):
    rk = rd(f)
    out = pytrec_eval.RelevanceEvaluator(g, {"ndcg_cut.10"}).evaluate({q: {d: float(len(rk[q]) - i) for i, d in enumerate(rk[q])} for q in g})
    return {q: out[q]["ndcg_cut_10"] for q in g}
def clusters(g):
    parent = {q: q for q in g}
    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]; x = parent[x]
        return x
    by = {}
    for q, ds in g.items():
        for d in ds:
            by.setdefault(d, []).append(q)
    for qs in by.values():
        for q in qs[1:]:
            parent[find(q)] = find(qs[0])
    cl = {}
    for q in g:
        cl.setdefault(find(q), []).append(q)
    return list(cl.values())
def cluster_ci(pa, pb, cl, B=10000):
    s = np.array([sum(pa[q] - pb[q] for q in c) for c in cl]); n = np.array([len(c) for c in cl])
    idx = np.random.default_rng(0).integers(0, len(cl), (B, len(cl)))
    return s.sum() / n.sum(), np.percentile(s[idx].sum(1) / n[idx].sum(1), [2.5, 97.5])
for split in ("dev", "test"):
    g = gold(split); cl = clusters(g)
    print(f"\n### {split} ({len(g)} câu, {len(cl)} cụm)\n")
    print("| Model | Đọc | nDCG@10 | FE@5 | Hiệu so với aiteamrr | CI95 theo cụm | ms/câu (trung vị) |\n|---|---|---:|---:|---:|---|---:|")
    for m in ("aiteamrr", "jina"):
        for mode in MODES:
            r = score(RUNS[m, mode, split], split)
            diff = ci = ""
            if m == "jina":
                dm, (lo, hi) = cluster_ci(perq(RUNS[m, mode, split], g), perq(RUNS["aiteamrr", mode, split], g), cl)
                diff, ci = f"{dm:+.4f}", f"[{lo:+.3f}; {hi:+.3f}]"
            ms = LAT.get((m, mode), {}).get("median_ms")
            print(f"| {m} | {mode} | {r['ndcg@10']:.4f} | {r['full_evidence_questions']} | {diff} | {ci} | {'' if ms is None else f'{ms:.0f}'} |")
print("\nparams jina (M):", LAT.get(("jina", "512"), {}).get("params_m"), "| gpu:", LAT.get(("jina", "512"), {}).get("gpu"))
print("Kiểm: test aiteamrr phải khớp bảng chính 0.8522 / 0.8837 / 0.8687")
