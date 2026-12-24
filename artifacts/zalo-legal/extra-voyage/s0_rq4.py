"""Supplementary (post-freeze, 24/12): RQ5's S0 on the six RQ4 sets, quality and hardware, no training. Frozen files are not touched.
  S0  multilingual-e5-base MaxP + mMiniLM (not tuned) MaxP      D  RQ2 s42 MaxP + RQ3 s42 MaxP
D runs again beside S0 because RQ5's main comparison is D - S0, and as a control: it must reproduce the frozen nDCG@10.
S0r and G are the same embeddings without reranker. Top 30 (LegalBench-RAG mini: 500-character chunks, top 100), pinned revisions of RQ1/RQ5.
Sets: Zalo test, ALQAC 2025, CSConDa, EduCoQA, ViHealthQA, LegalBench-RAG mini, built by the data part of hybrid_rrf.py.
Quality: nDCG@10, full_evidence@5, hit@1, recall@30 (LegalBench: nDCG@10). D - S0: paired bootstrap by cluster (questions sharing a
gold unit). Hardware: ms per question (3 warm-up + 100 questions, batch 1, Zalo on dev), corpus encoding time and memory, index size.
Kaggle: GPU T4 x1, Internet on, Add Input > Notebook > anquocc/crossdomain-data-prep and ltrngnhn/zalo-rq3-test, no secret.
s0-rq4.json is saved after every step."""
import gc, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SRC = (HERE / "hybrid_rrf.py").read_text(encoding="utf-8")
between = lambda a, b: SRC[SRC.index(a): SRC.index(b)]
exec(between("import csv, glob", "# BM25 and RRF of RQ1 on"))  # same data, labels and helpers as hybrid_rrf.py
exec(between('res = {"gpu"', 'm = SentenceTransformer("AITeamVN'))  # res, save, stats, quality
from huggingface_hub import snapshot_download

save = lambda: (work / "s0-rq4.json").write_text(json.dumps(res, indent=1))
res.update({"torch": torch.__version__, "d_minus_s0": {}, "control": {}})
# D of the frozen runs: RQ4 = mean of 3 seeds (one seed is within about 0.01), LegalBench = seed 42
FROZEN_D = {"zalo": 0.854, "alqac2025": 0.925, "educoqa": 0.395, "vihealthqa": 0.499, "csconda": 0.291, "legalbench": 0.0973}
rq3 = sorted(glob.glob("/kaggle/input/**/7_distill-seed42/best/model.safetensors", recursive=True))
assert rq3, "Thieu model RQ3: Add Input > Notebook > ltrngnhn/zalo-rq3-test"
EMB = {"S0": ("intfloat/multilingual-e5-base", "d128750597153bb5987e10b1c3493a34e5a4502a"),
       "D": (f"{snapshot_download('EroEroz/zalo-legal-e5small-distill', allow_patterns=['s42/*'])}/s42", None)}
RERANK, NORERANK = {"S0": "mminilm", "D": str(Path(rq3[0]).parent)}, {"S0": "S0r", "D": "G"}

def windows(tok, texts):  # same cut as rq2_pool in crossdomain_2x2_3seed.py
    size, wins, owner = 510 - len(tok("passage: ", add_special_tokens=False)["input_ids"]), [], []
    for i, t in enumerate(texts):
        x = tok(t, add_special_tokens=False)["input_ids"]
        starts = [0] if len(x) <= size else list(range(0, len(x) - size, STRIDE)) + [len(x) - size]
        wins += [t] if len(starts) == 1 else [tok.decode(x[s: s + size]) for s in starts]; owner += [i] * len(starts)
    return wins, owner

def per_question(d, rows):
    if "gold" not in d: return {q: v["ndcg@10"] for q, v in S.score({q: {"ranked": r} for q, r in rows.items()}, d, list(rows)).items()}
    dcg = lambda hits: sum(1 / math.log2(i + 2) for i, h in enumerate(hits) if h)
    return {q: dcg([x in d["gold"][q] for x in r[:10]]) / dcg([1] * min(10, len(d["gold"][q]))) if d["gold"][q] else 0.0 for q, r in rows.items()}

def paired(d, a, b, n=10000):
    """Mean of a - b and CI95 by cluster (questions linked by a shared gold unit); LegalBench keeps its 4 subsets equally weighted."""
    gold, qs = d.get("gold") or d["qrels"], list(a); parent, first = {q: q for q in qs}, {}
    def root(q):
        while parent[q] != q: q = parent[q]
        return q
    for q in qs:
        for g in gold[q]: parent[root(q)] = root(first.setdefault(g, q))
    rng, parts = np.random.default_rng(42), defaultdict(lambda: defaultdict(list))
    for q in qs: parts[d["subset"][q] if "subset" in d else ""][root(q)].append(a[q] - b[q])
    boot, mean = np.zeros(n), 0.0
    for groups in parts.values():
        tot, cnt = np.array([sum(v) for v in groups.values()]), np.array([len(v) for v in groups.values()])
        idx = rng.integers(len(tot), size=(n, len(tot))); boot += tot[idx].sum(1) / cnt[idx].sum(1) / len(parts); mean += tot.sum() / cnt.sum() / len(parts)
    diff = [a[q] - b[q] for q in qs]
    return {"mean": float(mean), "ci95_cluster": [float(x) for x in np.percentile(boot, [2.5, 97.5])], "clusters": sum(map(len, parts.values())),
            "questions": len(qs), "better_worse_equal": [sum(x > 1e-9 for x in diff), sum(x < -1e-9 for x in diff), sum(abs(x) <= 1e-9 for x in diff)]}

