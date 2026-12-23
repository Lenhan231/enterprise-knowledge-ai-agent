"""Supplementary (post-freeze, 23/12): does BM25 help the thesis configuration? All RQ4 sets, quality and hardware, no training.
  F  aiteam MaxP            K  aiteam MaxP + BM25 (RRF, k = 60)
  B  F + aiteamrr MaxP      L  K + aiteamrr MaxP           (top 30; LegalBench-RAG mini: 500-character chunks, top 100, as legalbench_rag.py)
BM25 and RRF are RQ1's (same terms, k1, b, k; ties by article id). BM25 here is an inverted index that gives exactly RQ1's ranking
(asserted on 5 questions of every set), so its time is what a real index costs, not that of RQ1's Python loop.
Sets: Zalo test, ALQAC 2023/2024/2025, EduCoQA and CSConDa with the multi-gold labels of rq4_fix.py, ViHealthQA, LegalBench-RAG mini.
Quality: nDCG@10, full_evidence@5, hit@1, recall@30. Hardware: ms per question of F, K, B, L (3 warm-up + 100 questions, batch 1, Zalo on
dev), corpus encoding time, dense and BM25 index size, peak GPU memory while encoding. Controls: F must reproduce the frozen nDCG@10.
B is reranked again only on LegalBench; elsewhere L is compared later with B's saved ranking (kernel rq4-fix).
Kaggle: GPU T4 x1, Internet on, Add Input > Notebook > anquocc/crossdomain-data-prep, no secret. About 3 hours; hybrid-rrf.json is saved after every step."""
import csv, glob, json, math, random, re, shutil, statistics, subprocess, sys, traceback, unicodedata, zipfile
from collections import Counter, defaultdict
from hashlib import sha1
from pathlib import Path
from time import perf_counter

BRANCH, N, WARM, STRIDE = "claude/project-thread-n0xsal", 100, 3, 256
FROZEN_F = {"zalo": 0.854, "alqac2023": 0.920, "alqac2024": 0.915, "alqac2025": 0.900, "educoqa": 0.329, "vihealthqa": 0.513, "csconda": 0.280, "legalbench": 0.185}
work = Path("/kaggle/working"); repo = Path("/tmp/src")
prep = {Path(p).parent.name: Path(p).parent for p in glob.glob("/kaggle/input/**/legal-crossdomain-eval/*/corpus.jsonl", recursive=True)}
SETS = ["alqac2023", "alqac2024", "alqac2025", "educoqa", "vihealthqa", "csconda"]
assert set(SETS) <= set(prep), f"Thieu du lieu: Add Input > Notebook > anquocc/crossdomain-data-prep (dang thay: {sorted(prep)})"
if not repo.exists():
    subprocess.run(["git", "clone", "-q", "--depth", "1", "-b", BRANCH, "https://github.com/Lenhan231/enterprise-knowledge-ai-agent.git", str(repo)], check=True)
if not Path("/tmp/vire").exists(): subprocess.run(["git", "clone", "-q", "--depth", "1", "https://github.com/longstnguyen/ViRE", "/tmp/vire"], check=True)
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pyvi==0.1.1", "pytrec-eval-terrier"], check=True)
Z = repo / "artifacts/zalo-legal"
run = lambda *a: subprocess.run([sys.executable, *map(str, a)], check=True)
run(Z / "split.py", work / "split.json")
run(Z / "eval/dev_data.py", work / "split.json", "/tmp/zalo-dev", "--part", "dev")
run(repo / "artifacts/trunglam/rq1/tools/zalo.py", "/tmp/zalo-test")

import numpy as np, torch
assert torch.cuda.is_available(), "Khong co GPU: Settings > Accelerator = GPU T4 x1 roi chay lai"
from sentence_transformers import SentenceTransformer
sys.path[:0] = [str(Z / "rq3"), str(Z / "eval"), str(repo / "artifacts/trunglam/rq1/tools"), str(repo / "artifacts/trunglam/rq1")]
import rerank as R
import score as S
from config import BM25_B, BM25_K1, RRF_K
from methods import lexical

