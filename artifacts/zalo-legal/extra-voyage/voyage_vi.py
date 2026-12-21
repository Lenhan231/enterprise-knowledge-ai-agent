"""Supplementary (post-freeze): Voyage cells on the RQ4 Vietnamese cross-domain sets. Frozen RQ4 runs (aiteam / RQ2 pools and
their aiteamrr / RQ3 rerankings) are read from kernel anquocc/crossdomain-eval-2x2 and only re-scored; new here:
  voyage-4-large pool (same 512-token windows as RQ2, MaxP) x {none, aiteamrr-512, RQ3 s42/43/44 MaxP, rerank-3}
  rerank-3 on the frozen aiteam and RQ2 s42/43/44 pools.
CSConDa / EduCoQA / ALQAC(ViRE) are scored with the multi-gold qrels of rq4_fix.py (same code). Kernel inputs:
anquocc/crossdomain-data-prep, anquocc/crossdomain-eval-2x2, ltrngnhn/zalo-rq3-test; secret VOYAGE_API_KEY."""
import csv, glob, json, os, pickle, re, shutil, subprocess, sys, unicodedata
from collections import defaultdict
from hashlib import sha1
from pathlib import Path

BRANCH = "claude/project-thread-n0xsal"
TOKEN_LIMIT = int(os.environ.get("VOYAGE_TOKEN_LIMIT", 40_000_000))
EMB, RR = "voyage-4-large", "rerank-3"
work = Path("/kaggle/working"); repo = Path("/tmp/src")
subprocess.run(["git", "clone", "-q", "--depth", "1", "-b", BRANCH, "https://github.com/Lenhan231/enterprise-knowledge-ai-agent.git", str(repo)], check=True)
subprocess.run(["git", "clone", "-q", "--depth", "1", "https://github.com/longstnguyen/ViRE", "/tmp/vire"], check=True)
print("commit", subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], capture_output=True, text=True).stdout)
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pyvi==0.1.1", "pytrec-eval-terrier", "voyageai"], check=True)
Z = repo / "artifacts/zalo-legal"
run = lambda *a: subprocess.run([sys.executable, *map(str, a)], check=True)

import numpy as np, voyageai
from kaggle_secrets import UserSecretsClient
from sentence_transformers import SentenceTransformer
from huggingface_hub import snapshot_download
vo = voyageai.Client(api_key=UserSecretsClient().get_secret("VOYAGE_API_KEY"), max_retries=8)
sys.path.insert(0, str(repo / "artifacts/trunglam/rq1/tools")); sys.path.insert(0, str(repo / "artifacts/trunglam/rq1"))
from data import load

first = lambda pat: (sorted(glob.glob(pat, recursive=True)) or [None])[0]
def find(pattern):
    hits = sorted({str(Path(p).parent) for p in glob.glob(f"/kaggle/input/**/{pattern}/model.safetensors", recursive=True)})
    print(pattern, "->", hits); assert hits, f"no model for {pattern}"; return hits[0]
SEEDS = (42, 43, 44)
RQ3 = {s: find(f"7_distill-seed{s}/best") for s in SEEDS}
tok = SentenceTransformer(f"{snapshot_download('EroEroz/zalo-legal-e5small-distill', allow_patterns=['s42/*'])}/s42", device="cpu").tokenizer
roots = {Path(p).parent.name: Path(p).parent for p in glob.glob("/kaggle/input/**/legal-crossdomain-eval/*/corpus.jsonl", recursive=True)}
frozen = {n: Path(first(f"/kaggle/input/**/crossdomain-eval-2x2/{n}/aiteam-norerank.jsonl")).parent for n in roots}
print("sets", {n: str(p) for n, p in frozen.items()})

