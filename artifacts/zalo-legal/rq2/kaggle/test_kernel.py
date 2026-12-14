"""Kaggle kernel (one T4 or P100 is enough): the one locked RQ2 test run, final_test.py run (README "Dự đoán (ghi trước
khi mở test)"). Code: private dataset nguynhonggiahuy/zalo-rq2-code. Fine-tuned models: outputs of the four fine-tuning
kernels (kernel_sources), rq2/<model>-lr<lr>-skip0-s<seed>/model/. Test data built as RQ1/RQ3 do (tools/zalo.py),
outside /kaggle/working so it is not republished. Results: /kaggle/working/rq2-test/ (runs, scores, test_report.*)."""
import glob, shutil, subprocess, sys
hits = glob.glob("/kaggle/input/**/artifacts/zalo-legal/rq2/final_test.py", recursive=True)
if hits:
    shutil.copytree(hits[0].split("/artifacts/")[0], "/tmp/src", dirs_exist_ok=True)  # input is read-only
else:  # Kaggle kept the archive as is
    zips = glob.glob("/kaggle/input/**/zalo-rq2-code.zip", recursive=True)
    assert len(zips) == 1, zips
    shutil.unpack_archive(zips[0], "/tmp/src")
Z, W = "/tmp/src/artifacts/zalo-legal", "/tmp/rq2t"
subprocess.run(["nvidia-smi"], check=False)
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pytrec-eval-terrier"], check=True)
run = lambda *a: subprocess.run([sys.executable, *map(str, a)], check=True)
import os; os.makedirs(W, exist_ok=True)  # split.py does not create the folder
run(f"{Z}/split.py", f"{W}/split.json")
run("/tmp/src/artifacts/trunglam/rq1/tools/zalo.py", f"{W}/test")
run(f"{Z}/rq2/final_test.py", "run", "--final-test", "--test-root", f"{W}/test", "--split", f"{W}/split.json",
    "--models-root", "/kaggle/input", "--out", "/kaggle/working/rq2-test")
