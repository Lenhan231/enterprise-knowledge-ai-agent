"""Supplementary (post-freeze): English contracts, LegalBench-RAG mini (Pipitone & Alami 2024; 194 queries x ContractNLI,
CUAD, MAUD, PrivacyQA, same selection code as their benchmark.py). Task = find the answer SPANS in long contracts.
Setup as the paper: naive 500-character chunks, metrics = character-level precision@k / recall@k (their run_benchmark.py
formulas), k = 1..64, subsets weighted equally. Plus chunk nDCG@10 (a chunk is relevant if it overlaps a gold span).
Grid: embedding {aiteam, RQ2 s42/43/44, voyage-4-large} -> dense top-100 -> reranker {none, aiteamrr, RQ3 s42/43/44, rerank-3}.
RQ3 seed s goes with RQ2 seed s (as frozen RQ4); aiteam and voyage get all 3 RQ3 seeds.
Kernel inputs: ltrngnhn/zalo-rq3-test; secret VOYAGE_API_KEY. Data: the authors' Dropbox folder (or a Kaggle dataset copy
with data/corpus and data/benchmarks, found by glob)."""
import glob, json, os, pickle, random, subprocess, sys, zipfile
from pathlib import Path

BRANCH = "claude/project-thread-n0xsal"
DROPBOX = "https://www.dropbox.com/scl/fo/r7xfa5i3hdsbxex1w6amw/AID389Olvtm-ZLTKAPrw6k4?rlkey=5n8zrbk4c08lbit3iiexofmwg&dl=1"
TOKEN_LIMIT = int(os.environ.get("VOYAGE_TOKEN_LIMIT", 60_000_000))
EMB, RR, CAND, KS = "voyage-4-large", "rerank-3", 100, (1, 2, 4, 8, 16, 32, 64)
SUBSETS = ("privacy_qa", "contractnli", "maud", "cuad")
work = Path("/kaggle/working"); repo = Path("/tmp/src")
subprocess.run(["git", "clone", "-q", "--depth", "1", "-b", BRANCH, "https://github.com/Lenhan231/enterprise-knowledge-ai-agent.git", str(repo)], check=True)
print("commit", subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True).stdout)
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "voyageai"], check=True)

# data -----------------------------------------------------------------------------------------------------------------
bench = sorted(glob.glob("/kaggle/input/**/benchmarks/privacy_qa.json", recursive=True))
if not bench:
    subprocess.run(["wget", "-q", "-O", "/tmp/lbr.zip", DROPBOX], check=True)
    zipfile.ZipFile("/tmp/lbr.zip").extractall("/tmp/lbr")
    for z in glob.glob("/tmp/lbr/**/*.zip", recursive=True): zipfile.ZipFile(z).extractall(Path(z).parent)
    bench = sorted(glob.glob("/tmp/lbr/**/benchmarks/privacy_qa.json", recursive=True))
assert bench, "benchmarks/privacy_qa.json not found"
data_dir = Path(bench[0]).parent.parent; corpus_dir = data_dir / "corpus"
print("data", data_dir, sorted(p.name for p in (data_dir / "benchmarks").iterdir()))
tests = []
for b in SUBSETS:  # mini selection, copied from legalbenchrag/benchmark.py (MAX_TESTS_PER_BENCHMARK=194, SORT_BY_DOCUMENT=True)
    t = json.loads((data_dir / "benchmarks" / f"{b}.json").read_text())["tests"]
    if len(t) > 194:
        t = sorted(t, key=lambda x: (random.seed(x["snippets"][0]["file_path"]), random.random())[1])[:194]
    tests += [{**x, "subset": b, "qid": f"{b}-{i}"} for i, x in enumerate(t)]
files = sorted({s["file_path"] for x in tests for s in x["snippets"]})
content = {f: (corpus_dir / f).read_text() for f in files}
chunks = [(f, i, min(i + 500, len(c))) for f in files for c in [content[f]] for i in range(0, len(c), 500)]
ctext = [content[f][a:b] for f, a, b in chunks]
print(f"queries {len(tests)} docs {len(files)} chars {sum(map(len, content.values())):,} chunks {len(chunks):,}")
assert len(tests) == 776, len(tests)
print("sample", json.dumps(tests[0])[:400])

