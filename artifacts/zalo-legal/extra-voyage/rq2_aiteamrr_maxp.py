"""Supplementary (post-freeze, 25/12): the missing cell of the all-MaxP 2x2 on Zalo test: RQ2 MaxP embedding + aiteamrr MaxP reranker.
Reranks the frozen RQ2 top 30 (seeds 42/43/44) with rq3/rerank.py --maxp, the code behind the 0.887 cell; no embedding is run.
Compares with the other three MaxP cells (saved rankings), cluster bootstrap as rq4/scripts/rq_cluster.py.
Kaggle: GPU T4 x2 (or x1), Internet on, notebook inputs anquocc/zalo-rq2rq3-test and anquocc/rq4-fix. No secret. Output: rq2-aiteamrr-maxp.json."""
import glob, json, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from queue import Queue
import numpy as np

INPUT, DEVICE = "/kaggle/input", "cuda"
SEEDS, B = (42, 43, 44), 10000
work, repo, root = Path("/kaggle/working"), Path("/tmp/src"), Path("/tmp/zalo-test")
def saved(kernel, run):
    hits = glob.glob(f"{INPUT}/**/{kernel}/**/zalo-test/{run}.jsonl", recursive=True); assert hits, f"Add Input > Notebook > anquocc/{kernel} ({run})"
    return Path(sorted(hits)[0])
POOL = {s: saved("zalo-rq2rq3-test", f"rq2-s{s}-norerank") for s in SEEDS}
RUNS = {"aiteam+aiteamrr": [saved("rq4-fix", "aiteammaxp+aiteamrr-maxp")], "aiteam+rq3": [saved("rq4-fix", f"aiteammaxp+rq3-s{s}-maxp") for s in SEEDS],
        "rq2+rq3": [saved("zalo-rq2rq3-test", f"rq2-s{s}+rq3-s{s}-maxp") for s in SEEDS],
        "rq2+aiteamrr-512": [saved("zalo-rq2rq3-test", f"rq2-s{s}+aiteamrr-512") for s in SEEDS]}
FROZEN = {"aiteam+aiteamrr": 0.8874, "aiteam+rq3": 0.8569, "rq2+rq3": 0.8537, "rq2+aiteamrr-512": 0.8635}  # rq4/results/rq4-fix-20261217.md

if not repo.exists():
    subprocess.run(["git", "clone", "-q", "--depth", "1", "-b", "dataset/trunglam-eval", "https://github.com/Lenhan231/enterprise-knowledge-ai-agent.git", str(repo)], check=True)
commit = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pyvi==0.1.1", "pytrec-eval-terrier"], check=True)
Z = repo / "artifacts/zalo-legal"
subprocess.run([sys.executable, str(repo / "artifacts/trunglam/rq1/tools/zalo.py"), str(root)], check=True)
import torch
assert DEVICE == "cpu" or torch.cuda.is_available(), "Khong co GPU: Settings > Accelerator = GPU T4 x2 roi chay lai"
sys.path.insert(0, str(Z / "eval"))
import score as S  # noqa: E402

data = S.load(root); qids = [q["query_id"] for q in data["queries"]]
rows = lambda p: {r["query_id"]: r for r in map(json.loads, Path(p).read_text(encoding="utf-8").splitlines())}
METRICS = ("ndcg@10", "full_evidence@5", "hit@1", "recall@30")
def per_question(files):  # metric -> per-question values, seeds averaged; also each seed's mean nDCG@10
    pq = [S.score(rows(f), data, qids) for f in files]
    return {k: np.mean([[p[q][k] for q in qids] for p in pq], axis=0) for k in METRICS}, [float(np.mean([p[q]["ndcg@10"] for q in qids])) for p in pq]
per, seeds = {}, {}
for name, files in RUNS.items():  # fail before the GPU part if the saved runs do not give the frozen numbers
    per[name], seeds[name] = per_question(files); got = per[name]["ndcg@10"].mean()
    print("CONTROL", name, round(float(got), 4), "frozen", FROZEN[name], flush=True); assert abs(got - FROZEN[name]) < 1e-3, name

