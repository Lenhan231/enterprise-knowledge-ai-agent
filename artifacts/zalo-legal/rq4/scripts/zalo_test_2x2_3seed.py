"""Zalo test (RQ2+RQ3 cell on in-domain data). Cross-domain eval of the frozen Zalo pipeline (dense top-30 -> rerank -> top-5) on sets built by
anquocc/crossdomain-data-prep. Nothing is trained or tuned here; each set runs once.
Phase 1 (retrieval): recall@30 of the dense pool. Phase 2 (rerank): nDCG@10, FE@5, hit@1 of each reranker.
Embeddings: aiteam 512 (public, RQ1 baseline) and RQ2 e5-small distilled from aiteam (Huy, EroEroz/zalo-legal-e5small-distill,
MaxP 512 over passage windows, "query: "/"passage: " prefixes, as RQ2 experiment G), seeds 42/43/44.
Rerankers: none, aiteamrr 512 (public), RQ3 distilled mMiniLM seeds 42/43/44 MaxP, untrimmed and Zalo-trimmed vocab."""
import glob, json, subprocess, sys
from pathlib import Path

COMMIT = "dataset/trunglam-eval"
work = Path("/kaggle/working"); repo = Path("/tmp/src")
subprocess.run(["git", "clone", "-q", "--depth", "1", "-b", COMMIT,
                "https://github.com/Lenhan231/enterprise-knowledge-ai-agent.git", str(repo)], check=True)
print("commit", subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True).stdout)
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pyvi==0.1.1", "pytrec-eval-terrier"], check=True)
Z = repo / "artifacts/zalo-legal"
run = lambda *a: subprocess.run([sys.executable, *map(str, a)], check=True)
run(repo / "artifacts/trunglam/rq1/tools/zalo.py", "/tmp/zalo-test")  # GreenNode test, pinned revision, 4 RQ1 files

def find(pattern):
    hits = sorted({str(Path(p).parent) for p in glob.glob(f"/kaggle/input/**/{pattern}/model.safetensors", recursive=True)})
    print(pattern, "->", hits)
    assert hits, f"no model for {pattern}"
    return hits[0]
for p in glob.glob("/kaggle/input/*/"): print("input:", p)
SEEDS = (42, 43, 44)
RQ3 = {s_: (find(f"7_distill-seed{s_}/best"), find(f"7_distill-seed{s_}-trimmed")) for s_ in SEEDS}

sets = [Path("/tmp/zalo-test")]
ONLY = ""  # "" = every set in one run, so one log holds all results
sets = [s for s in sets if ONLY in s.name]
print("sets", sets)
score = lambda root, f, ref=None: json.loads(subprocess.run(
    [sys.executable, str(Z / "eval/score.py"), "--dataset-root", str(root), "--run", str(f), *(["--reference", str(ref)] if ref else [])],
    check=True, capture_output=True, text=True).stdout)
RQ2 = "EroEroz/zalo-legal-e5small-distill"
from huggingface_hub import snapshot_download
RQ2_BASE = snapshot_download(RQ2, allow_patterns=[f"s{s_}/*" for s_ in SEEDS])
RQ2_PATH = {s_: f"{RQ2_BASE}/s{s_}" for s_ in SEEDS}

