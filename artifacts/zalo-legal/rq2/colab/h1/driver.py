# Colab: H1 fix (2026-12-17/18). Saved G runs kept 5 dense scores per question, so weighted fusion was wrong.
# 1) re-encode G (c) s42/43/44 (HF copies, pinned) on dev and test with all top-100 scores, checked against saved nDCG;
# 2) hybrid_g.py on dev, w in {0.1, 0.2, 0.3, 0.5}; pick w with the best mean dev nDCG@10 over seeds;
# 3) hybrid_g.py on test with that w, against own dense and AITeamVN 512.
import json, os, subprocess, sys, tarfile, zipfile
zipfile.ZipFile("/content/code.zip").extractall("/content/src")
tarfile.open("/content/runs.tgz").extractall("/content", filter="data")
def sh(*cmd):
    p = subprocess.Popen(list(map(str, cmd)), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    for line in p.stdout:
        print(line, end="", flush=True)
    assert p.wait() == 0, cmd
sh("nvidia-smi")
sh(sys.executable, "-m", "pip", "install", "-q", "pytrec-eval-terrier")
from huggingface_hub import snapshot_download
M = snapshot_download("EroEroz/zalo-legal-e5small-distill", revision="755b5b81d6554db063573305655f628047dd7f30", local_dir="/content/gmodels")
Z, W, O = "/content/src/artifacts/zalo-legal", "/content/rq2", "/content/h1fix"
os.makedirs(W, exist_ok=True)
sh(sys.executable, f"{Z}/split.py", f"{W}/split.json")
sh(sys.executable, f"{Z}/eval/dev_data.py", f"{W}/split.json", f"{W}/dev", "--part", "dev")
sh(sys.executable, "/content/src/artifacts/trunglam/rq1/tools/zalo.py", f"{W}/test")
print("=== STEP 1: re-encode", flush=True)
sh(sys.executable, f"{Z}/rq2/g_runs_full.py", "--dev-root", f"{W}/dev", "--test-root", f"{W}/test", "--split", f"{W}/split.json",
   "--cache", "/content/gcache", "--models", M, "--out", f"{O}/runs",
   "--expect", "dev:42=0.8024", "dev:43=0.8021", "dev:44=0.8052", "test:42=0.7859", "test:43=0.7918", "test:44=0.7853")
runs = lambda part: sum((["--run", f"g_c_s{s}={O}/runs/{part}/run_g_c_s{s}.jsonl"] for s in (42, 43, 44)), [])
print("=== STEP 2: dev weights", flush=True)
WS = ["0.1", "0.2", "0.3", "0.5"]
sh(sys.executable, f"{Z}/rq2/hybrid_g.py", "--dataset-root", f"{W}/dev", *runs("dev"), "--weights", *WS, "--out", f"{O}/dev")
rows = json.load(open(f"{O}/dev/hybrid_g.json"))["rows"]
mean = {w: sum(rows[f"w{float(w):g}_g_c_s{s}"]["none"]["run"]["ndcg@10"] for s in (42, 43, 44)) / 3 for w in WS}
best = max(WS, key=lambda w: mean[w])
print("DEV_MEAN", mean, "CHOSEN_W", best, flush=True)
json.dump({"dev_mean_ndcg10": mean, "chosen_w": best}, open(f"{O}/choice.json", "w"))
print("=== STEP 3: test", flush=True)
sh(sys.executable, f"{Z}/rq2/hybrid_g.py", "--dataset-root", f"{W}/test", *runs("test"),
   "--ref", "aiteam512=/content/runs/aiteam512.jsonl", "--weights", best, "--out", f"{O}/test")
sh("bash", "-c", "tar czf /content/h1fix.tgz -C /content --exclude='*.pkl' --exclude='*.npy' h1fix && ls -la /content/h1fix.tgz")
print("ALL DONE")
