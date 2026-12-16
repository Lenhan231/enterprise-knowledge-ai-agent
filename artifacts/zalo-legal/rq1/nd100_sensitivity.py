"""RQ1 sensitivity (16/12): re-score the saved v2 test rankings (kernel anquocc/commit-6e30506) on all 788 test questions
and on the 582 whose gold articles are not in Nghị định 100/2019 (26.1% of test vs 8.5% train / 9.6% dev). No model is run."""
import glob, json, subprocess, sys
from pathlib import Path
import numpy as np
subprocess.run(["git", "clone", "-q", "--depth", "1", "-b", "dataset/trunglam-eval", "https://github.com/Lenhan231/enterprise-knowledge-ai-agent.git", "/tmp/src"], check=True)
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pyvi==0.1.1", "pytrec-eval-terrier"], check=True)
subprocess.run([sys.executable, "/tmp/src/artifacts/trunglam/rq1/tools/zalo.py", "/tmp/zalo-test"], check=True)
sys.path.insert(0, "/tmp/src/artifacts/zalo-legal/eval")
import score as S
data = S.load(Path("/tmp/zalo-test")); allq = [q["query_id"] for q in data["queries"]]
keep = [q for q in allq if not any(a.startswith("100/2019/n") for a in data["qrels"][q])]
print("questions", len(allq), "without ND100", len(keep))
files = {}
_all = sorted(glob.glob("/kaggle/input/**/*.jsonl", recursive=True)); print("jsonl files", len(_all), [x for x in _all if x.endswith("/aiteam.jsonl")])
for x in _all:
    if x.endswith("/aiteam.jsonl"):
        l = open(x).readline(); print(x, l[:300]); print("lines", sum(1 for _ in open(x)))
for p in sorted(glob.glob("/kaggle/input/**/*.jsonl", recursive=True)):
    try: rows = {r["query_id"]: r for r in map(json.loads, open(p).read().splitlines()) if "ranked" in r}
    except Exception: continue
    if set(allq) <= set(rows): files.setdefault(Path(p).stem, rows)
print("runs", len(files))
res = {}
for name, rows in files.items():
    pa, pk = S.score(rows, data, allq), S.score(rows, data, keep)
    res[name] = {f"{k}_{tag}": float(np.mean([pq[q][k] for q in qs])) for tag, pq, qs in (("all", pa, allq), ("noND100", pk, keep))
                 for k in ("full_evidence@5", "ndcg@10")}
rank = lambda key: {n: i + 1 for i, (n, _) in enumerate(sorted(res.items(), key=lambda kv: -kv[1][key]))}
ra, rk = rank("full_evidence@5_all"), rank("full_evidence@5_noND100")
print("| config | FE@5 all (788) | FE@5 no ND100 (582) | rank all | rank no ND100 | nDCG@10 all | nDCG@10 no ND100 |")
for n in sorted(res, key=lambda n: ra[n]):
    r = res[n]
    print(f"| {n} | {r['full_evidence@5_all']*788:.0f} ({r['full_evidence@5_all']:.3f}) | {r['full_evidence@5_noND100']*len(keep):.0f} ({r['full_evidence@5_noND100']:.3f}) | {ra[n]} | {rk[n]} | {r['ndcg@10_all']:.3f} | {r['ndcg@10_noND100']:.3f} |")
Path("/kaggle/working/nd100.json").write_text(json.dumps(res, indent=1))
