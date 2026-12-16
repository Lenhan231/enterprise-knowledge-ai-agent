"""Build the cross-domain eval sets in the 4-file layout of trunglam/rq1/tools/data.py:load.
Sets: ALQAC 2023/2024/2025 (statutes, article = unit), CSConDa (customer support), EduCoQA (education),
ViHealthQA (healthcare). No training on any of them; every labelled question is eval data.
Leak flags vs Zalo train: near-duplicate question (word-set Jaccard >= 0.8, as split.py) and gold text identical to a
Zalo train gold article (whitespace/case-normalised, as dups.py). Flags are fields on queries.jsonl; nothing is dropped here."""
import csv, hashlib, os, json, re, subprocess, sys, unicodedata
from collections import Counter
from pathlib import Path

OUT = Path("/kaggle/working/legal-crossdomain-eval")
REPO = Path("/tmp/repo")
subprocess.run(["git", "clone", "-q", "--depth", "1", "-b", "dataset/trunglam-eval",
                "https://github.com/Lenhan231/enterprise-knowledge-ai-agent", str(REPO)], check=True)
subprocess.run(["git", "clone", "-q", "--depth", "1", "https://github.com/longstnguyen/ViRE", "/tmp/vire"], check=True)
sys.path[:0] = [str(REPO / "artifacts/trunglam/rq1"), str(REPO / "artifacts/trunglam/rq1/tools")]
from data import load  # noqa: E402
from huggingface_hub import hf_hub_download, snapshot_download  # noqa: E402
try:
    from kaggle_secrets import UserSecretsClient
    os.environ["HF_TOKEN"] = UserSecretsClient().get_secret("HF_TOKEN")
    print("HF_TOKEN secret found, length", len(os.environ["HF_TOKEN"]))
    from huggingface_hub import whoami
    w = whoami(token=os.environ["HF_TOKEN"]); print("HF whoami ok; fine-grained:", w.get("auth", {}).get("accessToken", {}).get("role"))
except Exception as e: print("HF_TOKEN problem:", type(e).__name__, str(e)[:200])

csv.field_size_limit(10**9)
norm = lambda s: re.sub(r"\s+", " ", unicodedata.normalize("NFC", s)).strip().lower()
words = lambda s: set(re.findall(r"\w+", norm(s)))
hid = lambda s: hashlib.sha1(norm(s).encode()).hexdigest()[:16]

def write(root, docs, queries):
    """docs: {id: (title, text, page)}; queries: [(qid, text, [gold ids], extra dict)]"""
    root.mkdir(parents=True, exist_ok=True)
    dump = lambda name, rows: (root / name).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    dump("corpus.jsonl", ({"_id": i, "title": t, "text": f"{t} {x}".strip(), "metadata": {"source_page_id": p}} for i, (t, x, p) in docs.items()))
    queries = [(q, t, sorted(set(g)), e) for q, t, g, e in queries if g and all(d in docs for d in g)]
    dump("queries.jsonl", ({"query_id": q, "text": t, "source_set": root.name, "evidence_size": len(g), **e} for q, t, g, e in queries))
    dump("evidence_bundles.jsonl", ({"query_id": q, "sufficient_evidence_sets": [g]} for q, _, g, _ in queries))
    (root / "qrels.tsv").write_text("query_id\tcorpus_id\tscore\n" + "".join(f"{q}\t{d}\t1\n" for q, _, g, _ in queries for d in g), encoding="utf-8")
    return load(root)["validation_counts"]

# --- Zalo train side, for leak flags (same pinned revision as RQ1-RQ3)
z = Path(snapshot_download("GreenNode/zalo-ai-legal-text-retrieval-vn", repo_type="dataset",
                           revision="12d76d4d04b94ceada970fcfbe7fec20bfa97389",
                           allow_patterns=["corpus.jsonl", "queries.jsonl", "qrels/train.jsonl"]))
rd = lambda p: [json.loads(l) for l in p.read_text(encoding="utf-8").splitlines() if l]
zc = {r["_id"]: f"{r['title']} {r['text']}" for r in rd(z / "corpus.jsonl")}
zq = {r["_id"]: r["text"] for r in rd(z / "queries.jsonl")}
ztrain = rd(z / "qrels/train.jsonl")
zalo_gold_hash = {hid(zc[r["corpus-id"]]) for r in ztrain if r["corpus-id"] in zc}
zalo_q_words = [words(zq[q]) for q in {r["query-id"] for r in ztrain} if q in zq]
by_word = {}
for i, ws in enumerate(zalo_q_words):
    for w in ws: by_word.setdefault(w, []).append(i)
def near_zalo(text):
    a = words(text); cand = Counter(i for w in a for i in by_word.get(w, ()))
    return any(n / len(a | zalo_q_words[i]) >= 0.8 for i, n in cand.items() if n >= 0.8 * len(a))
def flags(text, gold_texts):
    return {"near_dup_zalo_train_question": near_zalo(text),
            "gold_text_in_zalo_train_gold": any(hid(t) in zalo_gold_hash for t in gold_texts)}

