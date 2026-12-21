"""Supplementary experiment (after the 17 Dec freeze; frozen RQ1-RQ4 numbers are not touched): the RQ2+RQ3 Zalo test cell
next to a commercial API, as a 2x2.
  rows    = embedding: RQ2 e5-small distill (s42/43/44)  vs  voyage-4-large
  columns = reranker:  RQ3 distilled mMiniLM MaxP (s42/43/44)  vs  Voyage rerank-3
Same Zalo test (788 q), same pipeline as rq4/scripts/zalo_test_2x2_3seed.py: dense top-100, rerank top-30, score with
eval/score.py. Voyage embedding sees the SAME 512-token windows (stride 256, cut with the RQ2 tokenizer) and scores an
article by MaxP, so only the model changes. rerank-3 reads the whole article (32k context; MaxP in RQ3 only works around
its 512 limit). Key: Kaggle secret VOYAGE_API_KEY (never in the repo). Token counts are checked before any paid call;
embeddings and rerank scores are cached in /kaggle/working so a rerun does not pay twice."""
import glob, json, os, pickle, subprocess, sys
from pathlib import Path

BRANCH = "claude/project-thread-n0xsal"
TOKEN_LIMIT = int(os.environ.get("VOYAGE_TOKEN_LIMIT", 150_000_000))  # per model, below the 200M free tokens
EMB, RR = "voyage-4-large", "rerank-3"
work = Path("/kaggle/working"); repo = Path("/tmp/src")
subprocess.run(["git", "clone", "-q", "--depth", "1", "-b", BRANCH,
                "https://github.com/Lenhan231/enterprise-knowledge-ai-agent.git", str(repo)], check=True)
print("commit", subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True).stdout)
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pyvi==0.1.1", "pytrec-eval-terrier", "voyageai"], check=True)
Z = repo / "artifacts/zalo-legal"; root = Path("/tmp/zalo-test")
run = lambda *a: subprocess.run([sys.executable, *map(str, a)], check=True)
run(repo / "artifacts/trunglam/rq1/tools/zalo.py", root)

import numpy as np, torch, voyageai
from kaggle_secrets import UserSecretsClient
from sentence_transformers import SentenceTransformer
from huggingface_hub import snapshot_download
vo = voyageai.Client(api_key=UserSecretsClient().get_secret("VOYAGE_API_KEY"), max_retries=8)
sys.path.insert(0, str(repo / "artifacts/trunglam/rq1/tools")); sys.path.insert(0, str(repo / "artifacts/trunglam/rq1"))
from data import load
d = load(root); docs, qs = d["docs"], d["queries"]
text = {x["_id"]: x["text"] for x in docs}

def find(pattern):
    hits = sorted({str(Path(p).parent) for p in glob.glob(f"/kaggle/input/**/{pattern}/model.safetensors", recursive=True)})
    print(pattern, "->", hits); assert hits, f"no model for {pattern}"; return hits[0]
SEEDS = (42, 43, 44)
RQ3 = {s: find(f"7_distill-seed{s}/best") for s in SEEDS}  # trimmed vocab gave identical scores (rq4 results), so untrimmed only
RQ2_BASE = snapshot_download("EroEroz/zalo-legal-e5small-distill", allow_patterns=[f"s{s}/*" for s in SEEDS])

# Windows exactly as RQ2 G / zalo_test_2x2_3seed.rq2_pool (the tokenizer is the same for all seeds)
tok = SentenceTransformer(f"{RQ2_BASE}/s42", device="cpu").tokenizer
size = 512 - 2 - len(tok("passage: ", add_special_tokens=False)["input_ids"])
wins, owner = [], []
for i, doc in enumerate(docs):
    ids = tok(doc["text"], add_special_tokens=False)["input_ids"]
    starts = [0] if len(ids) <= size else list(range(0, len(ids) - size, 256)) + [len(ids) - size]
    for s0 in starts:
        wins.append(doc["text"] if len(starts) == 1 else tok.decode(ids[s0: s0 + size])); owner.append(i)
