"""RQ4 audit (2026-12-16, after the 3-seed runs; no training, no new reranking).
Re-scores the saved rankings of anquocc/crossdomain-eval-2x2 (v3) and anquocc/zalo-rq2rq3-test (v1) for the
comparisons the RQ4 plan fixed but the runs did not print, and adds one post-hoc control:
  1. Planned family per dataset: both (RQ2 s + RQ3 s) vs (a) aiteam + aiteamrr, (b) RQ2 s + aiteamrr, (c) aiteam + RQ3 s;
     paired bootstrap CI95 (same resamples as score.py) + sign-flip p; Holm over the 9 tests (3 comparisons x 3 seeds).
  2. Equivalence (TOST +-0.03, CI90) of RQ3 vs aiteamrr on the aiteam pool, per seed.
  3. Transfer: unpaired bootstrap of (gain on set X) - (gain on Zalo) for three gains.
  4. Zalo cell with --collapse-duplicates.
  5. Post-hoc control: e5-small as published (no fine-tune), MaxP 512, on the 7 sets and Zalo (dense only)."""
import glob, json, subprocess, sys
from pathlib import Path
import numpy as np

repo = Path("/tmp/src")
subprocess.run(["git", "clone", "-q", "--depth", "1", "-b", "dataset/trunglam-eval",
                "https://github.com/Lenhan231/enterprise-knowledge-ai-agent.git", str(repo)], check=True)
print("commit", subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip())
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pyvi==0.1.1", "pytrec-eval-terrier"], check=True)
Z = repo / "artifacts/zalo-legal"
subprocess.run([sys.executable, str(repo / "artifacts/trunglam/rq1/tools/zalo.py"), "/tmp/zalo-test"], check=True)
sys.path.insert(0, str(Z / "eval"))
import score as S  # noqa: E402

SEEDS = (42, 43, 44)
first = lambda pat: (sorted(glob.glob(pat, recursive=True)) or [None])[0]
roots = {Path(p).parent.name: Path(p).parent for p in glob.glob("/kaggle/input/**/legal-crossdomain-eval/*/corpus.jsonl", recursive=True)}
roots["zalo-test"] = Path("/tmp/zalo-test")
runs_dir = {}
for name in roots:
    sub = "zalo-rq2rq3-test" if name == "zalo-test" else "crossdomain-eval-2x2"
    d = first(f"/kaggle/input/**/{sub}/{name}/aiteam-norerank.jsonl")
    assert d, f"no runs for {name}"
    runs_dir[name] = Path(d).parent
print("sets", {k: str(v) for k, v in runs_dir.items()})

load_rows = lambda p: {r["query_id"]: r for r in (json.loads(l) for l in Path(p).read_text(encoding="utf-8").splitlines() if l)}
DATA, PERQ = {}, {}
def ndcg(name, run):
    key = (name, run)
    if key not in PERQ:
        data = DATA.setdefault(name, S.load(roots[name])); qids = [q["query_id"] for q in data["queries"]]
        pq = S.score(load_rows(runs_dir[name] / f"{run}.jsonl"), data, qids)
        PERQ[key] = np.array([pq[q]["ndcg@10"] for q in qids])
    return PERQ[key]

def paired(name, a, b):
    d = ndcg(name, a) - ndcg(name, b); n = len(d)
    idx = np.random.default_rng(S.Z.SEED).integers(n, size=(S.Z.BOOTSTRAP_RESAMPLES, n))
    m = d[idx].mean(axis=1)
    flips = np.random.default_rng(S.Z.SEED).choice([-1.0, 1.0], size=(10000, n))
    return {"mean": float(d.mean()), "ci95": [float(x) for x in np.percentile(m, [2.5, 97.5])],
            "ci90": [float(x) for x in np.percentile(m, [5, 95])],
            "p": float((np.abs((flips * d).mean(axis=1)) >= abs(d.mean()) - 1e-12).mean())}

def holm(ps):
    order = sorted(range(len(ps)), key=lambda i: ps[i]); out = [0.0] * len(ps); run = 0.0
    for r, i in enumerate(order):
        run = max(run, min(1.0, (len(ps) - r) * ps[i])); out[i] = run
    return out

