# Colab: matched-config distillation control for G (README "Đối chứng chưng cất cùng cấu hình", 2026-12-17).
# Per seed 42/43/44: (b) FT only, lr 5e-5, skip-top 2 (= the (c) config minus distillation), epoch chosen on dev,
# then scored on test; compared with the saved (c) test runs. Chosen checkpoints kept (FP16) and downloaded.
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
Z, W, CACHE = "/content/src/artifacts/zalo-legal", "/content/rq2", "/content/gcache"
os.makedirs(W, exist_ok=True)
sh(sys.executable, f"{Z}/split.py", f"{W}/split.json")
for part in ("dev", "train"):
    sh(sys.executable, f"{Z}/eval/dev_data.py", f"{W}/split.json", f"{W}/{part}", "--part", part)
sh(sys.executable, "/content/src/artifacts/trunglam/rq1/tools/zalo.py", f"{W}/test")
pairs, runs, dirs = [], {}, []
for seed in (42, 43, 44):
    out = f"/content/s{seed}_bm"
    dirs.append(os.path.basename(out))
    sh(sys.executable, f"{Z}/rq2/small_g.py", "--train-root", f"{W}/train", "--dev-root", f"{W}/dev", "--split", f"{W}/split.json",
       "--out", out, "--seed", seed, "--rows", "skip", "--cells", "b:5e-5", "--skip-top", 2, "--no-latency",
       "--test-root", f"{W}/test", "--cache", CACHE)
    r = json.load(open(f"{out}/small_g.json"))
    tag = next(iter(r["training"]))
    sh(sys.executable, "-c", "import sys; from sentence_transformers import SentenceTransformer as S; "
       "S(sys.argv[1], device='cpu').half().save(sys.argv[2])", r["training"][tag]["checkpoint"], f"/content/bm_models/s{seed}")
    print("SEED", seed, tag, r["training"][tag]["chosen_epoch"], "dev", r["rows"][tag]["raw_vs_teacher_maxp512"]["run"]["ndcg@10"],
          "test", r["test"][tag]["raw_vs_teacher_maxp512"]["run"]["ndcg@10"], flush=True)
    a_run, b_run = f"/content/runs/g_c_s{seed}.jsonl", f"{out}/test/run_{tag}.jsonl"
    runs[f"g_c_s{seed}"], runs[f"g_bm_s{seed}"] = a_run, b_run
    pairs.append({"family": "H3", "seed": seed, "a": f"g_c_s{seed}", "a_run": a_run, "b": f"g_bm_s{seed}", "b_run": b_run})
os.makedirs("/content/bm_report", exist_ok=True)
json.dump(pairs, open("/content/bm_report/pairs.json", "w"), indent=1)
json.dump(runs, open("/content/bm_report/runs.json", "w"), indent=1)
sh(sys.executable, f"{Z}/rq2/final_test.py", "compare", "--dataset-root", f"{W}/test", "--pairs", "/content/bm_report/pairs.json",
   "--runs", "/content/bm_report/runs.json", "--out", "/content/bm_report")
sh(sys.executable, f"{Z}/rq2/robust_test.py", "--dataset-root", f"{W}/test", "--pairs", "/content/bm_report/pairs.json",
   "--out", "/content/bm_report/robust")
print(open("/content/bm_report/test_report.md").read(), flush=True)
sh("bash", "-c", "tar czf /content/bm_test.tgz -C /content --exclude='*.pkl' --exclude='*.npy' --exclude='ep*' --exclude='*.safetensors' "
   + " ".join(dirs) + " bm_report")
sh("bash", "-c", "tar czf /content/bm_models.tgz -C /content bm_models && ls -la /content/bm_test.tgz /content/bm_models.tgz")
print("ALL DONE")
