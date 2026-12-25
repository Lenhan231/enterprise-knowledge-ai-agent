"""Supplementary (post-freeze, 25/12): every score and paired test still missing from the report's RQ2 (transfer away from Zalo). No training.
  1. E = RQ2 MaxP + aiteamrr MaxP, 3 seeds: ViRE, ALQAC 2023/2024/2025, EduCoQA, ViHealthQA; LegalBench again with C and D, because its
     rankings were not kept (CSConDa units fit 512 tokens: already done)
  2. K, L (BM25 fusion) on ViRE                      3. S0 on ViRE, ALQAC 2023, ALQAC 2024
  4. H, I, J (aiteam 1,024 / 2,048 tokens) off Zalo   5. original E5-small on every set, multi-gold labels, LegalBench included
  6. paired tests with cluster CI95 on saved rankings: E, C, D, L, Voyage against B; K - F; D (3 seeds) - S0; G - original E5-small
  7. ms per question of A and E (B as control) on ALQAC 2025, EduCoQA, ViHealthQA, CSConDa (latency_rq4.py), alone on the machine at the end
Saved rankings must give the report's numbers first (CONTROL lines). One failed step does not stop the others; everything is saved after each.
Kaggle: GPU T4 x2, Internet on, no secret, Add Input > Notebook (all anquocc/): crossdomain-data-prep, crossdomain-eval-2x2, rq4-fix,
zalo-rq2rq3-test, maxp-benchmark, notebookcab0dab9db (hybrid), s0-benchmark, ti-ng-vi-t-voyage-tr-n-c-c-b-rq4, legalbench-rag-ti-ng-anh,
notebook3d6b8fafbb (Voyage on Zalo); and ltrngnhn/zalo-rq3-test. Output: rq2-missing.json + the new rankings."""
import glob, os, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from queue import Queue
from time import sleep

INPUT = "/kaggle/input"
KERNELS = ["crossdomain-data-prep", "crossdomain-eval-2x2", "rq4-fix", "zalo-rq2rq3-test", "maxp-benchmark", "notebookcab0dab9db", "s0-benchmark",
           "ti-ng-vi-t-voyage-tr-n-c-c-b-rq4", "legalbench-rag-ti-ng-anh", "notebook3d6b8fafbb", "zalo-rq3-test"]
lost = [k for k in KERNELS if not glob.glob(f"{INPUT}/**/{k}", recursive=True)]
assert set(lost) <= {"notebook3d6b8fafbb"}, f"Add Input > Notebook, con thieu: {lost}"  # that one only feeds Voyage - B on Zalo
if not Path("/tmp/src").exists():
    subprocess.run(["git", "clone", "-q", "--depth", "1", "-b", "dataset/trunglam-eval", "https://github.com/Lenhan231/enterprise-knowledge-ai-agent.git", "/tmp/src"], check=True)