report = {"family": {}, "tost_rq3_vs_aiteamrr": {}, "transfer": {}, "zalo_collapsed": {}, "e5small_base": {}}
for name in roots:
    tests = []
    for s in SEEDS:
        both = f"rq2-s{s}+rq3-s{s}-maxp"
        for tag, ref in (("vs_aiteam+aiteamrr", "aiteam+aiteamrr-512"), ("vs_rq2+aiteamrr", f"rq2-s{s}+aiteamrr-512"),
                         ("vs_aiteam+rq3", f"aiteam+rq3-s{s}-maxp")):
            tests.append((s, tag, paired(name, both, ref)))
        report["tost_rq3_vs_aiteamrr"][f"{name}/s{s}"] = r = paired(name, f"aiteam+rq3-s{s}-maxp", "aiteam+aiteamrr-512")
        r["equivalent_pm0.03"] = bool(-0.03 < r["ci90"][0] and r["ci90"][1] < 0.03)
    for (s, tag, r), ph in zip(tests, holm([t[2]["p"] for t in tests])):
        r["p_holm"] = ph; report["family"][f"{name}/s{s}/{tag}"] = r
        report["family"][f"{name}/s{s}/vs_aiteam_norerank (descriptive)"] = paired(name, f"rq2-s{s}+rq3-s{s}-maxp", "aiteam-norerank")

def gain(name, s, kind):
    if kind == "both_vs_aiteam+aiteamrr": return ndcg(name, f"rq2-s{s}+rq3-s{s}-maxp") - ndcg(name, "aiteam+aiteamrr-512")
    if kind == "rq2_vs_aiteam_norerank": return ndcg(name, f"rq2-s{s}-norerank") - ndcg(name, "aiteam-norerank")
    return ndcg(name, f"aiteam+rq3-s{s}-maxp") - ndcg(name, "aiteam+aiteamrr-512")
rng = np.random.default_rng(S.Z.SEED)
for kind in ("both_vs_aiteam+aiteamrr", "rq2_vs_aiteam_norerank", "rq3_vs_aiteamrr"):
    for name in roots:
        if name == "zalo-test": continue
        for s in SEEDS:
            gx, gz = gain(name, s, kind), gain("zalo-test", s, kind)
            bx = gx[rng.integers(len(gx), size=(S.Z.BOOTSTRAP_RESAMPLES, len(gx)))].mean(axis=1)
            bz = gz[rng.integers(len(gz), size=(S.Z.BOOTSTRAP_RESAMPLES, len(gz)))].mean(axis=1)
            report["transfer"][f"{kind}/{name}/s{s}"] = {"gain_set": float(gx.mean()), "gain_zalo": float(gz.mean()),
                "diff": float(gx.mean() - gz.mean()), "ci95": [float(x) for x in np.percentile(bx - bz, [2.5, 97.5])]}

for run in ["aiteam-norerank", "aiteam+aiteamrr-512"] + [f"aiteam+rq3-s{s}-maxp" for s in SEEDS] + \
           [f"rq2-s{s}-norerank" for s in SEEDS] + [f"rq2-s{s}+rq3-s{s}-maxp" for s in SEEDS]:
    out = json.loads(subprocess.run([sys.executable, str(Z / "eval/score.py"), "--dataset-root", "/tmp/zalo-test",
                                     "--run", str(runs_dir["zalo-test"] / f"{run}.jsonl"), "--collapse-duplicates"],
                                    check=True, capture_output=True, text=True).stdout)["run"]
    report["zalo_collapsed"][run] = {k: out[k] for k in ("ndcg@10", "hit@1", "full_evidence_questions")}