import numpy as np, torch, voyageai
from kaggle_secrets import UserSecretsClient
from sentence_transformers import SentenceTransformer, CrossEncoder
from huggingface_hub import snapshot_download
vo = voyageai.Client(api_key=UserSecretsClient().get_secret("VOYAGE_API_KEY"), max_retries=8)
def find(pattern):
    hits = sorted({str(Path(p).parent) for p in glob.glob(f"/kaggle/input/**/{pattern}/model.safetensors", recursive=True)})
    print(pattern, "->", hits); assert hits, f"no model for {pattern}"; return hits[0]
SEEDS = (42, 43, 44)
RQ3 = {s: find(f"7_distill-seed{s}/best") for s in SEEDS}
RQ2_BASE = snapshot_download("EroEroz/zalo-legal-e5small-distill", allow_patterns=[f"s{s}/*" for s in SEEDS])
queries = [x["query"] for x in tests]

# metrics ----------------------------------------------------------------------------------------------------------------
def overlap(f, a, b, snips):
    return sum(max(0, min(b, s["span"][1]) - max(a, s["span"][0])) for s in snips if s["file_path"] == f)
gold_chunks = [{j for j, (f, a, b) in enumerate(chunks) if overlap(f, a, b, x["snippets"]) > 0} for x in tests]
def per_query(ranked):
    """ranked: list per query of chunk indices, best first -> dict metric -> np.array over queries."""
    m = {f"{w}@{k}": np.zeros(len(tests)) for k in KS for w in ("R", "P")}; m["nDCG@10"] = np.zeros(len(tests))
    for qi, (x, r) in enumerate(zip(tests, ranked)):
        gl = sum(s["span"][1] - s["span"][0] for s in x["snippets"])
        for k in KS:
            hit = sum(overlap(*chunks[j], x["snippets"]) for j in r[:k]); tot = sum(chunks[j][2] - chunks[j][1] for j in r[:k])
            m[f"R@{k}"][qi] = hit / gl if gl else 0; m[f"P@{k}"][qi] = hit / tot if tot else 0
        g = gold_chunks[qi]; dcg = sum(1 / np.log2(i + 2) for i, j in enumerate(r[:10]) if j in g)
        m["nDCG@10"][qi] = dcg / sum(1 / np.log2(i + 2) for i in range(min(10, len(g)))) if g else 0
    return m
sub = np.array([x["subset"] for x in tests])
summ = lambda m: {k: {"ALL": float(np.mean([v[sub == b].mean() for b in SUBSETS])), **{b: float(v[sub == b].mean()) for b in SUBSETS}} for k, v in m.items()}
def paired(a, b, n=10000):  # bootstrap within subset, equal-weighted ALL difference of nDCG@10
    rng = np.random.default_rng(42); d = a - b; idx = {s: np.where(sub == s)[0] for s in SUBSETS}
    bs = [np.mean([d[rng.choice(i, len(i))].mean() for i in idx.values()]) for _ in range(n)]
    return {"mean": float(np.mean([d[i].mean() for i in idx.values()])), "ci95": [float(np.percentile(bs, 2.5)), float(np.percentile(bs, 97.5))]}

# dense pools --------------------------------------------------------------------------------------------------------
def topk(cv, qv): return [list(np.argsort(-(cv @ v), kind="stable")[:CAND]) for v in qv]
pools = {}
for name, path, qp, dp in [("aiteam", "AITeamVN/Vietnamese_Embedding", "", "")] + [(f"rq2-s{s}", f"{RQ2_BASE}/s{s}", "query: ", "passage: ") for s in SEEDS]:
    kw = {"revision": "dea33aa1ab339f38d66ae0a40e6c40e0a9249568"} if name == "aiteam" else {}
    m = SentenceTransformer(path, device="cuda", **kw); m.half(); m.max_seq_length = 512
    enc = lambda xs: m.encode(xs, batch_size=64, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False).astype(np.float32)
    pools[name] = topk(enc([dp + c for c in ctext]), enc([qp + q for q in queries])); del m; torch.cuda.empty_cache()