# multi-gold qrels, verbatim logic of rq4_fix.py step 1
csv.field_size_limit(10**9)
norm = lambda s: re.sub(r"\s+", " ", unicodedata.normalize("NFC", s)).strip().lower()
hid = lambda s: sha1(norm(s).encode()).hexdigest()[:16]
for name, csvname in (("csconda", "CSConDa"), ("educoqa", "EduCoQA"), ("alqac", "ALQAC")):
    group = defaultdict(set)
    for r in csv.DictReader(open(f"/tmp/vire/data/{csvname}.csv", encoding="utf-8-sig")):
        group[norm(r["question"])].add(f"c{hid(r['context'])}")
    src, dst = roots[name], Path(f"/tmp/fixed/{name}")
    shutil.copytree(src, dst)
    qs = [json.loads(l) for l in (src / "queries.jsonl").read_text(encoding="utf-8").splitlines() if l]
    keep, seen = [], set()
    for q in qs:
        k = norm(q["text"])
        if k in seen: continue
        seen.add(k); g = sorted(group[k]); q["evidence_size"] = 1; keep.append((q, g))
    dump = lambda f, rows: (dst / f).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    dump("queries.jsonl", (q for q, _ in keep))
    dump("evidence_bundles.jsonl", ({"query_id": q["query_id"], "sufficient_evidence_sets": [[d] for d in g]} for q, g in keep))
    (dst / "qrels.tsv").write_text("query_id\tcorpus_id\tscore\n" + "".join(f"{q['query_id']}\t{d}\t1\n" for q, g in keep for d in g), encoding="utf-8")
    roots[name] = dst

score = lambda root, f, ref=None: json.loads(subprocess.run(
    [sys.executable, str(Z / "eval/score.py"), "--dataset-root", str(root), "--run", str(f), *(["--reference", str(ref)] if ref else [])],
    check=True, capture_output=True, text=True).stdout)