# data ---------------------------------------------------------------------------------------------------------------
norm = lambda s: re.sub(r"\s+", " ", unicodedata.normalize("NFC", s)).strip().lower()
def multigold(name, csvname):
    """rq4_fix.py step 1: one entry per distinct question, every context of that question is a sufficient gold."""
    csv.field_size_limit(10**9); d, group, seen, keep = S.load(prep[name]), defaultdict(set), set(), []
    for r in csv.DictReader(open(f"/tmp/vire/data/{csvname}.csv", encoding="utf-8-sig")):
        group[norm(r["question"])].add("c" + sha1(norm(r["context"]).encode()).hexdigest()[:16])
    for q in d["queries"]:
        k = norm(q["text"])
        if k in seen: continue
        seen.add(k); assert set(d["qrels"][q["query_id"]]) <= group[k], q["query_id"]; keep.append((q, sorted(group[k])))
    dst = Path(f"/tmp/fixed/{name}"); shutil.copytree(prep[name], dst, dirs_exist_ok=True)
    dump = lambda f, rows: (dst / f).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    dump("queries.jsonl", ({**q, "evidence_size": 1} for q, _ in keep))
    dump("evidence_bundles.jsonl", ({"query_id": q["query_id"], "sufficient_evidence_sets": [[x] for x in g]} for q, g in keep))
    (dst / "qrels.tsv").write_text("query_id\tcorpus_id\tscore\n" + "".join(f"{q['query_id']}\t{x}\t1\n" for q, g in keep for x in g), encoding="utf-8")
    return S.load(dst)

def legalbench():
    """Same selection, chunks and labels as legalbench_rag.py."""
    find = lambda: sorted(glob.glob("/kaggle/input/**/benchmarks/privacy_qa.json", recursive=True) + glob.glob("/tmp/lbr/**/benchmarks/privacy_qa.json", recursive=True))
    if not find():
        subprocess.run(["wget", "-q", "-O", "/tmp/lbr.zip", "https://www.dropbox.com/scl/fo/r7xfa5i3hdsbxex1w6amw/AID389Olvtm-ZLTKAPrw6k4?rlkey=5n8zrbk4c08lbit3iiexofmwg&dl=1"], check=True)
        zipfile.ZipFile("/tmp/lbr.zip").extractall("/tmp/lbr")
        for z in glob.glob("/tmp/lbr/**/*.zip", recursive=True): zipfile.ZipFile(z).extractall(Path(z).parent)
    base, tests = Path(find()[0]).parent.parent, []
    for b in ("privacy_qa", "contractnli", "maud", "cuad"):
        t = json.loads((base / "benchmarks" / f"{b}.json").read_text())["tests"]
        if len(t) > 194: t = sorted(t, key=lambda x: (random.seed(x["snippets"][0]["file_path"]), random.random())[1])[:194]
        tests += [(f"{b}-{i}", b, x) for i, x in enumerate(t)]
    content = {f: (base / "corpus" / f).read_text() for f in sorted({s["file_path"] for _, _, x in tests for s in x["snippets"]})}
    docs, spans = [], defaultdict(list)
    for f, c in content.items():
        for a in range(0, len(c), 500): spans[f].append((a, min(a + 500, len(c)), f"{len(docs):07d}")); docs.append({"_id": f"{len(docs):07d}", "text": c[a: a + 500]})
    gold = {q: {i for s in x["snippets"] for a, b, i in spans[s["file_path"]] if min(b, s["span"][1]) > max(a, s["span"][0])} for q, _, x in tests}
    print("legalbench: questions", len(tests), "chunks", len(docs))
    return {"docs": docs, "queries": [{"query_id": q, "text": x["query"]} for q, _, x in tests], "gold": gold, "subset": {q: b for q, b, _ in tests}}

# BM25 and RRF of RQ1 on score arrays ----------------------------------------------------------------------------------
class Lexical:
    def __init__(s, ids, texts):
        t0 = perf_counter(); s.n = len(ids); s.rank = np.empty(s.n, dtype=np.int64)
        s.rank[sorted(range(s.n), key=lambda i: ids[i])] = np.arange(s.n)
        toks = [Counter(lexical.tokenize(t)) for t in texts]; dl = np.array([sum(c.values()) for c in toks], dtype=np.float64)
        avg, post = statistics.mean(int(x) for x in dl), {}
        for i, c in enumerate(toks):
            for w, tf in c.items(): p = post.setdefault(w, ([], [])); p[0].append(i); p[1].append(tf)
        for w, (i, tf) in post.items():
            i, tf = np.array(i), np.array(tf, dtype=np.float64); idf = math.log(1.0 + (s.n - len(i) + 0.5) / (len(i) + 0.5))
            post[w] = (i, idf * (tf * (BM25_K1 + 1.0)) / (tf + BM25_K1 * (1.0 - BM25_B + BM25_B * dl[i] / avg)))
        s.post = post; s.info = {"bm25_build_s": round(perf_counter() - t0, 1), "bm25_index_mb": round(sum(len(i) for i, _ in post.values()) * 8 / 2**20, 1)}  # 4-byte id + 4-byte weight
    def order(s, v, idx): return idx[np.lexsort((s.rank[idx], -v[idx]))]  # best first, ties by article id
    def bm25(s, q):
        v = np.zeros(s.n)
        for w in sorted(set(lexical.tokenize(lexical.lexical_tsquery(q)))):
            if w in s.post: i, x = s.post[w]; v[i] += x
        return v
    def rrf(s, dense, q):
        b, v, r, every = s.bm25(q), np.zeros(s.n), 1.0 / (RRF_K + np.arange(1, s.n + 1)), np.arange(s.n)
        p = s.order(b, np.flatnonzero(b > 0)); v[p] += r[: len(p)]; v[s.order(dense, every)] += r
        return s.order(v, every)

