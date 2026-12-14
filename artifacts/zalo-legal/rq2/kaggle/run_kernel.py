"""Kaggle T4 kernel body for RQ2 (train + dev only). The code comes from the private dataset nguynhonggiahuy/zalo-rq2-code.
Arguments are pipeline.py arguments set by the kernel (e.g. --models aiteam --lr 2e-5 --skip-top 3 --seed 42);
smoke first so a library error shows in minutes; pair mode (--seeds A B) has no smoke (same code, 8 Kaggle runs)."""
import glob
import shutil
import subprocess
import sys

ARGS = sys.argv[1:]
hits = glob.glob("/kaggle/input/**/artifacts/zalo-legal/rq2/pipeline.py", recursive=True)
if hits:
    shutil.copytree(hits[0].split("/artifacts/")[0], "/tmp/src", dirs_exist_ok=True)  # input is read-only
else:  # Kaggle kept the archive as is
    zips = glob.glob("/kaggle/input/**/zalo-rq2-code.zip", recursive=True)
    assert len(zips) == 1, zips
    shutil.unpack_archive(zips[0], "/tmp/src")
cmd = [sys.executable, "/tmp/src/artifacts/zalo-legal/rq2/pipeline.py", *ARGS, "--work", "/tmp/rq2",
       "--out", "/kaggle/working/rq2", "--device", "cuda"]
subprocess.run(["nvidia-smi"], check=False)
# eval/score.py cross-checks with pytrec_eval (not in the Kaggle image); same install as rq3/notebook
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pytrec-eval-terrier"], check=True)
if "--seeds" not in ARGS:
    subprocess.run(cmd + ["--smoke"], check=True)
subprocess.run(cmd, check=True)