def rq2_pool(root, pools, path):
    """Dense top-100 with the RQ2 student: MaxP over 512-token passage windows (stride 256), same rows as pools.py."""
    import numpy as np, torch
    from sentence_transformers import SentenceTransformer
    sys.path.insert(0, str(repo / "artifacts/trunglam/rq1/tools")); sys.path.insert(0, str(repo / "artifacts/trunglam/rq1"))
    from data import load
    d = load(root); docs = d["docs"]
    m = SentenceTransformer(path, device="cuda"); m.half(); m.max_seq_length = 512; tok = m.tokenizer
    size = 512 - 2 - len(tok("passage: ", add_special_tokens=False)["input_ids"])
    wins, owner = [], []
    for i, doc in enumerate(docs):
        ids = tok(doc["text"], add_special_tokens=False)["input_ids"]
        starts = [0] if len(ids) <= size else list(range(0, len(ids) - size, 256)) + [len(ids) - size]
        for s0 in starts:
            wins.append(doc["text"] if len(starts) == 1 else tok.decode(ids[s0: s0 + size])); owner.append(i)
    enc = lambda xs: m.encode(xs, batch_size=64, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False).astype(np.float32)
    wv = enc(["passage: " + w for w in wins]); qs = d["queries"]; qv = enc(["query: " + q["text"] for q in qs])
    first = np.searchsorted(owner, np.arange(len(docs)))
    rows, rec = [], []
    for q, v in zip(qs, qv):
        sc = np.maximum.reduceat(wv @ v, first)
        ranked = [docs[i]["_id"] for i in np.argsort(-sc, kind="stable")[:100]]
        rows.append({"query_id": q["query_id"], "ranked": ranked})
        rec.append(len(d["qrels"][q["query_id"]] & set(ranked[:30])) / len(d["qrels"][q["query_id"]]))
    pools.mkdir(parents=True, exist_ok=True)
    (pools / "pools-test.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    del m; torch.cuda.empty_cache()
    return {"test": float(np.mean(rec)), "windows": len(wins), "docs": len(docs)}

results = {}
def rerank_all(emb, pools_file, base, root, out, res, rerankers):
    for tag, (model, extra) in rerankers:
        f = out / f"{emb}+{tag}.jsonl"
        run(Z / "rq3/rerank.py", "--model", model, "--pools-file", pools_file, "--dataset-root", root,
            "--out", f, "--device", "cuda", *extra)
        s_ = score(root, f, base)
        res[f"{emb}+{tag}"] = {**s_["run"], "ndcg10_diff_vs_norerank": s_.get("ndcg10_diff_vs_reference")}

for root in sets:
    name = root.name; out = work / name; out.mkdir(exist_ok=True); res = {}; results[name] = res
    pools = Path(f"/tmp/pools-{name}-aiteam")
    run(Z / "rq3/pools.py", "--dense", "aiteam", "--no-bm25", "--test-root", root, "--out", pools, "--device", "cuda")
    res["phase1_recall@30/aiteam"] = json.loads((pools / "pools-meta.json").read_text())["recall@30"]
    base_a = out / "aiteam-norerank.jsonl"; base_a.write_text((pools / "pools-test.jsonl").read_text())
    res["aiteam-norerank"] = score(root, base_a)["run"]
    rerank_all("aiteam", pools / "pools-test.jsonl", base_a, root, out, res,
               [("aiteamrr-512", ("aiteamrr", []))] +
               [(f"rq3-s{s_}-{k}", (m, ["--maxp"])) for s_ in SEEDS for k, m in (("maxp", RQ3[s_][0]), ("trim-maxp", RQ3[s_][1]))])
    (work / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=1))
    for s_ in SEEDS:
        pools = Path(f"/tmp/pools-{name}-rq2-s{s_}")
        res[f"phase1_recall@30/rq2-s{s_}"] = rq2_pool(root, pools, RQ2_PATH[s_])
        base = out / f"rq2-s{s_}-norerank.jsonl"; base.write_text((pools / "pools-test.jsonl").read_text())
        res[f"rq2-s{s_}-norerank"] = score(root, base)["run"]
        res[f"rq2-s{s_}_vs_aiteam_norerank"] = score(root, base, base_a).get("ndcg10_diff_vs_reference")
        rerank_all(f"rq2-s{s_}", pools / "pools-test.jsonl", base, root, out, res,
                   [("aiteamrr-512", ("aiteamrr", [])), (f"rq3-s{s_}-maxp", (RQ3[s_][0], ["--maxp"])),
                    (f"rq3-s{s_}-trim-maxp", (RQ3[s_][1], ["--maxp"]))])
        (work / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=1))

print("\n| Bộ | Cấu hình | Recall@30 | nDCG@10 | FE@5 | hit@1 | ΔnDCG@10 vs không rerank [CI95] |\n|---|---|---:|---:|---:|---:|---|")
for name, res in results.items():
    for k, r in res.items():
        if not isinstance(r, dict) or "ndcg@10" not in r: print(f"| {name} | {k} | {r} |"); continue
        d = r.get("ndcg10_diff_vs_norerank") or {}
        ci = f"{d['mean']:+.4f} [{d['ci95'][0]:+.3f}; {d['ci95'][1]:+.3f}]" if d else "–"
        print(f"| {name} | {k} | {r['recall@30']:.4f} | {r['ndcg@10']:.4f} | {r['full_evidence_questions']} | {r['hit@1']:.4f} | {ci} |")
