"""Kaggle T4 kernel body for RQ2 (train + dev only). The code comes from the private dataset nguynhonggiahuy/zalo-rq2-code.
MODELS is set by the kernel folder (a-bgem3 / b-aiteam-e5); smoke first so a library error shows in minutes."""
import glob
import shutil
import subprocess
import sys

MODELS = sys.argv[1:]
hits = glob.glob("/kaggle/input/**/artifacts/zalo-legal/rq2/pipeline.py", recursive=True)
if hits:
    shutil.copytree(hits[0].split("/artifacts/")[0], "/tmp/src", dirs_exist_ok=True)  # input is read-only
else:  # Kaggle kept the archive as is
    zips = glob.glob("/kaggle/input/**/zalo-rq2-code.zip", recursive=True)
    assert len(zips) == 1, zips
    shutil.unpack_archive(zips[0], "/tmp/src")
cmd = [sys.executable, "/tmp/src/artifacts/zalo-legal/rq2/pipeline.py", "--models", *MODELS, "--work", "/tmp/rq2",
       "--out", "/kaggle/working/rq2", "--device", "cuda"]
subprocess.run(["nvidia-smi"], check=False)
subprocess.run(cmd + ["--smoke"], check=True)
subprocess.run(cmd, check=True)