cache = work / "voyage-emb.npz"
if cache.exists(): z = np.load(cache); cv, qv = z["c"], z["q"]
else:
    n = sum(vo.count_tokens(ctext[i:i + 1000], model=EMB) for i in range(0, len(ctext), 1000)) + vo.count_tokens(queries, model=EMB)
    print(EMB, f"{n:,} tokens"); assert n <= TOKEN_LIMIT, "token limit"
    emb = lambda xs, kind: np.asarray([e for i in range(0, len(xs), 128) for e in vo.embed(xs[i:i + 128], model=EMB, input_type=kind).embeddings], dtype=np.float32)
    cv, qv = emb(ctext, "document"), emb(queries, "query"); np.savez(cache, c=cv, q=qv)
pools["voyage"] = topk(cv, qv)

# rerankers on the top 100 ---------------------------------------------------------------------------------------------
union = [sorted({j for p in pools.values() for j in p[qi]}) for qi in range(len(tests))]
def ce_scores(model, **kw):
    ce = CrossEncoder(model, max_length=512, device="cuda", activation_fn=torch.nn.Identity(), **kw); ce.model.half()
    out = []
    for q, u in zip(queries, union):
        out.append(dict(zip(u, map(float, ce.predict([(q, ctext[j]) for j in u], batch_size=64, show_progress_bar=False)))))
    del ce; torch.cuda.empty_cache(); return out
scores = {"aiteamrr": ce_scores("AITeamVN/Vietnamese_Reranker", revision="f536976248403314225d7fdfdbc87f0e9516a54e")}
scores.update({f"rq3-s{s}": ce_scores(RQ3[s]) for s in SEEDS})
cache = work / "voyage-rerank.pkl"
rr = pickle.loads(cache.read_bytes()) if cache.exists() else {}
todo = [qi for qi in range(len(tests)) if qi not in rr]
if todo:
    n = sum(vo.count_tokens([queries[qi]], model=RR) * len(union[qi]) + vo.count_tokens([ctext[j] for j in union[qi]], model=RR) for qi in todo)
    print(RR, f"{n:,} tokens"); assert n <= TOKEN_LIMIT, "token limit"
    for c, qi in enumerate(todo):
        u = union[qi]; r = vo.rerank(queries[qi], [ctext[j] for j in u], model=RR, truncation=True)
        rr[qi] = {u[x.index]: x.relevance_score for x in r.results}
        if c % 100 == 0: cache.write_bytes(pickle.dumps(rr)); print("rerank", c, "/", len(todo))
    cache.write_bytes(pickle.dumps(rr))
scores[RR] = [rr[qi] for qi in range(len(tests))]

# grid -----------------------------------------------------------------------------------------------------------------
per, results = {}, {}
for e, p in pools.items():
    per[f"{e}-norerank"] = per_query(p)
    seeds = SEEDS if e in ("aiteam", "voyage") else (int(e[-2:]),)
    for rname in ["aiteamrr", RR] + [f"rq3-s{s}" for s in seeds]:
        per[f"{e}+{rname}"] = per_query([sorted(p[qi], key=lambda j: -scores[rname][qi][j]) for qi in range(len(tests))])
results = {k: summ(v) for k, v in per.items()}
ref = per["rq2-s42+rq3-s42"]["nDCG@10"]
for k in ["voyage+rerank-3", "voyage+rq3-s42", "rq2-s42+rerank-3", "aiteam+aiteamrr", "voyage-norerank"]:
    results[f"{k}_vs_rq2-s42+rq3-s42"] = paired(per[k]["nDCG@10"], ref)
results["meta"] = {"queries": len(tests), "docs": len(files), "chunks": len(chunks), "candidates": CAND}
(work / "results.json").write_text(json.dumps(results, indent=1))
print("\n| Cấu hình | nDCG@10 | R@8 | R@64 | P@1 | " + " | ".join(f"R@64 {b}" for b in SUBSETS) + " |\n|---|" + "---:|" * (4 + len(SUBSETS)))
for k, r in results.items():
    if "nDCG@10" not in r: print(f"| {k} | {r} |"); continue
    print(f"| {k} | {r['nDCG@10']['ALL']:.4f} | {r['R@8']['ALL']:.4f} | {r['R@64']['ALL']:.4f} | {r['P@1']['ALL']:.4f} | " + " | ".join(f"{r['R@64'][b]:.4f}" for b in SUBSETS) + " |")
