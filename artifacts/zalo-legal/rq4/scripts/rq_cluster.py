"""Post-hoc checks from the 17/12 academic review (An's items), on saved rankings only; no model is run.
RQ1: paired FE@5 / nDCG@10 deltas with CI95 by cluster (questions linked by a shared gold article), all 788 and without ND 100/2019.
RQ4: 2x2 interaction I = Y11 - Y10 - Y01 + Y00 on per-question nDCG@10 (seed mean), cluster bootstrap; the three family comparisons
with cluster CI; ALQAC rescored without questions whose gold overlaps Zalo train gold (Jaccard >= 0.8); question overlap across ALQAC years."""
import csv, glob, json, re, shutil, subprocess, sys, unicodedata
from collections import Counter, defaultdict
from hashlib import sha1
from pathlib import Path
import numpy as np

repo = Path("/tmp/src")
subprocess.run(["git", "clone", "-q", "--depth", "1", "-b", "dataset/trunglam-eval",
                "https://github.com/Lenhan231/enterprise-knowledge-ai-agent.git", str(repo)], check=True)
subprocess.run(["git", "clone", "-q", "--depth", "1", "https://github.com/longstnguyen/ViRE", "/tmp/vire"], check=True)
print("commit", subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip())
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pyvi==0.1.1", "pytrec-eval-terrier"], check=True)
subprocess.run([sys.executable, str(repo / "artifacts/trunglam/rq1/tools/zalo.py"), "/tmp/zalo-test"], check=True)
sys.path.insert(0, str(repo / "artifacts/zalo-legal/eval"))
import score as S  # noqa: E402

B, SEED, SEEDS = 10000, 42, (42, 43, 44)
csv.field_size_limit(10**9)
norm = lambda s: re.sub(r"\s+", " ", unicodedata.normalize("NFC", s)).strip().lower()
rd = lambda p: [json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l]
load_rows = lambda p: {r["query_id"]: r for r in rd(p) if "ranked" in r}
first = lambda pat: (sorted(glob.glob(pat, recursive=True)) or [None])[0]
out = {"rq1": {}, "rq4_interaction": {}, "rq4_family_cluster": {}, "rq4_leakfree": {}, "alqac_year_overlap": {}, "clusters": {}}

def clusters(data, qids):
    """Connected components of questions that share any gold article."""
    parent = list(range(len(qids))); owner = {}
    def f(i):
        while parent[i] != i: parent[i] = parent[parent[i]]; i = parent[i]
        return i
    for i, q in enumerate(qids):
        for a in data["qrels"][q]:
            if a in owner: parent[f(i)] = f(owner[a])
            else: owner[a] = i
    roots = [f(i) for i in range(len(qids))]; ids = {r: k for k, r in enumerate(dict.fromkeys(roots))}
    return np.array([ids[r] for r in roots])

def cboot(d, comp):
    K = comp.max() + 1; cs = np.bincount(comp, weights=d, minlength=K); cn = np.bincount(comp, minlength=K).astype(float)
    idx = np.random.default_rng(SEED).integers(K, size=(B, K)); m = cs[idx].sum(1) / cn[idx].sum(1)
    iq = np.random.default_rng(SEED).integers(len(d), size=(B, len(d))); mq = d[iq].mean(1)
    return {"mean": float(d.mean()), "ci95_cluster": [float(x) for x in np.percentile(m, [2.5, 97.5])],
            "ci95_question": [float(x) for x in np.percentile(mq, [2.5, 97.5])], "clusters": int(K), "n": int(len(d))}

# RQ1 ----------------------------------------------------------------------------------------------------------------
zdata = S.load(Path("/tmp/zalo-test")); allq = [q["query_id"] for q in zdata["queries"]]
noq = [q for q in allq if not any(a.startswith("100/2019/n") for a in zdata["qrels"][q])]
runs = {}
for p in sorted(glob.glob("/kaggle/input/**/commit-6e30506/**/*.jsonl", recursive=True)):
    try: rows = load_rows(p)
    except Exception: continue
    if set(allq) <= set(rows): runs.setdefault(Path(p).stem, rows)
print("rq1 runs", len(runs))
RQ1 = [("aiteam+aiteamrr", "aiteam"), ("hyb_aiteam+aiteamrr", "aiteam"), ("aiteam", "hyb_aiteam"), ("aiteam", "hyb_minilm+mminilm"),
       ("aiteam", "bm25"), ("hyb_aiteam+aiteamrr", "aiteam+aiteamrr")]
for tag, qs in (("all788", allq), ("noND100_582", noq)):
    comp = clusters(zdata, qs); out["clusters"][f"zalo-{tag}"] = int(comp.max() + 1)
    sc = {n: S.score(runs[n], zdata, qs) for n in {x for pair in RQ1 for x in pair}}
    for a, b in RQ1:
        for k in ("full_evidence@5", "ndcg@10"):
            d = np.array([sc[a][q][k] - sc[b][q][k] for q in qs]); out["rq1"][f"{tag}/{a} - {b}/{k}"] = cboot(d, comp)

