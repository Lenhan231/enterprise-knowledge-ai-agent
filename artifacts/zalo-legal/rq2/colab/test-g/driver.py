# Colab (one GPU): G on TEST, the one locked test run (README "Dự đoán (ghi trước khi mở test)").
# Per seed 42/43/44: (b) FT lr 2e-5 skip 0 and (c) FT + KD lr 5e-5 weight 2 skip 2, trained and epoch-chosen on dev exactly
# as before; only then small_g.py scores the chosen checkpoint + teacher_trunc512 / teacher_maxp512 on test.
# Then families 5 (c vs aiteam 512 of the same run: TOST + non-inferiority) and 6 (c vs b), Holm per seed.
import json, os, subprocess, sys, zipfile
zipfile.ZipFile("/content/code.zip").extractall("/content/src")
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
runs, pairs, dirs = {}, [], []
for seed in (42, 43, 44):
    got = {}
    for kind, cell, skip in (("b", "b:2e-5", 0), ("c", "c:5e-5:2", 2)):
        out = f"/content/s{seed}_{kind}"
        dirs.append(os.path.basename(out))
        sh(sys.executable, f"{Z}/rq2/small_g.py", "--train-root", f"{W}/train", "--dev-root", f"{W}/dev", "--split", f"{W}/split.json",
           "--out", out, "--seed", seed, "--rows", "skip", "--cells", cell, "--skip-top", skip, "--no-latency",
           "--test-root", f"{W}/test", "--cache", CACHE)
        r = json.load(open(f"{out}/small_g.json"))
        tag = next(iter(r["training"]))
        got[kind] = f"{out}/test/run_{tag}.jsonl"
        runs[f"g_{kind}_s{seed}"] = got[kind]
        # keep the dev-chosen checkpoint of every cell, FP16 (~224 MB), in its own tarball (earlier G runs lost them)
        sh(sys.executable, "-c", "import sys; from sentence_transformers import SentenceTransformer as S; "
           "S(sys.argv[1], device='cpu').half().save(sys.argv[2])", r["training"][tag]["checkpoint"], f"/content/g_models/s{seed}_{kind}")
        print("SEED", seed, kind, r["training"][tag]["chosen_epoch"], "dev", r["rows"][tag]["raw_vs_teacher_maxp512"]["run"]["ndcg@10"],
              "test", r["test"][tag]["raw_vs_teacher_maxp512"]["run"]["ndcg@10"], flush=True)
    for t in ("teacher_trunc512", "teacher_maxp512"):  # the teacher rows of the c run: family 5's baseline is this run's
        runs[f"g_{t}_s{seed}c"] = f"/content/s{seed}_c/test/run_{t}.jsonl"
    pairs += [{"family": "5", "seed": seed, "a": f"g_c_s{seed}", "a_run": got["c"], "b": f"g_teacher_trunc512_s{seed}c",
               "b_run": runs[f"g_teacher_trunc512_s{seed}c"]},
              {"family": "6", "seed": seed, "a": f"g_c_s{seed}", "a_run": got["c"], "b": f"g_b_s{seed}", "b_run": got["b"]}]
os.makedirs("/content/g_report", exist_ok=True)
json.dump(pairs, open("/content/g_report/pairs.json", "w"), indent=1)
json.dump(runs, open("/content/g_report/runs.json", "w"), indent=1)
sh(sys.executable, f"{Z}/rq2/final_test.py", "compare", "--dataset-root", f"{W}/test", "--pairs", "/content/g_report/pairs.json",
   "--runs", "/content/g_report/runs.json", "--out", "/content/g_report")
print(open("/content/g_report/test_report.md").read(), flush=True)
sh("bash", "-c", "tar czf /content/g_test.tgz -C /content --exclude='*.pkl' --exclude='*.npy' --exclude='ep*' --exclude='*.safetensors' "
   + " ".join(dirs) + " g_report")
sh("bash", "-c", "tar czf /content/g_models.tgz -C /content g_models && ls -la /content/g_test.tgz /content/g_models.tgz && du -sh /content/g_models/*")
print("ALL DONE")
