# Colab: post-hoc G test rows (README "Kết quả dev thêm ... dự đoán ghi trước khi mở test", 2026-12-16), one after the other:
# 1) e5-small base (a_base) MaxP on test (GPU); 2) G (c) + BM25 hybrid, RRF and w = 0.3, on test (CPU), from saved G runs.
import os, subprocess, sys, tarfile, zipfile
zipfile.ZipFile("/content/code.zip").extractall("/content/src")
tarfile.open("/content/runs.tgz").extractall("/content", filter="data")
def sh(*cmd):
    p = subprocess.Popen(list(map(str, cmd)), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    for line in p.stdout:
        print(line, end="", flush=True)
    assert p.wait() == 0, cmd
sh("nvidia-smi")
sh(sys.executable, "-m", "pip", "install", "-q", "pytrec-eval-terrier")
Z, W, R = "/content/src/artifacts/zalo-legal", "/content/rq2", "/content/runs"
os.makedirs(W, exist_ok=True)
sh(sys.executable, f"{Z}/split.py", f"{W}/split.json")
sh(sys.executable, "/content/src/artifacts/trunglam/rq1/tools/zalo.py", f"{W}/test")
refs = ["--ref", f"aiteam512={R}/aiteam512.jsonl"] + sum((["--ref", f"g_c_s{s}={R}/g_c_s{s}.jsonl"] for s in (42, 43, 44)), [])
print("=== STEP 1: a_base on test", flush=True)
sh(sys.executable, f"{Z}/rq2/posthoc_test_g.py", "--test-root", f"{W}/test", "--split", f"{W}/split.json",
   "--cache", "/content/gcache", "--out", "/content/posthoc/a_base", *refs)
print("=== STEP 2: hybrid on test", flush=True)
sh(sys.executable, f"{Z}/rq2/hybrid_g.py", "--dataset-root", f"{W}/test",
   *sum((["--run", f"g_c_s{s}={R}/g_c_s{s}.jsonl"] for s in (42, 43, 44)), []),
   "--ref", f"aiteam512={R}/aiteam512.jsonl", "--weights", "0.3", "--out", "/content/posthoc/hybrid")
sh("bash", "-c", "tar czf /content/posthoc.tgz -C /content --exclude='*.pkl' --exclude='*.npy' posthoc && ls -la /content/posthoc.tgz")
print("ALL DONE")