rows_of = lambda f: [json.loads(l) for l in Path(f).read_text().splitlines() if l]
results = {}
for name, root in sorted(roots.items()):
    d = load(root); docs, qs = d["docs"], d["queries"]; text = {x["_id"]: x["text"] for x in docs}
    qtext = {q["query_id"]: q["text"] for q in qs}; out = work / name; out.mkdir(exist_ok=True); res = results[name] = {}
    # voyage pool over RQ2's windows, MaxP
    size = 512 - 2 - len(tok("passage: ", add_special_tokens=False)["input_ids"])
    wins, owner = [], []
    for i, doc in enumerate(docs):
        ids = tok(doc["text"], add_special_tokens=False)["input_ids"]
        starts = [0] if len(ids) <= size else list(range(0, len(ids) - size, 256)) + [len(ids) - size]
        for s0 in starts: wins.append(doc["text"] if len(starts) == 1 else tok.decode(ids[s0: s0 + size])); owner.append(i)
    cache = out / "voyage-emb.npz"
    if cache.exists(): z = np.load(cache); wv, qv = z["w"], z["q"]
    else:
        n = sum(vo.count_tokens(wins[i:i + 1000], model=EMB) for i in range(0, len(wins), 1000)) + vo.count_tokens(list(qtext.values()), model=EMB)
        print(name, EMB, f"{n:,} tokens"); assert n <= TOKEN_LIMIT, "token limit"
        emb = lambda xs, kind: np.asarray([e for i in range(0, len(xs), 64) for e in vo.embed(xs[i:i + 64], model=EMB, input_type=kind).embeddings], dtype=np.float32)
        wv, qv = emb(wins, "document"), emb([q["text"] for q in qs], "query"); np.savez(cache, w=wv, q=qv)
    firstw = np.searchsorted(owner, np.arange(len(docs)))
    vpool = out / "voyage-norerank.jsonl"
    vpool.write_text("".join(json.dumps({"query_id": q["query_id"], "ranked": [docs[i]["_id"] for i in np.argsort(-np.maximum.reduceat(wv @ v, firstw), kind="stable")[:100]]}) + "\n"
                             for q, v in zip(qs, qv)), encoding="utf-8")
    keepq = set(qtext)  # multigold sets dropped duplicate questions: filter frozen pools to the kept ones
    pools = {"voyage": vpool}
    for emb_name in ["aiteam"] + [f"rq2-s{s}" for s in SEEDS]:
        f = out / f"{emb_name}-norerank.jsonl"
        f.write_text("".join(json.dumps(r) + "\n" for r in rows_of(frozen[name] / f"{emb_name}-norerank.jsonl") if r["query_id"] in keepq))
        pools[emb_name] = f
    # rerank-3 once per (question, document) over the union of all pools' top 30
    top30 = {e: {r["query_id"]: r["ranked"][:30] for r in rows_of(f)} for e, f in pools.items()}
    rr_cache = out / "voyage-rerank.pkl"; rr = pickle.loads(rr_cache.read_bytes()) if rr_cache.exists() else {}
    todo = {q: c for q in qtext if (c := sorted({x for t in top30.values() for x in t[q]} - set(rr.get(q, {}))))}
    if todo:
        n = sum(vo.count_tokens([qtext[q]], model=RR) * len(c) + vo.count_tokens([text[x] for x in c], model=RR) for q, c in todo.items())
        print(name, RR, f"{n:,} tokens"); assert n <= TOKEN_LIMIT, "token limit"
        for q, cands in todo.items():
            for i in range(0, len(cands), 10):
                part = cands[i:i + 10]; r = vo.rerank(qtext[q], [text[x] for x in part], model=RR, truncation=True)
                rr.setdefault(q, {}).update({part[x.index]: x.relevance_score for x in r.results})
        rr_cache.write_bytes(pickle.dumps(rr))
    def add(key, f, base):
        s_ = score(root, f, base); res[key] = {**s_["run"], "ndcg10_diff_vs_norerank": s_.get("ndcg10_diff_vs_reference")}
    for e, pf in pools.items():
        res[f"{e}-norerank"] = score(root, pf)["run"]
        full = {r["query_id"]: r["ranked"] for r in rows_of(pf)}; f = out / f"{e}+{RR}.jsonl"
        with f.open("w", encoding="utf-8") as h:
            for q in qtext:
                rk = sorted(top30[e][q], key=lambda c: -rr[q][c]) + full[q][30:]
                h.write(json.dumps({"query_id": q, "ranked": rk, "scores": {c: rr[q][c] for c in rk[:5]}}) + "\n")
        add(f"{e}+{RR}", f, pf)
    for tag, model, extra in [("aiteamrr-512", "aiteamrr", [])] + [(f"rq3-s{s}-maxp", RQ3[s], ["--maxp"]) for s in SEEDS]:
        f = out / f"voyage+{tag}.jsonl"
        run(Z / "rq3/rerank.py", "--model", model, "--pools-file", vpool, "--dataset-root", root, "--out", f, "--device", "cuda", *extra)
        add(f"voyage+{tag}", f, vpool)
    for e, tags in [("aiteam", ["aiteamrr-512"] + [f"rq3-s{s}-maxp" for s in SEEDS])] + [(f"rq2-s{s}", ["aiteamrr-512", f"rq3-s{s}-maxp"]) for s in SEEDS]:
        for tag in tags:  # frozen rerankings, re-scored on the (multi-gold) qrels
            f = out / f"{e}+{tag}.jsonl"
            f.write_text("".join(json.dumps(r) + "\n" for r in rows_of(frozen[name] / f"{e}+{tag}.jsonl") if r["query_id"] in keepq))
            add(f"{e}+{tag}", f, pools[e])
    for a in ["voyage+rerank-3", "voyage+rq3-s42-maxp", "rq2-s42+rerank-3", "aiteam+aiteamrr-512"]:
        res[f"{a}_vs_rq2-s42+rq3-s42-maxp"] = score(root, out / f"{a}.jsonl", out / "rq2-s42+rq3-s42-maxp.jsonl").get("ndcg10_diff_vs_reference")
    (work / "results.json").write_text(json.dumps(results, ensure_ascii=False, indent=1))

print("\n| Bộ | Cấu hình | Recall@30 | nDCG@10 | FE@5 | hit@1 |\n|---|---|---:|---:|---:|---:|")
for name, res in results.items():
    for k, r in res.items():
        if "ndcg@10" in (r or {}): print(f"| {name} | {k} | {r['recall@30']:.4f} | {r['ndcg@10']:.4f} | {r['full_evidence_questions']} | {r['hit@1']:.4f} |")
        else: print(f"| {name} | {k} | {r} |")