first = np.searchsorted(owner, np.arange(len(docs)))
print("windows", len(wins), "docs", len(docs))

def pool(wv, qv, name):
    """MaxP over windows -> dense top-100, written as a pools file (same rows as pools.py)."""
    rows, rec = [], []
    for q, v in zip(qs, qv):
        sc = np.maximum.reduceat(wv @ v, first)
        ranked = [docs[i]["_id"] for i in np.argsort(-sc, kind="stable")[:100]]
        rows.append({"query_id": q["query_id"], "ranked": ranked})
        rec.append(len(d["qrels"][q["query_id"]] & set(ranked[:30])) / len(d["qrels"][q["query_id"]]))
    f = work / f"pools-{name}.jsonl"; f.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    print(name, "recall@30", float(np.mean(rec))); return f

# 1) voyage-4-large pool (token guard first, then cached batched encoding)
def guard(n, what):
    print(f"{what}: {n:,} tokens"); assert n <= TOKEN_LIMIT, f"{what} needs {n:,} tokens > limit {TOKEN_LIMIT:,}; stop"
cache = work / "voyage-emb.npz"
if cache.exists():
    z = np.load(cache); wv, qv = z["w"], z["q"]
else:
    guard(sum(vo.count_tokens(wins[i:i + 1000], model=EMB) for i in range(0, len(wins), 1000))
          + vo.count_tokens([q["text"] for q in qs], model=EMB), EMB)
    def embed(xs, kind, step=64):  # 64 windows of <=512 e5 tokens stays under the 120K-token request cap
        out, used = [], 0
        for i in range(0, len(xs), step):
            r = vo.embed(xs[i:i + step], model=EMB, input_type=kind); out += r.embeddings; used += r.total_tokens
        print(EMB, kind, "billed tokens", used); return np.asarray(out, dtype=np.float32)
    wv, qv = embed(wins, "document"), embed([q["text"] for q in qs], "query")
    np.savez(cache, w=wv, q=qv)
pools = {"voyage": pool(wv, qv, "voyage")}

# 2) RQ2 pools, 3 seeds (same code path as the frozen cell, so its RQ2+RQ3 numbers should reproduce)
for s in SEEDS:
    m = SentenceTransformer(f"{RQ2_BASE}/s{s}", device="cuda"); m.half(); m.max_seq_length = 512
    enc = lambda xs: m.encode(xs, batch_size=64, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False).astype(np.float32)
    pools[f"rq2-s{s}"] = pool(enc(["passage: " + w for w in wins]), enc(["query: " + q["text"] for q in qs]), f"rq2-s{s}")
    del m; torch.cuda.empty_cache()

# 3) rerank-3 once per (question, article) over the union of every pool's top 30; scores of a pair do not depend on the rest
top30 = {name: {r["query_id"]: r["ranked"][:30] for r in map(json.loads, f.read_text().splitlines())} for name, f in pools.items()}
qtext = {q["query_id"]: q["text"] for q in qs}
cache = work / "voyage-rerank.pkl"
rr = pickle.loads(cache.read_bytes()) if cache.exists() else {}
todo = {q: sorted({c for t in top30.values() for c in t[q]} - set(rr.get(q, {}))) for q in qtext}
todo = {q: c for q, c in todo.items() if c}
if todo:
    guard(sum(vo.count_tokens([qtext[q]], model=RR) * len(c) + vo.count_tokens([text[x] for x in c], model=RR) for q, c in todo.items()), RR)
    used = 0
    for n, (q, cands) in enumerate(todo.items()):
        for i in range(0, len(cands), 10):  # 10 articles per call keeps a call under the 600K total-token cap
            part = cands[i:i + 10]; r = vo.rerank(qtext[q], [text[x] for x in part], model=RR, truncation=True)
            rr.setdefault(q, {}).update({part[x.index]: x.relevance_score for x in r.results}); used += r.total_tokens
        if n % 100 == 0: cache.write_bytes(pickle.dumps(rr)); print("rerank", n, "/", len(todo))
    cache.write_bytes(pickle.dumps(rr)); print(RR, "billed tokens", used)