# RQ4 ----------------------------------------------------------------------------------------------------------------
roots = {Path(p).parent.name: Path(p).parent for p in glob.glob("/kaggle/input/**/legal-crossdomain-eval/*/corpus.jsonl", recursive=True)}
roots["zalo-test"] = Path("/tmp/zalo-test")
src = {n: Path(first(f"/kaggle/input/**/{'zalo-rq2rq3-test' if n == 'zalo-test' else 'crossdomain-eval-2x2'}/{n}/aiteam-norerank.jsonl")).parent for n in roots}
fixdir = {n: Path(p).parent for n in roots if (p := first(f"/kaggle/input/**/rq4-fix/{n}/aiteam+aiteamrr-maxp.jsonl"))}
print("fix dirs", sorted(fixdir))
hid = lambda s: sha1(norm(s).encode()).hexdigest()[:16]
for name, csvname in (("csconda", "CSConDa"), ("educoqa", "EduCoQA"), ("alqac", "ALQAC")):  # same multi-gold rebuild as rq4_fix.py
    group = defaultdict(set)
    for r in csv.DictReader(open(f"/tmp/vire/data/{csvname}.csv", encoding="utf-8-sig")): group[norm(r["question"])].add(f"c{hid(r['context'])}")
    s0, dst = roots[name], Path(f"/tmp/fixed/{name}-multigold"); shutil.copytree(s0, dst)
    keep, seen = [], set()
    for q in rd(s0 / "queries.jsonl"):
        k = norm(q["text"])
        if k in seen: continue
        seen.add(k); q["evidence_size"] = 1; keep.append((q, sorted(group[k])))
    dump = lambda f, rows: (dst / f).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    dump("queries.jsonl", (q for q, _ in keep))
    dump("evidence_bundles.jsonl", ({"query_id": q["query_id"], "sufficient_evidence_sets": [[d] for d in g]} for q, g in keep))
    (dst / "qrels.tsv").write_text("query_id\tcorpus_id\tscore\n" + "".join(f"{q['query_id']}\t{d}\t1\n" for q, g in keep for d in g), encoding="utf-8")
    roots[f"{name}-multigold"] = dst; src[f"{name}-multigold"] = src[name]; fixdir[f"{name}-multigold"] = fixdir.get(name)
DATA = {}
def nd(name, run, qids=None):
    data = DATA.setdefault(name, S.load(roots[name])); qids = qids or [q["query_id"] for q in data["queries"]]
    f = src[name] / f"{run}.jsonl"
    if not f.exists(): f = fixdir[name] / f"{run}.jsonl"
    pq = S.score(load_rows(f), data, qids); return np.array([pq[q]["ndcg@10"] for q in qids])
m3 = lambda name, pat, qids=None: np.mean([nd(name, pat.format(s=s), qids) for s in SEEDS], axis=0)
SETS = ["zalo-test", "alqac2023", "alqac2024", "alqac2025", "alqac-multigold", "csconda-multigold", "educoqa-multigold", "vihealthqa"]
for name in SETS:
    data = DATA.setdefault(name, S.load(roots[name])); qids = [q["query_id"] for q in data["queries"]]; comp = clusters(data, qids)
    out["clusters"][name] = int(comp.max() + 1)
    Y11, Y10 = m3(name, "rq2-s{s}+rq3-s{s}-maxp"), m3(name, "rq2-s{s}+aiteamrr-512")
    Y01, Y00 = m3(name, "aiteam+rq3-s{s}-maxp"), nd(name, "aiteam+aiteamrr-512")
    out["rq4_interaction"][name] = {**cboot(Y11 - Y10 - Y01 + Y00, comp), "cells": [float(Y00.mean()), float(Y01.mean()), float(Y10.mean()), float(Y11.mean())]}
    for k, ref in (("vs_aiteam+aiteamrr-512", Y00), ("vs_rq2+aiteamrr-512", Y10), ("vs_aiteam+rq3", Y01)):
        out["rq4_family_cluster"][f"{name}/{k}"] = cboot(Y11 - ref, comp)
    out["rq4_family_cluster"][f"{name}/rq3_vs_aiteamrr-maxp"] = cboot(Y01 - nd(name, "aiteam+aiteamrr-maxp"), comp)

# ALQAC leak-free rescoring -------------------------------------------------------------------------------------------
from huggingface_hub import snapshot_download  # noqa: E402
zdir = Path(snapshot_download("GreenNode/zalo-ai-legal-text-retrieval-vn", repo_type="dataset", revision="12d76d4d04b94ceada970fcfbe7fec20bfa97389",
                              allow_patterns=["corpus.jsonl", "qrels/train.jsonl"]))