report = {}
# --- ALQAC, one folder per year; corpus = that year's law.json
def alqac(year):
    import glob  # a manually uploaded copy (Kaggle dataset with the ALQAC_<year>/ folders) wins over the gated HF download
    local = glob.glob(f"/kaggle/input/**/ALQAC_{year}/law.json", recursive=True)
    def f(n):
        if local: return json.loads((Path(local[0]).parent / n).read_text(encoding="utf-8"))
        return json.loads(Path(hf_hub_download("nguyenlab/ALQAC", f"ALQAC_{year}/{n}", repo_type="dataset")).read_text(encoding="utf-8"))
    laws = f("law.json")
    print(year, "law.json sample:", json.dumps(laws[0], ensure_ascii=False)[:400])
    docs = {}
    for law in laws:
        for a in law["articles"]:
            docs[f"{law['id']}+{a['id']}"] = ("", a["text"], law["id"])
    qs, seen = [], set()
    for name in ("train.json", "public_test_GOLD.json", "private_test_GOLD.json"):
        try: rows = f(name)
        except Exception as e: print(year, name, "missing:", type(e).__name__); continue
        print(year, name, len(rows), "sample:", json.dumps(rows[0], ensure_ascii=False)[:500])
        for r in rows:
            text = r["text"]
            if norm(text) in seen: continue
            seen.add(norm(text))
            gold = [f"{x['law_id']}+{x['article_id']}" for x in r["relevant_articles"]]
            missing = [g for g in gold if g not in docs]
            if missing: print("  gold not in corpus:", r.get("question_id"), missing); continue
            qs.append((f"{year}-{name.split('.')[0]}-{r['question_id']}", text, gold,
                       {"alqac_split": name.split(".")[0], "question_type": r.get("question_type", ""),
                        **flags(text, [docs[g][1] for g in gold])}))
    return write(OUT / f"alqac{year}", docs, qs)
for y in (2023, 2024, 2025):
    try: report[f"alqac{y}"] = alqac(y)
    except Exception as e: print("ALQAC", y, "skipped (gated: accept terms on HF + HF_TOKEN secret):", type(e).__name__)

# --- ViRE CSVs: corpus = unique contexts; each question -> its own context
def vire(name):
    rows = list(csv.DictReader(open(f"/tmp/vire/data/{name}.csv", encoding="utf-8-sig")))
    docs = {f"c{hid(r['context'])}": ("", r["context"], f"c{hid(r['context'])}") for r in rows}
    qs = [(f"{name}-{r.get('qid', i)}", r["question"], [f"c{hid(r['context'])}"], flags(r["question"], [r["context"]]))
          for i, r in enumerate(rows)]
    if len(qs) > 1000:  # shortcut: CSConDa has 8,349 questions; 1,000 (seed 42) keeps T4 time ~1 h per big reranker. Corpus stays full.
        import random
        qs = random.Random(42).sample(qs, 1000)
    return write(OUT / name.lower(), docs, qs)
for n in ("CSConDa", "EduCoQA", "ALQAC"):  # ALQAC.csv = ViRE 1,000-pair subset, article text as context
    report[n.lower()] = vire(n)

# --- ViHealthQA: corpus = every expert answer (all splits); queries = test split
from datasets import load_dataset  # noqa: E402
vh = load_dataset("tarudesu/ViHealthQA")
docs = {f"a{hid(r['answer'])}": ("", r["answer"], r["link"]) for s in vh for r in vh[s]}
qs = [(f"vihealth-{r['id']}", r["question"], [f"a{hid(r['answer'])}"], flags(r["question"], [r["answer"]])) for r in vh["test"]]
report["vihealthqa"] = write(OUT / "vihealthqa", docs, qs)

# --- token lengths with the aiteam/bge-m3 tokenizer (XLM-R vocab)
from transformers import AutoTokenizer  # noqa: E402
tok = AutoTokenizer.from_pretrained("AITeamVN/Vietnamese_Embedding")
for d in sorted(p for p in OUT.iterdir() if p.is_dir()):
    lens = sorted(len(tok(json.loads(l)["text"], add_special_tokens=False)["input_ids"]) for l in (d / "corpus.jsonl").open(encoding="utf-8"))
    qrows = [json.loads(l) for l in (d / "queries.jsonl").open(encoding="utf-8")]
    report[d.name].update({"doc_tokens_median": lens[len(lens) // 2], "doc_tokens_p90": lens[int(len(lens) * .9)],
                           "docs_over_512": sum(x > 512 for x in lens),
                           "q_near_dup_zalo_train": sum(q["near_dup_zalo_train_question"] for q in qrows),
                           "q_gold_in_zalo_train_gold": sum(q["gold_text_in_zalo_train_gold"] for q in qrows)})
hashes = {f"{d.name}/{f.name}": hashlib.sha256(f.read_bytes()).hexdigest() for d in OUT.iterdir() if d.is_dir() for f in d.iterdir()}
(OUT / "report.json").write_text(json.dumps({"counts": report, "sha256": hashes}, ensure_ascii=False, indent=1), encoding="utf-8")
print(json.dumps(report, ensure_ascii=False, indent=1))
