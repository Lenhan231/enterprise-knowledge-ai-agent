# Colab L4 (one session, no GPU fallback): latency_all.py for every RQ2 configuration (README "Thời gian: đo trên cùng một máy").
# Timing only, 103 dev questions; no test question is read.
import os, subprocess, sys, tarfile, zipfile
zipfile.ZipFile("/content/code.zip").extractall("/content/src")
tarfile.open("/content/e5_b.tgz").extractall("/content", filter="data")
def sh(*cmd, check=True):
    p = subprocess.Popen(list(map(str, cmd)), stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    for line in p.stdout:
        print(line, end="", flush=True)
    rc = p.wait()
    assert rc == 0 or not check, cmd
    return rc
sh("nvidia-smi")
sh("bash", "-c", "lscpu | head -20; free -g")
sh(sys.executable, "-m", "pip", "install", "-q", "pytrec-eval-terrier")
Z, W, M, O = "/content/src/artifacts/zalo-legal", "/content/rq2", "/content/models", "/content/latency"
os.makedirs(W, exist_ok=True); os.makedirs(M, exist_ok=True)
sh(sys.executable, f"{Z}/split.py", f"{W}/split.json")
sh(sys.executable, f"{Z}/eval/dev_data.py", f"{W}/split.json", f"{W}/dev", "--part", "dev")
from huggingface_hub import snapshot_download
for name, repo in (("aiteam_ft", "EroEroz/zalo-legal-aiteam-ft"), ("bgem3_ft", "EroEroz/zalo-legal-bgem3-ft"),
                   ("e5_c", "EroEroz/zalo-legal-e5small-distill")):
    p = snapshot_download(repo, allow_patterns=["s42/*"])
    os.symlink(f"{p}/s42", f"{M}/{name}")
os.symlink("/content/s42_b", f"{M}/e5_b")
L = [sys.executable, f"{Z}/rq2/latency_all.py", "--dev-root", f"{W}/dev", "--models", M, "--cache", "/content/lcache", "--out", O]
sh(*L, "--part", "meta")
rows = ["aiteam512", "aiteam_ft", "bgem3", "bgem3_ft", "aiteam_maxp512", "aiteam1024", "aiteam2048", "e5_base", "e5_b", "e5_c"]
failed = []
for part in ("gpu", "cpu"):
    for r in rows:
        print(f"=== {part} {r}", flush=True)
        if sh(*L, "--part", part, "--row", r, check=False):
            failed.append(f"{part}:{r}")
print("=== bm25", flush=True)
if sh(*L, "--part", "bm25", check=False):
    failed.append("bm25")
sh(*L, "--part", "report")
print("FAILED", failed, flush=True)
sh("bash", "-c", "tar czf /content/latency.tgz -C /content latency && ls -la /content/latency.tgz")
print("ALL DONE")