strip = lambda s: re.sub(r"^điều\s+\d+[a-zđ]*\s*[.:]?\s*", "", norm(s))
words = lambda s: set(re.findall(r"\w+", strip(s)))
zc = {r["_id"]: f"{r['title']} {r['text']}" for r in rd(zdir / "corpus.jsonl")}
zw = [words(zc[i]) for i in sorted({r["corpus-id"] for r in rd(zdir / "qrels/train.jsonl") if r["corpus-id"] in zc})]
inv = defaultdict(list)
for j, ws in enumerate(zw):
    for w in ws: inv[w].append(j)
def bj(text):
    a = words(text)
    if not a: return 0.0
    return max([n / len(a | zw[j]) for j, n in Counter(j for w in a for j in inv.get(w, ())).most_common(20)] or [0.0])
COMPS = {"rq2_vs_aiteam": ("rq2-s{s}-norerank", "aiteam-norerank"), "rq3_vs_aiteamrr-maxp": ("aiteam+rq3-s{s}-maxp", "aiteam+aiteamrr-maxp"),
         "both_vs_aiteam+aiteamrr-512": ("rq2-s{s}+rq3-s{s}-maxp", "aiteam+aiteamrr-512")}
for name in ("alqac2023", "alqac2024", "alqac2025", "alqac-multigold"):
    data = DATA.setdefault(name, S.load(roots[name])); text = {d["_id"]: d["text"] for d in data["docs"]}
    qids = [q["query_id"] for q in data["queries"]]; leak = {g for q in qids for g in data["qrels"][q] if bj(text[g]) >= 0.8}
    clean = [q for q in qids if not set(data["qrels"][q]) & leak]
    res = {"questions_before": len(qids), "questions_after": len(clean)}
    for k, (a, b) in COMPS.items():
        for tag, qs in (("all", qids), ("clean", clean)):
            d = m3(name, a, qs) - (m3(name, b, qs) if "{s}" in b else nd(name, b, qs)); res[f"{k}/{tag}"] = cboot(d, clusters(data, qs))
    for c in ("aiteam-norerank", "aiteam+aiteamrr-512", "aiteam+aiteamrr-maxp"):
        res[f"ndcg/{c}/clean"] = float(nd(name, c, clean).mean())
    for c in ("rq2-s{s}-norerank", "aiteam+rq3-s{s}-maxp", "rq2-s{s}+rq3-s{s}-maxp"):
        res[f"ndcg/{c.replace('{s}', 'S')}/clean"] = float(m3(name, c, clean).mean())
    out["rq4_leakfree"][name] = res
qtext = {n: {norm(q["text"]) for q in S.load(roots[n])["queries"]} for n in ("alqac2023", "alqac2024", "alqac2025")}
out["alqac_year_overlap"] = {"2023&2024": len(qtext["alqac2023"] & qtext["alqac2024"]), "2023&2025": len(qtext["alqac2023"] & qtext["alqac2025"]),
                             "2024&2025": len(qtext["alqac2024"] & qtext["alqac2025"]), "all3": len(qtext["alqac2023"] & qtext["alqac2024"] & qtext["alqac2025"]),
                             "sizes": {k: len(v) for k, v in qtext.items()}}

Path("/kaggle/working/rq_cluster.json").write_text(json.dumps(out, ensure_ascii=False, indent=1))
f = lambda x: f"{x:+.4f}"
c = lambda r: f"{f(r['mean'])} | cụm [{f(r['ci95_cluster'][0])}; {f(r['ci95_cluster'][1])}] | câu [{f(r['ci95_question'][0])}; {f(r['ci95_question'][1])}] | {r['clusters']} cụm / {r['n']} câu"
print("\n## Clusters\n" + json.dumps(out["clusters"]))
print("\n## RQ1 paired deltas (cluster CI95)")
for k, r in out["rq1"].items(): print(f"| {k} | {c(r)} |")
print("\n## RQ4 interaction I = Y11 - Y10 - Y01 + Y00 (nDCG@10, seed mean); cells Y00 Y01 Y10 Y11")
for k, r in out["rq4_interaction"].items(): print(f"| {k} | {c(r)} | cells {' '.join(f'{x:.4f}' for x in r['cells'])} |")
print("\n## RQ4 family + RQ3 vs aiteamrr-maxp (cluster CI95)")
for k, r in out["rq4_family_cluster"].items(): print(f"| {k} | {c(r)} |")
print("\n## ALQAC without leaked questions")
for n, res in out["rq4_leakfree"].items():
    print(f"### {n}: {res['questions_before']} -> {res['questions_after']}")
    for k, r in res.items():
        if isinstance(r, dict): print(f"| {k} | {c(r)} |")
        elif k.startswith("ndcg/"): print(f"| {k} | {r:.4f} |")
print("\n## ALQAC question overlap across years\n" + json.dumps(out["alqac_year_overlap"]))