# 5. e5-small as published (same model + revision as RQ2 experiment G a_base), MaxP 512 over passage windows
import torch  # noqa: E402
from huggingface_hub import snapshot_download  # noqa: E402
from sentence_transformers import SentenceTransformer  # noqa: E402
BASE = snapshot_download("intfloat/multilingual-e5-small", revision="614241f622f53c4eeff9890bdc4f31cfecc418b3")
m = SentenceTransformer(BASE, device="cuda"); m.half(); m.max_seq_length = 512; tok = m.tokenizer
size = 512 - 2 - len(tok("passage: ", add_special_tokens=False)["input_ids"])
enc = lambda xs: m.encode(xs, batch_size=64, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False).astype(np.float32)
for name in roots:
    data = DATA.setdefault(name, S.load(roots[name])); docs = data["docs"]; qs = data["queries"]
    wins, owner = [], []
    for i, doc in enumerate(docs):
        ids = tok(doc["text"], add_special_tokens=False)["input_ids"]
        starts = [0] if len(ids) <= size else list(range(0, len(ids) - size, 256)) + [len(ids) - size]
        for s0 in starts:
            wins.append(doc["text"] if len(starts) == 1 else tok.decode(ids[s0: s0 + size])); owner.append(i)
    wv = enc(["passage: " + w for w in wins]); qv = enc(["query: " + q["text"] for q in qs])
    firsts = np.searchsorted(owner, np.arange(len(docs)))
    rows = [{"query_id": q["query_id"], "ranked": [docs[i]["_id"] for i in np.argsort(-np.maximum.reduceat(wv @ v, firsts), kind="stable")[:100]]}
            for q, v in zip(qs, qv)]
    f = Path(f"/kaggle/working/{name}-e5small-base-norerank.jsonl"); f.write_text("".join(json.dumps(r) + "\n" for r in rows))
    runs_dir_base = f.parent
    qids = [q["query_id"] for q in qs]
    PERQ[(name, "e5small-base")] = np.array([v["ndcg@10"] for v in S.score({r["query_id"]: r for r in rows}, data, qids).values()])
    rec = float(np.mean([len(data["qrels"][r["query_id"]] & set(r["ranked"][:30])) / len(data["qrels"][r["query_id"]]) for r in rows]))
    e = {"ndcg@10": float(PERQ[(name, "e5small-base")].mean()), "recall@30": rec}
    for s in SEEDS:
        d = ndcg(name, f"rq2-s{s}-norerank") - PERQ[(name, "e5small-base")]
        idx = np.random.default_rng(S.Z.SEED).integers(len(d), size=(S.Z.BOOTSTRAP_RESAMPLES, len(d)))
        e[f"rq2-s{s}_minus_base"] = {"mean": float(d.mean()), "ci95": [float(x) for x in np.percentile(d[idx].mean(axis=1), [2.5, 97.5])]}
    report["e5small_base"][name] = e
del m; torch.cuda.empty_cache()

Path("/kaggle/working/rq4_audit.json").write_text(json.dumps(report, ensure_ascii=False, indent=1))
f3 = lambda x: f"{x:+.3f}"
print("\n## Family (both = RQ2 s + RQ3 s), nDCG@10 diff [CI95], p Holm (9 tests per set)")
for k, r in report["family"].items():
    print(f"| {k} | {f3(r['mean'])} [{f3(r['ci95'][0])}; {f3(r['ci95'][1])}] | p={r['p']:.4f} | p_holm={r.get('p_holm', float('nan')):.4f} |")
print("\n## TOST RQ3 vs aiteamrr (aiteam pool), CI90")
for k, r in report["tost_rq3_vs_aiteamrr"].items():
    print(f"| {k} | {f3(r['mean'])} CI90 [{f3(r['ci90'][0])}; {f3(r['ci90'][1])}] | equivalent={r['equivalent_pm0.03']} |")
print("\n## Transfer: gain on set - gain on Zalo [CI95, unpaired bootstrap]")
for k, r in report["transfer"].items():
    print(f"| {k} | set {f3(r['gain_set'])} | zalo {f3(r['gain_zalo'])} | diff {f3(r['diff'])} [{f3(r['ci95'][0])}; {f3(r['ci95'][1])}] |")
print("\n## Zalo collapsed duplicates")
for k, r in report["zalo_collapsed"].items(): print(f"| {k} | {r['ndcg@10']:.4f} | hit@1 {r['hit@1']:.4f} | FE@5 {r['full_evidence_questions']} |")
print("\n## e5-small base (post-hoc control)")
for k, e in report["e5small_base"].items():
    print(f"| {k} | ndcg@10 {e['ndcg@10']:.4f} | recall@30 {e['recall@30']:.4f} | " +
          " | ".join(f"s{s}: {f3(e[f'rq2-s{s}_minus_base']['mean'])} [{f3(e[f'rq2-s{s}_minus_base']['ci95'][0])}; {f3(e[f'rq2-s{s}_minus_base']['ci95'][1])}]" for s in SEEDS) + " |")
