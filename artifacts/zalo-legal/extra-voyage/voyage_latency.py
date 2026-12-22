"""Supplementary (post-freeze): time of the Voyage pipeline (voyage-4-large + rerank-3) on Zalo, called one question at a time.
Same 3 warm-up + 100 dev questions, windows and top 30 as latency_pipeline.py. No accuracy is computed, no test question is read.
These are API times (network + Voyage server + rate limit), NOT comparable with the T4 numbers; GPU memory cannot be measured.
Kaggle: Internet ON, secret VOYAGE_API_KEY, no GPU needed. Needs about 33M voyage-4-large and 6M rerank-3 tokens."""
import json, statistics, subprocess, sys, time
from pathlib import Path
from time import perf_counter

BRANCH = "claude/project-thread-n0xsal"
EMB, RR, N, WARM, K, STRIDE = "voyage-4-large", "rerank-3", 100, 3, 30, 256
EMB_LIMIT, RR_LIMIT, RR_TPM = 40_000_000, 12_000_000, 1_500_000  # hard stops; pace stays under the 2M tokens/min limit
work = Path("/kaggle/working"); repo = Path("/tmp/src")
if not repo.exists():
    subprocess.run(["git", "clone", "-q", "--depth", "1", "-b", BRANCH, "https://github.com/Lenhan231/enterprise-knowledge-ai-agent.git", str(repo)], check=True)
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pyvi==0.1.1", "pytrec-eval-terrier", "voyageai"], check=True)
Z = repo / "artifacts/zalo-legal"
run = lambda *a: subprocess.run([sys.executable, *map(str, a)], check=True)
run(Z / "split.py", work / "split.json")
run(Z / "eval/dev_data.py", work / "split.json", work / "dev", "--part", "dev")

import numpy as np, voyageai
from kaggle_secrets import UserSecretsClient
from huggingface_hub import snapshot_download
from transformers import AutoTokenizer
sys.path.insert(0, str(repo / "artifacts/trunglam/rq1/tools")); sys.path.insert(0, str(repo / "artifacts/trunglam/rq1"))
from data import load
key = UserSecretsClient().get_secret("VOYAGE_API_KEY")
vo, vo1 = voyageai.Client(api_key=key, max_retries=8), voyageai.Client(api_key=key, max_retries=0)  # vo1: a retry must not hide in a latency

data = load(work / "dev"); texts = [d["text"] for d in data["docs"]]
questions = [q["text"] for q in data["queries"][: N + WARM]]
tok = AutoTokenizer.from_pretrained(f"{snapshot_download('EroEroz/zalo-legal-e5small-distill', allow_patterns=['s42/*'])}/s42")
size = 512 - 2 - len(tok("passage: ", add_special_tokens=False)["input_ids"])  # windows as in voyage_2x2.py
wins, owner = [], []
for i, t in enumerate(texts):
    ids = tok(t, add_special_tokens=False)["input_ids"]
    starts = [0] if len(ids) <= size else list(range(0, len(ids) - size, STRIDE)) + [len(ids) - size]
    for s0 in starts: wins.append(t if len(starts) == 1 else tok.decode(ids[s0: s0 + size])); owner.append(i)
first = np.searchsorted(owner, np.arange(len(texts)))
print("articles", len(texts), "windows", len(wins), "questions", len(questions), flush=True)

# 1) corpus, once; cached so a rerun does not pay twice
cache = work / "voyage-corpus.npz"
if cache.exists():
    z = np.load(cache); wv, info = z["wv"], json.loads(str(z["info"]))
else:
    need = sum(vo.count_tokens(wins[i:i + 1000], model=EMB) for i in range(0, len(wins), 1000))
    print(EMB, f"needs {need:,} tokens", flush=True); assert need <= EMB_LIMIT, "too many tokens, stop"
    out, used, t0 = [], 0, perf_counter()
    for i in range(0, len(wins), 64):
        r = vo.embed(wins[i:i + 64], model=EMB, input_type="document"); used += r.total_tokens
        out.append(np.asarray(r.embeddings, dtype=np.float32))
        if i % 6400 == 0: print("encoded", i, "/", len(wins), round(perf_counter() - t0), "s", flush=True)
    enc_s = perf_counter() - t0; wv = np.concatenate(out)
    info = dict(windows=len(wins), dim=int(wv.shape[1]), corpus_encode_s=round(enc_s, 1), billed_tokens=used, index_fp16_mb=round(wv.size * 2 / 2**20, 1),
                how="one request at a time, 64 windows each, automatic retries included")
    np.savez(cache, wv=wv, info=json.dumps(info))
assert len(wv) == len(wins)
print("corpus", info, flush=True)

# 2) one question at a time: embed -> MaxP top 30 -> rerank full articles -> top 5
def parts(q, cand):
    """Usually one request of 30 articles; 10 per request when it could pass the 600K-token request cap."""
    n = vo.count_tokens([q], model=RR) * len(cand) + vo.count_tokens([texts[j] for j in cand], model=RR)
    return [cand] if n < 550_000 else [cand[i:i + 10] for i in range(0, len(cand), 10)]

enc, srch, rer, tot, used, limited, split = [], [], [], [], 0, 0, 0
i = 0
while i < len(questions):
    q = questions[i]
    try:
        t0 = perf_counter()
        qv = np.asarray(vo1.embed([q], model=EMB, input_type="query").embeddings[0], dtype=np.float32)
        t1 = perf_counter()
        sc = np.maximum.reduceat(wv @ qv, first); cand = np.argsort(-sc, kind="stable")[:K].tolist()
        t2 = perf_counter()
        ps = parts(q, cand)  # token count is ours, not part of the pipeline: outside the timer
        t3 = perf_counter(); best, tk = {}, 0
        for p in ps:
            r = vo1.rerank(q, [texts[j] for j in p], model=RR, truncation=True); tk += r.total_tokens
            best.update({p[x.index]: x.relevance_score for x in r.results})
        top5 = sorted(cand, key=lambda j: -best[j])[:5]
        t4 = perf_counter()
    except voyageai.error.RateLimitError:
        limited += 1; assert limited <= 20, "rate limit too low for this account, stop"
        print("rate limited, wait 60 s", flush=True); time.sleep(60); continue  # redo the question from zero
    used += tk; assert used <= RR_LIMIT, "too many rerank tokens, stop"
    if i >= WARM:
        split += len(ps) > 1
        enc.append((t1 - t0) * 1e3); srch.append((t2 - t1) * 1e3); rer.append((t4 - t3) * 1e3); tot.append(enc[-1] + srch[-1] + rer[-1])
    i += 1; time.sleep(tk / RR_TPM * 60)

stats = lambda xs: {"median_ms": round(statistics.median(xs), 1), "p95_ms": round(sorted(xs)[int(0.95 * (len(xs) - 1))], 1), "mean_ms": round(statistics.fmean(xs), 1), "n": len(xs)}
res = {"models": [EMB, RR], "where": "Voyage API called from Kaggle", "index": info, "total": stats(tot), "query_embed": stats(enc), "search_top30_cpu": stats(srch),
       "rerank": stats(rer), "rerank_billed_tokens": used, "rate_limited": limited, "questions_split_in_3_requests": split}
(work / "voyage-latency.json").write_text(json.dumps(res, indent=1)); print(json.dumps(res, indent=1))
