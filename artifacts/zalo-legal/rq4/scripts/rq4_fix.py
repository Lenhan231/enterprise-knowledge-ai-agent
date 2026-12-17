"""RQ4 fixes after the 16/12 external audit (no training; one extra zero-shot control on GPU).
  1. Multi-gold qrels for the ViRE sets (CSConDa, EduCoQA, ALQAC ViRE): the CSV has one row per (question, context), so a
     question asked several times had only one of its contexts as gold. Group rows by normalised question, every context of
     the group is gold (any one is sufficient), keep the first sampled qid of each question. Re-score the saved runs.
  2. Leak check ALQAC -> Zalo train gold, fixed: prep.py hashed Zalo "title + text" against ALQAC text without the
     "Điều N." title, so the exact-hash check could never match. Here: word-set Jaccard on article text with the
     leading "Điều N." stripped from both sides.
  3. Zero-shot control that reads the same length as RQ3 MaxP: aiteamrr --maxp on the aiteam 512 pool, and an aiteam MaxP
     pool (windows 510 + 2 special tokens, stride 256, as RQ2 experiment F) reranked by nothing / aiteamrr MaxP / RQ3 MaxP.
  4. Statistics as RQ2/RQ3: per-question nDCG@10 averaged over the 3 seeds before testing; Holm over the 3 planned
     comparisons per set; also how many of the 3 seeds alone give p < 0.05 with the same sign."""
import csv, glob, json, re, shutil, subprocess, sys, unicodedata
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np

repo, work = Path("/tmp/src"), Path("/kaggle/working")
subprocess.run(["git", "clone", "-q", "--depth", "1", "-b", "dataset/trunglam-eval",
                "https://github.com/Lenhan231/enterprise-knowledge-ai-agent.git", str(repo)], check=True)
subprocess.run(["git", "clone", "-q", "--depth", "1", "https://github.com/longstnguyen/ViRE", "/tmp/vire"], check=True)
print("commit", subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip())
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pyvi==0.1.1", "pytrec-eval-terrier"], check=True)
Z = repo / "artifacts/zalo-legal"
subprocess.run([sys.executable, str(repo / "artifacts/trunglam/rq1/tools/zalo.py"), "/tmp/zalo-test"], check=True)
sys.path.insert(0, str(Z / "eval"))
import score as S  # noqa: E402

SEEDS = (42, 43, 44)
csv.field_size_limit(10**9)
norm = lambda s: re.sub(r"\s+", " ", unicodedata.normalize("NFC", s)).strip().lower()
first = lambda pat: (sorted(glob.glob(pat, recursive=True)) or [None])[0]
roots = {Path(p).parent.name: Path(p).parent for p in glob.glob("/kaggle/input/**/legal-crossdomain-eval/*/corpus.jsonl", recursive=True)}
roots["zalo-test"] = Path("/tmp/zalo-test")
runs_dir = {n: Path(first(f"/kaggle/input/**/{'zalo-rq2rq3-test' if n == 'zalo-test' else 'crossdomain-eval-2x2'}/{n}/aiteam-norerank.jsonl")).parent
            for n in roots}
ORIG = sorted(roots)
print("sets", {k: str(v) for k, v in runs_dir.items()})
report = {"multigold": {}, "leak": {}, "new_runs": {}, "family_seedmean": {}, "tost_seedmean": {}, "transfer_seedmean": {}}