res = {"gpu": torch.cuda.get_device_name(), "index": {}, "quality": {}, "latency": {}, "errors": {}}
save = lambda: (work / "hybrid-rrf.json").write_text(json.dumps(res, indent=1))
stats = lambda xs: {"median_ms": round(statistics.median(xs), 1), "p95_ms": round(sorted(xs)[int(0.95 * (len(xs) - 1))], 1), "mean_ms": round(statistics.fmean(xs), 1), "n": len(xs)}

def quality(name, cfg, d, rows):
    (work / f"{cfg}-{name}.jsonl").write_text("".join(json.dumps({"query_id": q, "ranked": r[:100]}) + "\n" for q, r in rows.items()), encoding="utf-8")
    if "gold" in d:  # LegalBench: chunk nDCG@10, the 4 subsets weighted equally
        by = defaultdict(list)
        for q, r in rows.items():
            g = d["gold"][q]; ideal = sum(1 / math.log2(i + 2) for i in range(min(10, len(g))))
            by[d["subset"][q]].append(sum(1 / math.log2(i + 2) for i, x in enumerate(r[:10]) if x in g) / ideal if g else 0.0)
        out = {"ndcg@10": statistics.fmean(statistics.fmean(v) for v in by.values())}
    else:
        per = S.score({q: {"ranked": r} for q, r in rows.items()}, d, list(rows)).values()
        out = {k: float(np.mean([x[k] for x in per])) for k in ("ndcg@10", "full_evidence@5", "hit@1", "recall@30")}
    res["quality"].setdefault(name, {})[cfg] = out; print(name, cfg, out, flush=True); save()

m = SentenceTransformer("AITeamVN/Vietnamese_Embedding", revision="dea33aa1ab339f38d66ae0a40e6c40e0a9249568", device="cuda").half(); m.max_seq_length = 512
enc = lambda xs, bs=64: m.encode(xs, batch_size=bs, normalize_embeddings=True, convert_to_tensor=True, show_progress_bar=False)
def windows(texts):  # same cut as latency_pipeline.py and rq4_fix.py
    wins, owner = [], []
    for i, t in enumerate(texts):
        x = m.tokenizer(t, add_special_tokens=False)["input_ids"]
        starts = [0] if len(x) <= 510 else list(range(0, len(x) - 510, STRIDE)) + [len(x) - 510]
        wins += [t] if len(starts) == 1 else [m.tokenizer.decode(x[s: s + 510]) for s in starts]; owner += [i] * len(starts)
    return wins, owner

