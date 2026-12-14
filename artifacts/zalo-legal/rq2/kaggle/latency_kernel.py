"""Kaggle T4 kernel: clean latency table (no training). Base and fine-tuned AITeamVN / bge-m3, on T4 (FP16) and CPU (FP32),
one question at a time, query encoding and top-100 search timed separately (latency.py). Fine-tuned models come from
the seed-42 grid kernels' outputs (kernel_sources)."""
import glob, shutil, subprocess, sys
hits = glob.glob("/kaggle/input/**/artifacts/zalo-legal/rq2/pipeline.py", recursive=True)
if hits:
    shutil.copytree(hits[0].split("/artifacts/")[0], "/tmp/src", dirs_exist_ok=True)
else:
    shutil.unpack_archive(glob.glob("/kaggle/input/**/zalo-rq2-code.zip", recursive=True)[0], "/tmp/src")
Z, R, W, O = "/tmp/src/artifacts/zalo-legal", "/tmp/src/artifacts/zalo-legal/rq2", "/tmp/rq2", "/kaggle/working/latency"
subprocess.run(["nvidia-smi"], check=False)
run = lambda *a: subprocess.run([sys.executable, *map(str, a)], check=True)
import os; os.makedirs(W, exist_ok=True)  # split.py does not create the folder
run(f"{Z}/split.py", f"{W}/split.json")
run(f"{Z}/eval/dev_data.py", f"{W}/split.json", f"{W}/dev", "--part", "dev")
def ft(slug, name):
    m = glob.glob(f"/kaggle/input/**/{name}/model/config.json", recursive=True)
    assert m, (slug, name, "fine-tuned model not found in kernel_sources")
    return m[0].rsplit("/", 1)[0]
rows = [("aiteam", None, "aiteam-base"), ("aiteam", ft("aiteam", "aiteam-lr1e-05-skip0-s42"), "aiteam-ft"),
        ("bgem3", None, "bgem3-base"), ("bgem3", ft("bgem3", "bgem3-lr2e-05-skip0-s42"), "bgem3-ft")]
for model, ck, tag in rows:
    for dev in ("cuda", "cpu"):
        extra = ["--encode-corpus"] if (tag == "aiteam-base" and dev == "cuda") else []
        run(f"{R}/latency.py", "--model", model, *(["--checkpoint", ck] if ck else []), "--dataset-root", f"{W}/dev",
            "--split", f"{W}/split.json", "--n", 100, "--device", dev, "--threads", 4 if dev == "cpu" else 0,
            "--out", f"{O}/{tag}_{dev}.json", *extra)
