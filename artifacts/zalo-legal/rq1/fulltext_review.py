"""RQ1 human-review material (17/12, freeze-safe): regenerate the same 50 sampled aiteam misses (seed 42, same rankings from
kernel anquocc/commit-6e30506, same qrels) with FULL article text instead of the 700-character cut, and count each gold
article's length in AITeamVN tokens (does it exceed the 512-token budget). No model is run for retrieval; no number changes."""
import glob, json, subprocess, sys
from pathlib import Path
subprocess.run(["git", "clone", "-q", "--depth", "1", "-b", "dataset/trunglam-eval", "https://github.com/Lenhan231/enterprise-knowledge-ai-agent.git", "/tmp/src"], check=True)
print("commit", subprocess.run(["git", "-C", "/tmp/src", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip())
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pyvi==0.1.1", "pytrec-eval-terrier"], check=True)
subprocess.run([sys.executable, "/tmp/src/artifacts/trunglam/rq1/tools/zalo.py", "/tmp/zalo-test"], check=True)
preds = [p for p in sorted(glob.glob("/kaggle/input/**/predictions.jsonl", recursive=True)) if "/runs/" in p
         and any(json.loads(l).get("config") == "aiteam" for l in open(p) if l.strip())]
print("predictions", preds)
run_dir = Path(preds[0]).parent
out = Path("/kaggle/working/failures-aiteam-fulltext.md")
subprocess.run([sys.executable, "/tmp/src/artifacts/zalo-legal/rq1/failures.py", "--run-dir", str(run_dir), "--dataset-root", "/tmp/zalo-test",
                "--config", "aiteam", "--chars", str(10**9), "--out", str(out)], check=True)
old = Path("/tmp/src/artifacts/zalo-legal/rq1/results/v2-test/failures-aiteam.md").read_text(encoding="utf-8")
new = out.read_text(encoding="utf-8")
ids = lambda s: [l.split("`")[1] for l in s.splitlines() if l.startswith("## ")]
assert ids(old) == ids(new), "sample differs from the committed file"
print("same 50 ids in same order:", len(ids(new)))
sys.path.insert(0, "/tmp/src/artifacts/trunglam/rq1")
from tools.data import load  # noqa: E402
from transformers import AutoTokenizer  # noqa: E402
tok = AutoTokenizer.from_pretrained("AITeamVN/Vietnamese_Embedding", revision="dea33aa1ab339f38d66ae0a40e6c40e0a9249568")
data = load(Path("/tmp/zalo-test")); text = {d["_id"]: d["text"] for d in data["docs"]}
rows = []
for q in ids(new):
    for g in sorted(data["qrels"][q]):
        n = len(tok(text[g], add_special_tokens=False)["input_ids"])
        rows.append((q, g, n))
print("\n## Gold token length (AITeamVN tokenizer, no special tokens)")
print("| query_id | gold | tokens | > 510 |")
for q, g, n in rows: print(f"| {q} | {g} | {n} | {'có' if n > 510 else ''} |")
print("gold", len(rows), "longer than 510:", sum(n > 510 for *_, n in rows), "questions with a gold > 510:", len({q for q, g, n in rows if n > 510}))
print("\n=====BEGIN_FULLTEXT=====")
print(new)
print("=====END_FULLTEXT=====")