X = Path("/tmp/src/artifacts/zalo-legal/extra-voyage")
HY, S0 = (X / "hybrid_rrf.py").read_text(encoding="utf-8"), (X / "s0_rq4.py").read_text(encoding="utf-8")
cut = lambda src, a, b: src[src.index(a): src.index(b)]
exec(cut(HY, "import csv, glob", "ce = None\ndef one_set"))   # data, labels, BM25, RRF, the aiteam model m, enc, windows, S (scorer), res
exec(cut(S0, "def per_question", "def one_set"))               # per_question, paired (cluster bootstrap)
import gc, pickle
SEEDS = (42, 43, 44)
res.update({"commit": subprocess.run(["git", "-C", "/tmp/src", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip(), "control": {}, "diff": {}, "latency_rq4": None})
save = lambda: (work / "rq2-missing.json").write_text(json.dumps(res, indent=1))
def step(name, f):
    try: return f()
    except Exception as e: res["errors"][name] = repr(e); traceback.print_exc(); save()

DIR = {"vire": "alqac"}; folder = lambda n: DIR.get(n, n)  # kernel folder "alqac" = the ViRE subset
D = {"vire": multigold("alqac", "ALQAC"), "educoqa": multigold("educoqa", "EduCoQA"), "csconda": multigold("csconda", "CSConDa"),
     **{n: S.load(prep[n]) for n in ("alqac2023", "alqac2024", "alqac2025", "vihealthqa")}, "zalo": S.load(Path("/tmp/zalo-test")), "legalbench": legalbench()}
NEW = [n for n in D if n not in ("zalo", "csconda", "legalbench")]  # sets with units longer than 512 tokens
def saved(kernel, name):
    hits = sorted(glob.glob(f"{INPUT}/**/{kernel}/**/{glob.escape(name)}.jsonl", recursive=True)); assert hits, f"{kernel}: {name}"
    return Path(hits[0])
def rows(f, d):  # question -> ranking, only the questions kept in d
    r = {x["query_id"]: x["ranked"] for x in map(json.loads, Path(f).read_text(encoding="utf-8").splitlines()) if "ranked" in x}
    return {q["query_id"]: r[q["query_id"]] for q in d["queries"]}
PER = defaultdict(dict)  # set -> config -> question -> nDCG@10, seeds averaged
def add(n, cfg, rankings):
    d, k = D[n], len(rankings); per = [per_question(d, r) for r in rankings]
    PER[n][cfg] = {q: statistics.fmean(p[q] for p in per) for q in per[0]}
    if "gold" in d:
        by = defaultdict(list); [by[d["subset"][q]].append(v) for q, v in PER[n][cfg].items()]; out = {"ndcg@10": statistics.fmean(map(statistics.fmean, by.values()))}
    else:
        sc = [list(S.score({q: {"ranked": x} for q, x in r.items()}, d, list(r)).values()) for r in rankings]
        out = {m_: float(np.mean([[x[m_] for x in s] for s in sc])) for m_ in ("ndcg@10", "full_evidence@5", "hit@1", "recall@30")}
    res["quality"].setdefault(n, {})[cfg] = {**out, "seeds": k}; print(n, cfg, {a: round(b, 4) for a, b in out.items()}, flush=True); save()

# saved rankings -> must give Table 6.27 ----------------------------------------------------------------------------------
REPORT = {"zalo": "0.887 0.857 0.854 0.854 0.852 0.787 0.885 0.889", "vire": "0.974 0.976 0.959 0.978 0.967 0.953 - 0.991", "alqac2023": "0.940 0.948 0.920 0.944 0.930 0.877 - 0.969",
          "alqac2024": "0.934 0.921 0.915 0.917 0.925 0.866 - 0.966", "alqac2025": "0.934 0.927 0.900 0.925 0.924 0.858 - 0.963", "educoqa": "0.344 0.390 0.329 0.395 0.339 0.379 - 0.406",
          "vihealthqa": "0.510 0.510 0.513 0.499 0.510 0.475 - 0.675", "csconda": "0.352 0.338 0.280 0.291 0.352 0.221 0.306 0.488", "legalbench": "0.188 - 0.185 0.097 - 0.139 - 0.345"}
def load_saved(n):
    d = D[n]; two, fix, vi = ("zalo-rq2rq3-test", "rq4-fix", "notebook3d6b8fafbb") if n == "zalo" else ("crossdomain-eval-2x2", "rq4-fix", "ti-ng-vi-t-voyage-tr-n-c-c-b-rq4")
    p = "zalo-test/" if n == "zalo" else f"{folder(n)}/"; get = lambda k, *fs: [rows(saved(k, f), d) for f in fs]
    if n == "legalbench":
        add(n, "B", get("notebookcab0dab9db", "B_dense+aiteamrr-legalbench")); add(n, "F", get("notebookcab0dab9db", "F_dense-legalbench"))
        add(n, "D", get("s0-benchmark", "D-legalbench")); add(n, "G", get("s0-benchmark", "G-legalbench"))
        z = np.load(glob.glob(f"{INPUT}/**/legalbench-rag-ti-ng-anh/**/voyage-emb.npz", recursive=True)[0]); rr = pickle.loads(Path(glob.glob(f"{INPUT}/**/legalbench-rag-ti-ng-anh/**/voyage-rerank.pkl", recursive=True)[0]).read_bytes())
        top = [np.argsort(-(z["c"] @ v), kind="stable")[:100].tolist() for v in z["q"]]
        add(n, "Voyage", [{q["query_id"]: [f"{j:07d}" for j in sorted(t, key=lambda j: -rr[i][j])] for i, (q, t) in enumerate(zip(d["queries"], top))}])
    else:
        add(n, "A", get(two, p + "aiteam+aiteamrr-512")); add(n, "B", get(fix, p + "aiteammaxp+aiteamrr-maxp")); add(n, "F", get(fix, p + "aiteammaxp-norerank"))
        add(n, "C", get(fix, *[f"{p}aiteammaxp+rq3-s{s}-maxp" for s in SEEDS])); add(n, "D", get(two, *[f"{p}rq2-s{s}+rq3-s{s}-maxp" for s in SEEDS]))
        add(n, "G", get(two, *[f"{p}rq2-s{s}-norerank" for s in SEEDS]))
        if n == "zalo": add(n, "E", get("maxp-benchmark", *[f"rq2-s{s}+aiteamrr-maxp" for s in SEEDS]))
        if n == "csconda": add(n, "E", get(two, *[f"{p}rq2-s{s}+aiteamrr-512" for s in SEEDS]))
        add(n, "Voyage", get(vi, "voyage+rerank-3" if n == "zalo" else p + "voyage+rerank-3"))
def load_later(n):
    if n != "vire": add(n, "K", [rows(saved("notebookcab0dab9db", f"K_hybrid-{n}"), D[n])]); add(n, "L", [rows(saved("notebookcab0dab9db", f"L_hybrid+aiteamrr-{n}"), D[n])])
    if n not in ("vire", "alqac2023", "alqac2024"): add(n, "S0", [rows(saved("s0-benchmark", f"S0-{n}"), D[n])]); add(n, "S0r", [rows(saved("s0-benchmark", f"S0r-{n}"), D[n])])
for n in D: step(f"saved/{n}", lambda: load_saved(n)); step(f"saved-later/{n}", lambda: load_later(n))
for n, line in REPORT.items():
    for cfg, x in zip("B C F D A G E Voyage".split(), line.split()):
        if x != "-" and cfg in res["quality"].get(n, {}):
            got = res["quality"][n][cfg]["ndcg@10"]; ok = abs(got - float(x)) < 0.002; res["control"][f"{n}/{cfg}"] = {"got": got, "report": float(x), "ok": ok}
            if not ok: print("CONTROL MISMATCH", n, cfg, got, x, flush=True)
print("CONTROL", sum(c["ok"] for c in res["control"].values()), "/", len(res["control"]), "khop", flush=True); save()

# candidate pools -------------------------------------------------------------------------------------------------------
JOBS = []  # (set, config, model, pool file, output file)
raw = lambda n: S.load(prep[folder(n)])  # original questions, as in the saved pools
def write(name, r): f = work / f"{name}.jsonl"; f.write_text("".join(json.dumps({"query_id": q, "ranked": x[:100]}) + "\n" for q, x in r.items()), encoding="utf-8"); return f
def rank(ids, qs, wv, owner, qv):
    o = torch.tensor(owner, device=wv.device); out = {}
    for q, v in zip(qs, qv):
        s = torch.full((len(ids),), -2.0, device=wv.device).scatter_reduce_(0, o, (wv @ v.to(wv.dtype)).float(), "amax"); out[q["query_id"]] = [ids[j] for j in torch.argsort(-s, stable=True)[:100].tolist()]
    return out
def parts(n):
    d = D[n] if n in ("zalo", "legalbench") else raw(n); return d, [x["_id"] for x in d["docs"]], [x["text"] for x in d["docs"]], [q["text"] for q in d["queries"]]
def pool(n, cfg, r, reranked=None, model=None):
    f = write(f"{cfg}-{n}", r); add(n, cfg, [rows(f, D[n])])
    if reranked: JOBS.append((n, reranked, model, f, work / f"{reranked}-{n}.jsonl"))

for n in NEW:
    for s in SEEDS: step(f"E/{n}", lambda: JOBS.append((n, f"E-s{s}", "aiteamrr", saved("crossdomain-eval-2x2", f"{folder(n)}/rq2-s{s}-norerank"), work / f"E-s{s}-{n}.jsonl")))
def vire_bm25():
    d, ids, texts, qt = parts("vire"); lx = Lexical(ids, texts); wins, owner = windows(texts); wv, o = enc(wins), torch.tensor(owner, device="cuda"); out = {}
    for q, v in zip(d["queries"], enc(qt)):
        s = torch.full((len(ids),), -2.0, device=wv.device).scatter_reduce_(0, o, (wv @ v).float(), "amax").cpu().numpy().astype(np.float64); out[q["query_id"]] = [ids[j] for j in lx.rrf(s, q["text"])[:100]]
    pool("vire", "K", out, "L", "aiteamrr")
step("K/vire", vire_bm25)
def longer(n):
    d, ids, texts, qt = parts(n)
    for cfg, size, bs in (("H", 1024, 16), ("I", 2048, 8)):
        m.max_seq_length = size; r = rank(ids, d["queries"], enc(texts, bs), range(len(ids)), enc(qt))
        pool(n, cfg, r, *(("J", "aiteamrr") if cfg == "I" else ()))
        torch.cuda.empty_cache()
for n in NEW: step(f"HIJ/{n}", lambda: longer(n))
m = None; gc.collect(); torch.cuda.empty_cache()

def e5(path, rev, sets, cfg, reranked=None, model=None):
    e = SentenceTransformer(path, revision=rev, device="cuda").half(); e.max_seq_length = 512; size = 510 - len(e.tokenizer("passage: ", add_special_tokens=False)["input_ids"])
    ev = lambda xs: e.encode(xs, batch_size=64, normalize_embeddings=True, convert_to_tensor=True, show_progress_bar=False)
    for n in sets:
        d, ids, texts, qt = parts(n); wins, owner = [], []
        for i, t in enumerate(texts):  # same cut as rq2_pool in crossdomain_2x2_3seed.py
            x = e.tokenizer(t, add_special_tokens=False)["input_ids"]; starts = [0] if len(x) <= size else list(range(0, len(x) - size, STRIDE)) + [len(x) - size]
            wins += [t] if len(starts) == 1 else [e.tokenizer.decode(x[s: s + size]) for s in starts]; owner += [i] * len(starts)
        pool(n, cfg, rank(ids, d["queries"], ev(["passage: " + w for w in wins]), owner, ev(["query: " + q for q in qt])), reranked, model)
step("S0", lambda: e5("intfloat/multilingual-e5-base", "d128750597153bb5987e10b1c3493a34e5a4502a", ["vire", "alqac2023", "alqac2024"], "S0r", "S0", "mminilm"))
step("E5-small", lambda: e5("intfloat/multilingual-e5-small", "614241f622f53c4eeff9890bdc4f31cfecc418b3", list(D), "e5small"))
gc.collect(); torch.cuda.empty_cache()

# rerankers: rq3/rerank.py --maxp, one job per GPU ----------------------------------------------------------------------
gpus = Queue(); [gpus.put(i) for i in range(max(1, torch.cuda.device_count()))]
def rerank_job(j):
    n, cfg, model, src, out = j; g = gpus.get(); t0 = perf_counter()
    cmd = [sys.executable, str(Z / "rq3/rerank.py"), "--model", model, "--pools-file", str(src), "--dataset-root", str(prep[folder(n)]), "--out", str(out), "--device", "cuda", "--maxp"]
    env = {**os.environ, "CUDA_VISIBLE_DEVICES": str(g)}
    try:
        if subprocess.run(cmd, env=env).returncode: sleep(60); subprocess.run(cmd, check=True, env=env)  # one retry: Hugging Face answers 429 at times
        print("rerank", n, cfg, round(perf_counter() - t0), "s", flush=True)
    except Exception as e: res["errors"][f"rerank/{n}/{cfg}"] = repr(e)
    finally: gpus.put(g)
with ThreadPoolExecutor(gpus.qsize()) as ex: list(ex.map(rerank_job, JOBS))
for n in D:
    done = {cfg: out for m_, cfg, _, _, out in JOBS if m_ == n and out.exists()}
    if all(f"E-s{s}" in done for s in SEEDS): step(f"score/E/{n}", lambda: add(n, "E", [rows(done[f"E-s{s}"], D[n]) for s in SEEDS]))
    for cfg in ("L", "J", "S0"):
        if cfg in done: step(f"score/{cfg}/{n}", lambda: add(n, cfg, [rows(done[cfg], D[n])]))

# LegalBench: E, C, D with 3 seeds, top 100 as in legalbench_rag.py (its rankings were not kept) ---------------------------
def legalbench_cells():
    from huggingface_hub import snapshot_download
    n, d = "legalbench", D["legalbench"]; text, qtext = {x["_id"]: x["text"] for x in d["docs"]}, {q["query_id"]: q["text"] for q in d["queries"]}
    root = snapshot_download("EroEroz/zalo-legal-e5small-distill", allow_patterns=[f"s{s}/*" for s in SEEDS]); g = {}
    for s in SEEDS: e5(f"{root}/s{s}", None, [n], f"G-s{s}"); g[s] = rows(work / f"G-s{s}-{n}.jsonl", d)
    aiteam = rows(saved("notebookcab0dab9db", "F_dense-legalbench"), d)
    def rr(ce, r, cfg):
        out = {}
        for q, c in r.items(): best, _ = R.score_question(ce, qtext[q], [text[x] for x in c], 512, True); out[q] = [c[j] for j in sorted(range(len(c)), key=lambda j: (-best[j], j))]
        write(f"{cfg}-{n}", out); return out
    ce = R.load_ce("aiteamrr", "cuda"); add(n, "E", [rr(ce, g[s], f"E-s{s}") for s in SEEDS]); del ce
    c, dd = [], []
    for s in SEEDS:
        ce = R.load_ce(str(Path(sorted(glob.glob(f"{INPUT}/**/7_distill-seed{s}/best/model.safetensors", recursive=True))[0]).parent), "cuda")
        c.append(rr(ce, aiteam, f"C-s{s}")); dd.append(rr(ce, g[s], f"D-s{s}")); del ce
    add(n, "C", c); add(n, "D", dd); add(n, "G", list(g.values()))
step("legalbench C D E", legalbench_cells); gc.collect(); torch.cuda.empty_cache()

# paired tests ----------------------------------------------------------------------------------------------------------
PAIRS = [("E", "B"), ("E", "C"), ("E", "D"), ("E", "A"), ("C", "B"), ("D", "B"), ("D", "A"), ("K", "F"), ("L", "B"), ("J", "B"), ("I", "F"), ("H", "F"), ("D", "S0"), ("S0", "S0r"), ("G", "e5small"), ("Voyage", "B"), ("Voyage", "L")]
for n in D:
    p = PER[n]
    for a, b in PAIRS:
        if a in p and b in p: step(f"diff/{n}/{a}-{b}", lambda: res["diff"].setdefault(n, {}).update({f"{a} - {b}": paired(D[n], p[a], p[b])}))
    if all(c in p for c in "BCDE"): step(f"I/{n}", lambda: res["diff"][n].update({"interaction D - E - C + B": paired(D[n], {q: p["D"][q] - p["E"][q] for q in p["D"]}, {q: p["C"][q] - p["B"][q] for q in p["D"]})}))
save()

# latency of A and E, nothing else running ------------------------------------------------------------------------------
def latency():
    src = (X / "latency_rq4.py").read_text(encoding="utf-8")
    for a, b in ((cut(src, 'CONFIGS = {"B"', "\n\ndef build_index"), 'CONFIGS = {"B": ("aiteam", "aiteamrr", True), "A": ("aiteam", "aiteamrr", False), "E": ("rq2", "aiteamrr", True)}'),
                 ('SKIP = {"alqac2024"}', 'SKIP = {"alqac2024", "alqac2023", "alqac"}'), ('repo = Path("/tmp/src")', 'repo = Path("/tmp/src-latency")'), ('"latency-rq4.json"', '"latency-a-e.json"')):
        assert src.count(a) == 1, a; src = src.replace(a, b)
    Path("/tmp/latency_a_e.py").write_text(src, encoding="utf-8")
    subprocess.run([sys.executable, "/tmp/latency_a_e.py"], check=True, env={**os.environ, "CUDA_VISIBLE_DEVICES": "0"}); res["latency_rq4"] = json.loads((work / "latency-a-e.json").read_text()); save()
step("latency", latency)

print("\n| Bộ | " + " | ".join(c := "A B C D E F G H I J K L S0r S0 e5small Voyage".split()) + " |\n|---|" + "---:|" * len(c))
for n, q in res["quality"].items(): print(f"| {n} | " + " | ".join(f"{q[x]['ndcg@10']:.3f}" if x in q else "–" for x in c) + " |")
print("\n| Bộ | So sánh | Δ nDCG@10 | CI95 theo cụm |\n|---|---|---:|---|")
for n, x in res["diff"].items():
    for k, v in x.items(): print(f"| {n} | {k} | {v['mean']:+.4f} | [{v['ci95_cluster'][0]:+.4f}; {v['ci95_cluster'][1]:+.4f}] |")
print("LOI:" if res["errors"] else "Xong, khong co loi.", res["errors"] or "")