ce = None
def one_set(name, d, timing):
    global ce
    ids, texts, K = [x["_id"] for x in d["docs"]], [x["text"] for x in d["docs"]], 100 if name == "legalbench" else 30
    print("==", name, len(ids), "units,", len(d["queries"]), "questions", flush=True)
    lx = Lexical(ids, texts); chk = d["queries"][:5]; ref, _, pos = lexical.bm25_rank(d["docs"], chk, deterministic_terms=True)
    for q in chk:
        b = lx.bm25(q["text"]); assert [ids[j] for j in lx.order(b, np.flatnonzero(b > 0))] == ref[q["query_id"]][: pos[q["query_id"]]], "BM25 differs from RQ1"
    wins, owner = windows(texts); ce = None; torch.cuda.empty_cache(); torch.cuda.synchronize(); torch.cuda.reset_peak_memory_stats()  # no reranker on the GPU while encoding
    t0 = perf_counter(); wv = enc(wins).half(); torch.cuda.synchronize()
    res["index"][name] = {"units": len(ids), "windows": len(wins), "corpus_encode_s": round(perf_counter() - t0, 1), "peak_gpu_mb_encode": round(torch.cuda.max_memory_allocated() / 2**20),
                          "index_fp16_mb": round(wv.numel() * 2 / 2**20, 1), **lx.info}; print(res["index"][name], flush=True); save()
    owner = torch.tensor(owner, device=wv.device)
    dense = lambda qv: torch.full((len(ids),), -2.0, device=wv.device).scatter_reduce_(0, owner, (wv @ qv.to(wv.dtype)).float(), "amax")
    rows = {"F_dense": {}, "K_hybrid": {}}
    for q, qv in zip(d["queries"], enc([q["text"] for q in d["queries"]])):
        s = dense(qv).cpu().numpy().astype(np.float64)
        for cfg, o in (("F_dense", lx.order(s, np.arange(len(ids)))), ("K_hybrid", lx.rrf(s, q["text"]))): rows[cfg][q["query_id"]] = [ids[j] for j in o[:100]]
    for cfg, r in rows.items(): quality(name, cfg, d, r)
    got = res["quality"][name]["F_dense"]["ndcg@10"]; print("CONTROL", name, "F", round(got, 4), "frozen", FROZEN_F[name], "OK" if abs(got - FROZEN_F[name]) < 0.004 else "MISMATCH", flush=True)

    ce = R.load_ce("aiteamrr", "cuda")
    def timed(hybrid, rerank):  # question -> top K -> (aiteamrr MaxP) -> top 5, one question at a time
        tot, extra, pairs = [], [], []
        for i, q in enumerate(timing[: N + WARM]):
            torch.cuda.synchronize(); t0 = perf_counter(); npair, ex = 0, 0.0
            s = dense(enc([q])[0])
            if hybrid: s = s.cpu().numpy().astype(np.float64); t1 = perf_counter(); cand = lx.rrf(s, q)[:K].tolist(); ex = (perf_counter() - t1) * 1e3
            else: cand = torch.topk(s, K).indices.cpu().tolist()
            if rerank:
                best, npair = R.score_question(ce, q, [texts[j] for j in cand], 512, True); cand = [cand[j] for j in sorted(range(K), key=lambda j: -best[j])]
            if i >= WARM: tot.append((perf_counter() - t0) * 1e3); pairs.append(npair); extra.append(ex)
        return {**stats(tot), "pairs_per_question": round(statistics.fmean(pairs), 1), **({"bm25_rrf": stats(extra)} if hybrid else {})}
    for cfg, h, r in (("F_dense", 0, 0), ("K_hybrid", 1, 0), ("B_dense+aiteamrr", 0, 1), ("L_hybrid+aiteamrr", 1, 1)):
        res["latency"].setdefault(name, {})[cfg] = timed(h, r); print(name, cfg, res["latency"][name][cfg], flush=True); save()

    text, qtext = dict(zip(ids, texts)), {q["query_id"]: q["text"] for q in d["queries"]}
    for src, cfg in [("K_hybrid", "L_hybrid+aiteamrr")] + ([("F_dense", "B_dense+aiteamrr")] if name == "legalbench" else []):
        out = {}
        for q, r in rows[src].items():
            best, _ = R.score_question(ce, qtext[q], [text[x] for x in r[:K]], 512, True)
            out[q] = [r[j] for j in sorted(range(len(best)), key=lambda j: (-best[j], j))] + r[K:]
        quality(name, cfg, d, out)

own = lambda d: [q["text"] for q in d["queries"]]
def zalo(): return S.load(Path("/tmp/zalo-test")), own(S.load(Path("/tmp/zalo-dev")))
JOBS = {"educoqa": lambda: multigold("educoqa", "EduCoQA"), "alqac2025": None, "vihealthqa": None, "csconda": lambda: multigold("csconda", "CSConDa"),
        "zalo": zalo, "legalbench": legalbench, "alqac2023": None, "alqac2024": None}
for name, make in JOBS.items():  # the smallest set first: a mistake shows up within minutes; one failed set does not stop the others
    try:
        d = make() if make else S.load(prep[name]); d, timing = d if isinstance(d, tuple) else (d, own(d)); one_set(name, d, timing)
    except Exception as e: res["errors"][name] = repr(e); traceback.print_exc(); save()
    torch.cuda.empty_cache()

print("\n| Bộ | Cấu hình | nDCG@10 | FE@5 | hit@1 | recall@30 | ms | p95 |\n|---|---|---:|---:|---:|---:|---:|---:|")
for name, c in res["quality"].items():
    for cfg, x in c.items():
        t = res["latency"].get(name, {}).get(cfg, {}); print(f"| {name} | {cfg} | " + " | ".join(f"{x[k]:.4f}" if k in x else "–" for k in ("ndcg@10", "full_evidence@5", "hit@1", "recall@30")) + f" | {t.get('median_ms', '–')} | {t.get('p95_ms', '–')} |")
print("LOI:" if res["errors"] else "Xong, khong co loi.", res["errors"] or "")