# 1. multi-gold qrels ------------------------------------------------------------------------------------------------
from hashlib import sha1  # noqa: E402
hid = lambda s: sha1(norm(s).encode()).hexdigest()[:16]
for name, csvname in (("csconda", "CSConDa"), ("educoqa", "EduCoQA"), ("alqac", "ALQAC")):
    group = defaultdict(set)
    for r in csv.DictReader(open(f"/tmp/vire/data/{csvname}.csv", encoding="utf-8-sig")):
        group[norm(r["question"])].add(f"c{hid(r['context'])}")
    src, dst = roots[name], Path(f"/tmp/fixed/{name}-multigold")
    shutil.copytree(src, dst)
    old = defaultdict(set)
    for line in (src / "qrels.tsv").read_text(encoding="utf-8").splitlines()[1:]:
        q, d, _ = line.split("\t"); old[q].add(d)
    qs = [json.loads(l) for l in (src / "queries.jsonl").read_text(encoding="utf-8").splitlines() if l]
    keep, seen = [], set()
    for q in qs:
        k = norm(q["text"])
        if k in seen: continue
        seen.add(k); g = sorted(group[k]); assert old[q["query_id"]] <= set(g), q["query_id"]
        q["evidence_size"] = 1; keep.append((q, g))  # any one gold is sufficient
    dump = lambda f, rows: (dst / f).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    dump("queries.jsonl", (q for q, _ in keep))
    dump("evidence_bundles.jsonl", ({"query_id": q["query_id"], "sufficient_evidence_sets": [[d] for d in g]} for q, g in keep))
    (dst / "qrels.tsv").write_text("query_id\tcorpus_id\tscore\n" + "".join(f"{q['query_id']}\t{d}\t1\n" for q, g in keep for d in g), encoding="utf-8")
    roots[f"{name}-multigold"] = dst; runs_dir[f"{name}-multigold"] = runs_dir[name]
    report["multigold"][name] = {"queries_before": len(qs), "queries_after": len(keep), "duplicate_questions_dropped": len(qs) - len(keep),
                                 "queries_with_more_than_one_gold": sum(len(g) > 1 for _, g in keep), "gold_added": sum(len(g) - 1 for _, g in keep)}
for name in ("csconda", "educoqa", "alqac"):  # fail fast before the GPU part: the new layout loads and scores
    d = S.load(roots[f"{name}-multigold"]); qids = [q["query_id"] for q in d["queries"]]
    rows = {r["query_id"]: r for r in map(json.loads, (runs_dir[name] / "aiteam-norerank.jsonl").read_text().splitlines())}
    print(name, "aiteam nDCG@10 multigold", np.mean([v["ndcg@10"] for v in S.score(rows, d, qids).values()]))
print("multigold", json.dumps(report["multigold"]))

# 2. leak check, fixed -----------------------------------------------------------------------------------------------
from huggingface_hub import snapshot_download  # noqa: E402
zdir = Path(snapshot_download("GreenNode/zalo-ai-legal-text-retrieval-vn", repo_type="dataset", revision="12d76d4d04b94ceada970fcfbe7fec20bfa97389",
                              allow_patterns=["corpus.jsonl", "qrels/train.jsonl"]))
rd = lambda p: [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l]
strip = lambda s: re.sub(r"^điều\s+\d+[a-zđ]*\s*[.:]?\s*", "", norm(s))
words = lambda s: set(re.findall(r"\w+", strip(s)))
zc = {r["_id"]: f"{r['title']} {r['text']}" for r in rd(zdir / "corpus.jsonl")}
zgold = sorted({r["corpus-id"] for r in rd(zdir / "qrels/train.jsonl") if r["corpus-id"] in zc})
zw = [words(zc[i]) for i in zgold]
inv = defaultdict(list)
for j, ws in enumerate(zw):
    for w in ws: inv[w].append(j)
def best_jaccard(text):
    a = words(text)
    if not a: return 0.0
    cand = Counter(j for w in a for j in inv.get(w, ()))
    return max([n / len(a | zw[j]) for j, n in cand.most_common(20)] or [0.0])