def write_run(name, ranked_by_q, scores_by_q):
    f = work / f"{name}.jsonl"
    with f.open("w", encoding="utf-8") as h:
        for q in qtext:
            h.write(json.dumps({"query_id": q, "ranked": ranked_by_q[q], "scores": {c: scores_by_q[q][c] for c in ranked_by_q[q][:5]}}) + "\n")
    return f

score = lambda f, ref=None: json.loads(subprocess.run(
    [sys.executable, str(Z / "eval/score.py"), "--dataset-root", str(root), "--run", str(f), *(["--reference", str(ref)] if ref else [])],
    check=True, capture_output=True, text=True).stdout)
results = {}
for emb, pf in pools.items():
    base = pf; results[f"{emb}-norerank"] = score(base)["run"]
    full = {r["query_id"]: r["ranked"] for r in map(json.loads, pf.read_text().splitlines())}
    # Voyage rerank-3 on this pool (stable sort keeps pool order on ties, like rerank.py)
    rk = {q: sorted(top30[emb][q], key=lambda c, q=q: -rr[q][c]) + full[q][30:] for q in qtext}
    s_ = score(write_run(f"{emb}+{RR}", rk, rr), base)
    results[f"{emb}+{RR}"] = {**s_["run"], "ndcg10_diff_vs_norerank": s_.get("ndcg10_diff_vs_reference")}
    # RQ3: the matching seed on an RQ2 pool (as frozen), all 3 seeds on the Voyage pool
    for s in (SEEDS if emb == "voyage" else (int(emb[-2:]),)):
        f = work / f"{emb}+rq3-s{s}-maxp.jsonl"
        run(Z / "rq3/rerank.py", "--model", RQ3[s], "--pools-file", pf, "--dataset-root", root, "--out", f, "--device", "cuda", "--maxp")
        s_ = score(f, base); results[f"{emb}+rq3-s{s}-maxp"] = {**s_["run"], "ndcg10_diff_vs_norerank": s_.get("ndcg10_diff_vs_reference")}
    (work / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=1))
# Paired comparisons for the 2x2 claims (seed 42 representative; the table above has all seeds)
for a, b in [("voyage+rerank-3", "rq2-s42+rq3-s42-maxp"), ("voyage+rq3-s42-maxp", "rq2-s42+rq3-s42-maxp"),
             ("rq2-s42+rerank-3", "rq2-s42+rq3-s42-maxp"), ("voyage-norerank", "rq2-s42-norerank")]:
    fa = work / f"{a}.jsonl" if "norerank" not in a else pools[a.split("-norerank")[0]]
    fb = work / f"{b}.jsonl" if "norerank" not in b else pools[b.split("-norerank")[0]]
    results[f"{a}_vs_{b}"] = score(fa, fb).get("ndcg10_diff_vs_reference")
(work / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=1))

print("\n| Cấu hình | Recall@30 | nDCG@10 | FE@5 | hit@1 | ΔnDCG@10 vs không rerank [CI95] |\n|---|---:|---:|---:|---:|---|")
for k, r in results.items():
    if "ndcg@10" not in (r or {}): print(f"| {k} | {r} |"); continue
    dd = r.get("ndcg10_diff_vs_norerank") or {}
    ci = f"{dd['mean']:+.4f} [{dd['ci95'][0]:+.3f}; {dd['ci95'][1]:+.3f}]" if dd else "–"
    print(f"| {k} | {r['recall@30']:.4f} | {r['ndcg@10']:.4f} | {r['full_evidence_questions']} | {r['hit@1']:.4f} | {ci} |")
