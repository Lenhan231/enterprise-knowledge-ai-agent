"""Time the encoding of every chunk on this machine's CPU, with the same code the GPU pass used. Usage: encode_corpus.py THREADS OUT [model ...]
Writes OUT/encode-<model>.json after each model; needs run_retrieval.py and the chunk file in the current folder, and the GPU vectors in out-off/."""
import argparse, json, sys, time
from pathlib import Path
import numpy as np, torch
sys.path.insert(0, ".")
from run_retrieval import Embedder, models, sha

threads, out, names = int(sys.argv[1]), Path(sys.argv[2]), sys.argv[3:] or ["rq2", "e5base", "aiteam"]
torch.set_num_threads(threads); out.mkdir(exist_ok=True)
file = "chunks-512-256-fixed-ocr.jsonl"; texts = [json.loads(l)["text"] for l in open(file, encoding="utf-8")]
specs, _ = models(argparse.Namespace(rq2="/models/zalo-legal-e5small/s42", rq3=None))
for name in names:
    done = out / f"encode-{name}.json"
    if done.exists(): print(name, "already done", flush=True); continue
    embedder = Embedder(specs[name], "cpu"); embedder.embed_query("làm nóng model")
    batches, started = [], time.perf_counter()
    def tick(*_):
        batches.append(round(time.perf_counter() - started, 2))
        if len(batches) % 20 == 0: print(name, len(batches), "/", -(-len(texts) // 16), "batches", batches[-1], "s", flush=True)
    hook = embedder.model[0].register_forward_hook(tick)  # encode() skips hooks on the model itself
    vectors = embedder.passages(texts); seconds = time.perf_counter() - started; hook.remove()
    gpu = np.load(f"out-off/index-{name}-{sha(file)[:12]}.npz")["vectors"].astype(np.float32); gpu /= np.linalg.norm(gpu, axis=1, keepdims=True)
    cos = (gpu * vectors).sum(1)
    done.write_text(json.dumps({"model": specs[name][0], "revision": specs[name][1], "chunks": len(texts), "chunks_sha256": sha(file), "encode_s": round(seconds, 1), "batch_size": 16,
                                "threads": threads, "torch": torch.__version__, "cosine_to_gpu_min": round(float(cos.min()), 5), "finished": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "batch_end_s": batches}))
    print(name, "DONE", round(seconds, 1), "s, lowest cosine to the GPU vectors", round(float(cos.min()), 5), flush=True); del embedder
print("ALL DONE", flush=True)