for name in ("alqac2023", "alqac2024", "alqac2025", "alqac"):
    data = S.load(roots[name]); text = {d["_id"]: d["text"] for d in data["docs"]}
    golds = sorted({g for q in data["queries"] for g in data["qrels"][q["query_id"]]})
    bj = {g: best_jaccard(text[g]) for g in golds}
    report["leak"][name] = {"gold_articles": len(golds), **{f"gold_jaccard>={t}": sum(v >= t for v in bj.values()) for t in (0.8, 0.95)},
                            **{f"questions_with_gold_jaccard>={t}": sum(any(bj[g] >= t for g in data["qrels"][q["query_id"]]) for q in data["queries"])
                               for t in (0.8, 0.95)}, "questions": len(data["queries"])}
print("leak", json.dumps(report["leak"]))

# 3. zero-shot control at the same reading length as RQ3 MaxP ---------------------------------------------------------
def find(pattern):
    hits = sorted({str(Path(p).parent) for p in glob.glob(f"/kaggle/input/**/{pattern}/model.safetensors", recursive=True)})
    assert hits, f"no model for {pattern}"
    return hits[0]
RQ3 = {s: find(f"7_distill-seed{s}/best") for s in SEEDS}
rerank = lambda model, pool, root, out, *extra: subprocess.run([sys.executable, str(Z / "rq3/rerank.py"), "--model", model, "--pools-file", str(pool),
                                                                "--dataset-root", str(root), "--out", str(out), "--device", "cuda", *extra], check=True)
import torch  # noqa: E402
from sentence_transformers import SentenceTransformer  # noqa: E402
AITEAM = snapshot_download("AITeamVN/Vietnamese_Embedding", revision="dea33aa1ab339f38d66ae0a40e6c40e0a9249568")
m = SentenceTransformer(AITEAM, device="cuda"); m.half(); m.max_seq_length = 512; tok = m.tokenizer
enc = lambda xs: m.encode(xs, batch_size=32, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False).astype(np.float32)
for name in ORIG:
    out = work / name; out.mkdir(exist_ok=True); root = roots[name]
    rerank("aiteamrr", runs_dir[name] / "aiteam-norerank.jsonl", root, out / "aiteam+aiteamrr-maxp.jsonl", "--maxp")
    data = S.load(root); docs, qs = data["docs"], data["queries"]
    wins, owner = [], []
    for i, doc in enumerate(docs):
        ids = tok(doc["text"], add_special_tokens=False)["input_ids"]
        starts = [0] if len(ids) <= 510 else list(range(0, len(ids) - 510, 256)) + [len(ids) - 510]
        for s0 in starts:
            wins.append(doc["text"] if len(starts) == 1 else tok.decode(ids[s0: s0 + 510])); owner.append(i)
    wv, qv = enc(wins), enc([q["text"] for q in qs]); firsts = np.searchsorted(owner, np.arange(len(docs)))
    pool = out / "aiteammaxp-norerank.jsonl"
    pool.write_text("".join(json.dumps({"query_id": q["query_id"], "ranked": [docs[i]["_id"] for i in np.argsort(-np.maximum.reduceat(wv @ v, firsts), kind="stable")[:100]]}) + "\n"
                            for q, v in zip(qs, qv)))
    del wv
    rerank("aiteamrr", pool, root, out / "aiteammaxp+aiteamrr-maxp.jsonl", "--maxp")
    for s in SEEDS: rerank(RQ3[s], pool, root, out / f"aiteammaxp+rq3-s{s}-maxp.jsonl", "--maxp")
    print("done", name, len(wins), "windows", flush=True)
del m; torch.cuda.empty_cache()

# 4. scoring ---------------------------------------------------------------------------------------------------------
load_rows = lambda p: {r["query_id"]: r for r in (json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l)}
DATA, PERQ = {}, {}
def perq(name, run):
    if (name, run) not in PERQ:
        data = DATA.setdefault(name, S.load(roots[name])); qids = [q["query_id"] for q in data["queries"]]
        base = name.removesuffix("-multigold"); f = work / base / f"{run}.jsonl"
        pq = S.score(load_rows(f if f.exists() else runs_dir[name] / f"{run}.jsonl"), data, qids)
        PERQ[(name, run)] = {k: np.array([pq[q][k] for q in qids]) for k in ("ndcg@10", "recall@30", "full_evidence@5", "hit@1")}
    return PERQ[(name, run)]
