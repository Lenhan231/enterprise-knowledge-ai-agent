"""RQ5-luật, phần 1, chạy lại: 7 cấu hình như RQ5 trên chunk do bước parse của luồng upload tạo ra (Docling/VietOCR).
Dùng nguyên run_retrieval.py và score.py của ../rq5 và RetrievalService của main ở bd9dde3f, như Huy chạy RQ5.
Đầu vào: dataset anquocc/rq5-luat-run (gói các file trên) + output của kernel ltrngnhn/zalo-rq3-test (RQ3 seed 42)."""
import glob, json, os, subprocess, sys, tarfile
from pathlib import Path

sh = lambda *a: subprocess.run(a, check=True)
sh(sys.executable, "-m", "pip", "install", "-q", "psycopg[binary]", "pgvector", "sqlglot", "openai", "python-dotenv", "langchain-core", "sentencepiece")
W = Path("/kaggle/working/pkg")
W.mkdir(parents=True, exist_ok=True)
tgz = glob.glob("/kaggle/input/**/rq5luat-pkg.tgz", recursive=True)
if tgz:
    tarfile.open(tgz[0]).extractall(W)
else:  # Kaggle may have unpacked it
    src = Path(glob.glob("/kaggle/input/**/run_retrieval.py", recursive=True)[0]).parent
    sh("cp", "-r", f"{src}/.", str(W))
print(sorted(os.listdir(W)), flush=True)

from huggingface_hub import snapshot_download
pins = {"intfloat/multilingual-e5-base": "d128750597153bb5987e10b1c3493a34e5a4502a",
        "AITeamVN/Vietnamese_Embedding": "dea33aa1ab339f38d66ae0a40e6c40e0a9249568",
        "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1": "1427fd652930e4ba29e8149678df786c240d8825",
        "AITeamVN/Vietnamese_Reranker": "f536976248403314225d7fdfdbc87f0e9516a54e"}
for repo, rev in pins.items():
    snapshot_download(repo, revision=rev)
rq2 = Path(snapshot_download("EroEroz/zalo-legal-e5small-distill", revision="755b5b81d6554db063573305655f628047dd7f30")) / "s42"
rq3 = [p for p in glob.glob("/kaggle/input/**/7_distill-seed42/best", recursive=True) if "trim" not in p][0]
print("rq2", rq2, "rq3", rq3, flush=True)

out = Path("/kaggle/working/runs")
cmd = [sys.executable, "-u", str(W / "run_retrieval.py"), "--src", str(W / "prod-src"), "--chunks", str(W / "chunks-512-256-upload.jsonl"),
       "--documents", str(W / "documents.csv"), "--questions", str(W / "questions.csv"), "--rq2", str(rq2), "--rq3", rq3,
       "--device", "cuda", "--configs", "S0,G,D,E,F,C,B"]
sh(*cmd, "--out", str(out))
sh(sys.executable, str(W / "score.py"), "--questions", str(W / "questions.csv"), "--evidence", str(W / "evidence-upload.json"), "--runs", str(out),
   "--out", "/kaggle/working/scores.json", "--documents", str(W / "documents.csv"), "--styles", str(W / "question_styles.csv"))

# Extra pairs the RQ5 README reports (paired cluster bootstrap, same function as score.py)
sys.path.insert(0, str(W))
import csv
import numpy as np
from score import bootstrap, clusters
s = json.load(open("/kaggle/working/scores.json"))
qs = list(csv.DictReader(open(W / "questions.csv", encoding="utf-8")))
groups = clusters(qs)
pq = s["per_question"]
pairs = {}
for a, b in [("D", "S0"), ("B", "C"), ("C", "D"), ("B", "D"), ("C", "F"), ("D", "G"), ("B", "F"), ("E", "G"), ("F", "G"), ("B", "E")]:
    for m in ("ndcg@10", "fe@5", "hit@1", "recall@30"):
        d = [pq[f"{a}-cuda"][q["question_id"]][m] - pq[f"{b}-cuda"][q["question_id"]][m] for q in qs]
        pairs[f"{a}-{b} {m}"] = {"mean": round(float(np.mean(d)), 4), "ci95": bootstrap(d, groups)}
json.dump(pairs, open("/kaggle/working/pairs.json", "w"), indent=1)
for k, v in pairs.items():
    if k.endswith("ndcg@10"):
        print(k, v, flush=True)
print("clusters", len(set(groups)))
