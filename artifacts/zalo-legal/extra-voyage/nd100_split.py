"""Post-freeze (21/12): Zalo test nDCG@10 / FE@5 split into questions whose gold article is in Nghị định 100/2019 vs the rest.
Re-scores saved rankings only (kernels anquocc/zalo-rq2rq3-test v1, anquocc/rq4-fix v3); no model is run, no frozen number changes.
Usage: python nd100_split.py DATASET_ROOT ZALO_RQ2RQ3_DIR RQ4FIX_DIR > out.json   (DATASET_ROOT from trunglam/rq1/tools/zalo.py)"""
import json, sys
from pathlib import Path
import numpy as np
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eval"))
if "--no-torch" in sys.argv:  # shortcut: run.py imports model libs at top; metrics are pure numpy, so stub them on a CPU box without torch
    import sklearn.feature_extraction.text  # noqa: F401  (scipy probes torch.Tensor at import; load it before the stub)
    from unittest import mock; sys.argv.remove("--no-torch")
    for m in ("torch", "sentence_transformers"): sys.modules[m] = mock.MagicMock()
import score as S

root, a, b = map(Path, sys.argv[1:4])
data = S.load(root)
allq = [q["query_id"] for q in data["queries"]]
nd = lambda q: any(d.startswith("100/2019/n") for d in data["qrels"][q])
groups = {"all": allq, "nd100": [q for q in allq if nd(q)], "other": [q for q in allq if not nd(q)]}
RUNS = {  # label -> ranking files (seeds averaged)
    "aiteam (no rerank, 512)": [a / "aiteam-norerank.jsonl"],
    "aiteam MaxP (no rerank)": [b / "aiteammaxp-norerank.jsonl"],
    "aiteam + aiteamrr 512": [a / "aiteam+aiteamrr-512.jsonl"],
    "aiteam MaxP + aiteamrr MaxP (0.887)": [b / "aiteammaxp+aiteamrr-maxp.jsonl"],
    "aiteam + RQ3": [a / f"aiteam+rq3-s{s}-maxp.jsonl" for s in (42, 43, 44)],
    "RQ2 + RQ3": [a / f"rq2-s{s}+rq3-s{s}-maxp.jsonl" for s in (42, 43, 44)],
}
rows = lambda p: {r["query_id"]: r for r in map(json.loads, p.read_text().splitlines())}
perq = {}  # label -> metric -> qid -> seed-mean value
for lab, files in RUNS.items():
    pqs = [S.score(rows(f), data, allq) for f in files]
    perq[lab] = {k: {q: float(np.mean([p[q][k] for p in pqs])) for q in allq} for k in ("ndcg@10", "full_evidence@5")}

def boot(x, n=10000, seed=42):  # per-question paired bootstrap CI95 of a mean difference
    x = np.asarray(x); i = np.random.default_rng(seed).integers(0, len(x), (n, len(x)))
    return [float(v) for v in np.percentile(x[i].mean(1), [2.5, 97.5])]

par = {}  # clusters = questions linked by a shared gold article (union-find), as in rq3/results/cluster_sensitivity.py
find = lambda x: x if par.setdefault(x, x) == x else find(par[x])
for q in allq:
    for d in data["qrels"][q]: par[find("q:" + q)] = find("d:" + d)
cl = {q: find("q:" + q) for q in allq}

def cboot(d, qs, n=10000, seed=42):  # cluster bootstrap CI95: resample clusters, not questions
    by = {}
    for q, v in zip(qs, d): by.setdefault(cl[q], []).append(v)
    sums = np.array([sum(v) for v in by.values()]); cnt = np.array([len(v) for v in by.values()])
    i = np.random.default_rng(seed).integers(0, len(sums), (n, len(sums)))
    return [float(v) for v in np.percentile(sums[i].sum(1) / cnt[i].sum(1), [2.5, 97.5])]

out = {"n": {g: len(v) for g, v in groups.items()}, "clusters": {g: len({cl[q] for q in v}) for g, v in groups.items()}, "metrics": {}, "gaps": {}}
for lab in RUNS:
    out["metrics"][lab] = {g: {k: float(np.mean([perq[lab][k][q] for q in qs])) for k in perq[lab]} for g, qs in groups.items()}
for hi, lo in [("aiteam MaxP + aiteamrr MaxP (0.887)", "RQ2 + RQ3"), ("aiteam + RQ3", "aiteam (no rerank, 512)"),
               ("RQ2 + RQ3", "aiteam + RQ3"), ("aiteam MaxP + aiteamrr MaxP (0.887)", "aiteam MaxP (no rerank)")]:
    out["gaps"][f"{hi} - {lo}"] = {g: {"d": float(np.mean(d := [perq[hi]["ndcg@10"][q] - perq[lo]["ndcg@10"][q] for q in qs])), "ci95": boot(d), "ci95_cluster": cboot(d, qs)}
                                   for g, qs in groups.items()}
# self-check: the 'all' column must reproduce the frozen whole-test numbers
for lab, want in [("aiteam (no rerank, 512)", 0.832), ("aiteam MaxP + aiteamrr MaxP (0.887)", 0.887), ("RQ2 + RQ3", 0.854)]:
    assert abs(out["metrics"][lab]["all"]["ndcg@10"] - want) < 0.0015, (lab, out["metrics"][lab]["all"])
print(json.dumps(out, indent=1, ensure_ascii=False))