nd = lambda name, run: perq(name, run)["ndcg@10"]
mean3 = lambda name, pat: np.mean([nd(name, pat.format(s=s)) for s in SEEDS], axis=0)

def paired(d):
    n = len(d); idx = np.random.default_rng(S.Z.SEED).integers(n, size=(S.Z.BOOTSTRAP_RESAMPLES, n)); mm = d[idx].mean(axis=1)
    flips = np.random.default_rng(S.Z.SEED).choice([-1.0, 1.0], size=(10000, n))
    return {"mean": float(d.mean()), "ci95": [float(x) for x in np.percentile(mm, [2.5, 97.5])], "ci90": [float(x) for x in np.percentile(mm, [5, 95])],
            "p": float((np.abs((flips * d).mean(axis=1)) >= abs(d.mean()) - 1e-12).mean())}
def holm(ps):
    order = sorted(range(len(ps)), key=lambda i: ps[i]); out = [0.0] * len(ps); run = 0.0
    for r, i in enumerate(order): run = max(run, min(1.0, (len(ps) - r) * ps[i])); out[i] = run
    return out

STAT_SETS = ["zalo-test", "alqac2023", "alqac2024", "alqac2025", "alqac-multigold", "csconda-multigold", "educoqa-multigold", "vihealthqa"]
CONFIGS = ["aiteam-norerank", "aiteam+aiteamrr-512", "aiteam+aiteamrr-maxp", "aiteam+rq3-s{s}-maxp", "aiteam+rq3-s{s}-trim-maxp", "rq2-s{s}-norerank",
           "rq2-s{s}+aiteamrr-512", "rq2-s{s}+rq3-s{s}-maxp", "aiteammaxp-norerank", "aiteammaxp+aiteamrr-maxp", "aiteammaxp+rq3-s{s}-maxp"]
for name in STAT_SETS + ["csconda", "educoqa", "alqac"]:
    report["new_runs"][name] = {c: {k: float(np.mean([perq(name, c.format(s=s))[k].mean() for s in SEEDS])) for k in ("ndcg@10", "recall@30", "full_evidence@5", "hit@1")}
                                for c in CONFIGS}
for name in STAT_SETS:
    both = mean3(name, "rq2-s{s}+rq3-s{s}-maxp")
    refs = {"vs_aiteam+aiteamrr-512": nd(name, "aiteam+aiteamrr-512"), "vs_rq2+aiteamrr-512": mean3(name, "rq2-s{s}+aiteamrr-512"),
            "vs_aiteam+rq3": mean3(name, "aiteam+rq3-s{s}-maxp")}
    tests = {k: paired(both - v) for k, v in refs.items()}
    for (k, r), ph in zip(tests.items(), holm([r["p"] for r in tests.values()])):
        per = [paired(nd(name, f"rq2-s{s}+rq3-s{s}-maxp") - (refs[k] if k == "vs_aiteam+aiteamrr-512" else
               nd(name, (f"rq2-s{s}+aiteamrr-512" if "rq2" in k else f"aiteam+rq3-s{s}-maxp")))) for s in SEEDS]
        r["p_holm"] = ph; r["seeds_p<0.05_same_sign"] = int(sum(x["p"] < 0.05 and np.sign(x["mean"]) == np.sign(r["mean"]) for x in per))
        report["family_seedmean"][f"{name}/{k}"] = r
    rq3 = mean3(name, "aiteam+rq3-s{s}-maxp")
    for k, (a, b) in {"rq3_vs_aiteamrr-512 (aiteam pool)": (rq3, nd(name, "aiteam+aiteamrr-512")),
                      "rq3_vs_aiteamrr-maxp (aiteam pool)": (rq3, nd(name, "aiteam+aiteamrr-maxp")),
                      "rq3_vs_aiteamrr-maxp (aiteam-maxp pool)": (mean3(name, "aiteammaxp+rq3-s{s}-maxp"), nd(name, "aiteammaxp+aiteamrr-maxp"))}.items():
        r = paired(a - b); r["equivalent_pm0.03"] = bool(-0.03 < r["ci90"][0] and r["ci90"][1] < 0.03)
        report["tost_seedmean"][f"{name}/{k}"] = r