gpus = Queue(); [gpus.put(i) for i in range(max(1, torch.cuda.device_count()))]
def rerank(s):
    out, g = work / f"rq2-s{s}+aiteamrr-maxp.jsonl", gpus.get()
    try: subprocess.run([sys.executable, str(Z / "rq3/rerank.py"), "--model", "aiteamrr", "--pools-file", str(POOL[s]), "--dataset-root", str(root), "--out", str(out),
                         "--device", DEVICE, "--maxp"], check=True, env={**os.environ, "CUDA_VISIBLE_DEVICES": str(g)})
    finally: gpus.put(g)
    return out
with ThreadPoolExecutor(gpus.qsize()) as ex: RUNS["rq2+aiteamrr"] = list(ex.map(rerank, SEEDS))
NEW = "rq2+aiteamrr"; per[NEW], seeds[NEW] = per_question(RUNS[NEW])

# same reranker as the 0.887 cell? the score of a (question, article) pair saved in both top 5s must agree
b = rows(RUNS["aiteam+aiteamrr"][0]); diff = [abs(v - b[q]["scores"][d]) for f in RUNS[NEW] for q, r in rows(f).items() for d, v in r["scores"].items() if d in b[q]["scores"]]
parent = list(range(len(qids))); owner = {}
def find(i):
    while parent[i] != i: parent[i] = parent[parent[i]]; i = parent[i]
    return i
for i, q in enumerate(qids):  # clusters = questions linked by a shared gold article
    for a in data["qrels"][q]:
        if a in owner: parent[find(i)] = find(owner[a])
        else: owner[a] = i
comp = np.unique([find(i) for i in range(len(qids))], return_inverse=True)[1]; K = int(comp.max()) + 1
idx = np.random.default_rng(42).integers(K, size=(B, K)); size = np.bincount(comp, minlength=K).astype(float)
def cboot(d):
    m = np.bincount(comp, weights=d, minlength=K)[idx].sum(1) / size[idx].sum(1)
    return {"mean": float(d.mean()), "ci95_cluster": [float(x) for x in np.percentile(m, [2.5, 97.5])], "better_worse_equal": [int((d > 1e-9).sum()), int((d < -1e-9).sum()), int((abs(d) <= 1e-9).sum())]}
nd = {k: v["ndcg@10"] for k, v in per.items()}; nd100 = np.array([any(a.startswith("100/2019/n") for a in data["qrels"][q]) for q in qids])
res = {"commit": commit, "n": len(qids), "clusters": K, "gpu": torch.cuda.get_device_name() if DEVICE == "cuda" else DEVICE,
       "quality": {k: {**{m: float(v[m].mean()) for m in METRICS}, "ndcg@10_per_seed": seeds[k], "ndcg@10_nd100": float(v["ndcg@10"][nd100].mean()), "ndcg@10_other": float(v["ndcg@10"][~nd100].mean())} for k, v in per.items()},
       "same_reranker_check": {"pairs": len(diff), "max_abs_score_diff": max(diff, default=None)},
       "diff": {f"{NEW} - {k}": cboot(nd[NEW] - nd[k]) for k in FROZEN},
       "interaction_all_maxp": cboot(nd["rq2+rq3"] - nd[NEW] - nd["aiteam+rq3"] + nd["aiteam+aiteamrr"])}
(work / "rq2-aiteamrr-maxp.json").write_text(json.dumps(res, indent=1))
print("\n| nDCG@10, all MaxP | aiteamrr | RQ3 |\n|---|---:|---:|")
for e in ("aiteam", "rq2"): print(f"| {e} | {nd[e + '+aiteamrr'].mean():.4f} | {nd[e + '+rq3'].mean():.4f} |")
print("JSON", json.dumps(res)); print("Xong, khong co loi.")