def one_set(name, d, timing):
    ids, texts, K = [x["_id"] for x in d["docs"]], [x["text"] for x in d["docs"]], 100 if name == "legalbench" else 30
    print("==", name, len(ids), "units,", len(d["queries"]), "questions", flush=True)
    text, per = dict(zip(ids, texts)), {}
    for cfg, (path, rev) in EMB.items():
        m = SentenceTransformer(path, device="cuda", **({"revision": rev} if rev else {})).half(); m.max_seq_length = 512
        enc = lambda xs: m.encode(xs, batch_size=64, normalize_embeddings=True, convert_to_tensor=True, show_progress_bar=False)
        wins, owner = windows(m.tokenizer, texts)
        gc.collect(); torch.cuda.empty_cache(); torch.cuda.synchronize(); torch.cuda.reset_peak_memory_stats(); t0 = perf_counter()
        wv = enc(["passage: " + w for w in wins]).half(); torch.cuda.synchronize()
        res["index"].setdefault(name, {})[cfg] = {"units": len(ids), "windows": len(wins), "dim": int(wv.shape[1]), "corpus_encode_s": round(perf_counter() - t0, 1),
            "peak_gpu_mb_encode": round(torch.cuda.max_memory_allocated() / 2**20), "index_fp16_mb": round(wv.numel() * 2 / 2**20, 1)}
        print(cfg, res["index"][name][cfg], flush=True); save()
        owner = torch.tensor(owner, device=wv.device)
        dense = lambda qv: torch.full((len(ids),), -2.0, device=wv.device).scatter_reduce_(0, owner, (wv @ qv.to(wv.dtype)).float(), "amax")
        first = {q["query_id"]: [ids[j] for j in torch.argsort(-dense(qv), stable=True)[:100].tolist()]
                 for q, qv in zip(d["queries"], enc(["query: " + q["text"] for q in d["queries"]]))}
        quality(name, NORERANK[cfg], d, first)

        ce, out = R.load_ce(RERANK[cfg], "cuda"), {}
        for q in d["queries"]:
            r = first[q["query_id"]]; best, _ = R.score_question(ce, q["text"], [text[x] for x in r[:K]], 512, True)
            out[q["query_id"]] = [r[j] for j in sorted(range(len(best)), key=lambda j: (-best[j], j))] + r[K:]
        quality(name, cfg, d, out); per[cfg] = per_question(d, out)

        for tag, rerank in ((NORERANK[cfg], False), (cfg, True)):  # question -> top K -> (rerank MaxP) -> top 5, one at a time
            tot, pairs = [], []
            for i, q in enumerate(timing[: N + WARM]):
                torch.cuda.synchronize(); t0 = perf_counter(); npair = 0
                cand = torch.topk(dense(enc(["query: " + q])[0]), min(K, len(ids))).indices.cpu().tolist()
                if rerank: best, npair = R.score_question(ce, q, [texts[j] for j in cand], 512, True); cand = [cand[j] for j in sorted(range(len(cand)), key=lambda j: -best[j])]
                if i >= WARM: tot.append((perf_counter() - t0) * 1e3); pairs.append(npair)
            res["latency"].setdefault(name, {})[tag] = {**stats(tot), "pairs_per_question": round(statistics.fmean(pairs), 1)}
            print(name, tag, res["latency"][name][tag], flush=True)
        save(); m = ce = wv = owner = None
    res["d_minus_s0"][name] = paired(d, per["D"], per["S0"]); got = res["quality"][name]["D"]["ndcg@10"]
    assert abs(res["d_minus_s0"][name]["mean"] - (got - res["quality"][name]["S0"]["ndcg@10"])) < 1e-6
    res["control"][name] = {"D": got, "frozen": FROZEN_D[name], "ok": abs(got - FROZEN_D[name]) < 0.015}
    print("D - S0", name, res["d_minus_s0"][name], "\nCONTROL", name, res["control"][name], flush=True); save()

own = lambda d: [q["text"] for q in d["queries"]]
JOBS = {"educoqa": lambda: multigold("educoqa", "EduCoQA"), "csconda": lambda: multigold("csconda", "CSConDa"), "alqac2025": lambda: S.load(prep["alqac2025"]),
        "vihealthqa": lambda: S.load(prep["vihealthqa"]), "legalbench": legalbench, "zalo": lambda: S.load(Path("/tmp/zalo-test"))}
for name, make in JOBS.items():  # the smallest set first; one failed set does not stop the others
    try: d = make(); one_set(name, d, own(S.load(Path("/tmp/zalo-dev"))) if name == "zalo" else own(d))
    except Exception as e: res["errors"][name] = repr(e); traceback.print_exc(); save()
    gc.collect(); torch.cuda.empty_cache()

print("\n| Bộ | Cấu hình | nDCG@10 | FE@5 | hit@1 | recall@30 | ms | p95 |\n|---|---|---:|---:|---:|---:|---:|---:|")
for name, c in res["quality"].items():
    for cfg, x in c.items():
        t = res["latency"].get(name, {}).get(cfg, {}); print(f"| {name} | {cfg} | " + " | ".join(f"{x[k]:.4f}" if k in x else "–" for k in ("ndcg@10", "full_evidence@5", "hit@1", "recall@30")) + f" | {t.get('median_ms', '–')} | {t.get('p95_ms', '–')} |")
print("\n| Bộ | D − S0 nDCG@10 | CI95 theo cụm | câu D hơn / kém / bằng |\n|---|---:|---|---|")
for name, x in res["d_minus_s0"].items(): print(f"| {name} | {x['mean']:+.4f} | [{x['ci95_cluster'][0]:+.4f}; {x['ci95_cluster'][1]:+.4f}] | {' / '.join(map(str, x['better_worse_equal']))} |")
print("JSON", json.dumps(res)); print("LOI:" if res["errors"] else "Xong, khong co loi.", res["errors"] or "")