rng = np.random.default_rng(S.Z.SEED)
GAINS = {"rq2_vs_aiteam": lambda n: mean3(n, "rq2-s{s}-norerank") - nd(n, "aiteam-norerank"),
         "rq3_vs_aiteamrr-maxp": lambda n: mean3(n, "aiteam+rq3-s{s}-maxp") - nd(n, "aiteam+aiteamrr-maxp"),
         "both_vs_aiteam+aiteamrr-512": lambda n: mean3(n, "rq2-s{s}+rq3-s{s}-maxp") - nd(n, "aiteam+aiteamrr-512")}
for kind, g in GAINS.items():
    gz = g("zalo-test"); bz = gz[rng.integers(len(gz), size=(S.Z.BOOTSTRAP_RESAMPLES, len(gz)))].mean(axis=1)
    for name in STAT_SETS[1:]:
        gx = g(name); bx = gx[rng.integers(len(gx), size=(S.Z.BOOTSTRAP_RESAMPLES, len(gx)))].mean(axis=1)
        report["transfer_seedmean"][f"{kind}/{name}"] = {"gain_set": float(gx.mean()), "gain_zalo": float(gz.mean()), "diff": float(gx.mean() - gz.mean()),
                                                         "ci95": [float(x) for x in np.percentile(bx - bz, [2.5, 97.5])]}

(work / "rq4_fix.json").write_text(json.dumps(report, ensure_ascii=False, indent=1, default=lambda o: o.item() if hasattr(o, "item") else str(o)))
f3 = lambda x: f"{x:+.3f}"
print("\n## Multi-gold qrels\n" + json.dumps(report["multigold"], indent=1))
print("\n## Leak ALQAC -> Zalo train gold (word-set Jaccard, 'Điều N.' stripped)\n" + json.dumps(report["leak"], indent=1))
print("\n## nDCG@10 / recall@30 / FE@5 (seed mean where a config has seeds)")
for name, rs in report["new_runs"].items():
    for c, r in rs.items(): print(f"| {name} | {c.replace('{s}', 'S')} | {r['ndcg@10']:.4f} | {r['recall@30']:.4f} | {r['full_evidence@5']:.4f} | {r['hit@1']:.4f} |")
print("\n## Family on seed-mean nDCG@10, Holm over 3 per set")
for k, r in report["family_seedmean"].items():
    print(f"| {k} | {f3(r['mean'])} [{f3(r['ci95'][0])}; {f3(r['ci95'][1])}] | p={r['p']:.4f} | p_holm={r['p_holm']:.4f} | seeds {r['seeds_p<0.05_same_sign']}/3 |")
print("\n## TOST +-0.03 on seed-mean nDCG@10 (CI90)")
for k, r in report["tost_seedmean"].items():
    print(f"| {k} | {f3(r['mean'])} CI90 [{f3(r['ci90'][0])}; {f3(r['ci90'][1])}] | equivalent={r['equivalent_pm0.03']} |")
print("\n## Transfer on seed-mean gains: gain on set - gain on Zalo [CI95]")
for k, r in report["transfer_seedmean"].items():
    print(f"| {k} | set {f3(r['gain_set'])} | zalo {f3(r['gain_zalo'])} | diff {f3(r['diff'])} [{f3(r['ci95'][0])}; {f3(r['ci95'][1])}] |")
