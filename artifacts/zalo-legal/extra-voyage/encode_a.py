"""Supplementary (post-freeze, 22/12): corpus-encoding cost of configuration A's index, measured like latency_pipeline.py did for the MaxP indexes.
A stores one vector per article: aiteam reads the first 512 tokens of each of the 61,425 articles. Same T4, FP16, batch 64, same timer and same
torch peak-memory counter. RQ2 MaxP is re-measured in the same session as a control (21/12: 180.6 s, 599 MB); if it does not match, A is not comparable.
Timing only: no question is read and no accuracy is computed. Needs GPU T4 x1 and Internet on; no kernel input. About 20 minutes."""
import json, subprocess, sys
from pathlib import Path
from time import perf_counter

BRANCH = "claude/project-thread-n0xsal"
work = Path("/kaggle/working"); repo = Path("/tmp/src")
subprocess.run(["git", "clone", "-q", "--depth", "1", "-b", BRANCH, "https://github.com/Lenhan231/enterprise-knowledge-ai-agent.git", str(repo)], check=True)
subprocess.run([sys.executable, "-m", "pip", "install", "-q", "pyvi==0.1.1", "pytrec-eval-terrier"], check=True)
Z = repo / "artifacts/zalo-legal"
run = lambda *a: subprocess.run([sys.executable, *map(str, a)], check=True)
run(Z / "split.py", work / "split.json")
run(Z / "eval/dev_data.py", work / "split.json", work / "dev", "--part", "dev")

import torch
assert torch.cuda.is_available(), "Khong co GPU: Settings > Accelerator = GPU T4 x1 roi chay lai"
from huggingface_hub import snapshot_download
from sentence_transformers import SentenceTransformer
sys.path.insert(0, str(repo / "artifacts/trunglam/rq1/tools")); sys.path.insert(0, str(repo / "artifacts/trunglam/rq1"))
from data import load

texts = [d["text"] for d in load(work / "dev")["docs"]]
assert len(texts) == 61425, len(texts)
RQ2 = f"{snapshot_download('EroEroz/zalo-legal-e5small-distill', allow_patterns=['s42/*'])}/s42"

def windows(tok, prefix, stride=256):  # same cut as latency_pipeline.py
    size = 512 - 2 - len(tok(prefix, add_special_tokens=False)["input_ids"]); wins = []
    for t in texts:
        ids = tok(t, add_special_tokens=False)["input_ids"]
        starts = [0] if len(ids) <= size else list(range(0, len(ids) - size, stride)) + [len(ids) - size]
        wins += [t] if len(starts) == 1 else [tok.decode(ids[s: s + size]) for s in starts]
    return [prefix + w for w in wins]

out = {"gpu": torch.cuda.get_device_name(0)}
for name, path, rev, prefix, maxp in [("A_aiteam_first512", "AITeamVN/Vietnamese_Embedding", "dea33aa1ab339f38d66ae0a40e6c40e0a9249568", "", False),
                                      ("control_rq2_maxp", RQ2, None, "passage: ", True)]:
    m = SentenceTransformer(path, device="cuda", **({"revision": rev} if rev else {})).half(); m.max_seq_length = 512
    items = windows(m.tokenizer, prefix) if maxp else texts
    torch.cuda.synchronize(); torch.cuda.reset_peak_memory_stats(); t0 = perf_counter()
    v = m.encode(items, batch_size=64, normalize_embeddings=True, convert_to_tensor=True, show_progress_bar=False).half().cpu()
    torch.cuda.synchronize(); s = perf_counter() - t0
    out[name] = dict(vectors=len(items), dim=int(v.shape[1]), corpus_encode_s=round(s, 1),
                     peak_gpu_mb_encode=round(torch.cuda.max_memory_allocated() / 2**20), index_fp16_mb=round(v.numel() * 2 / 2**20, 1))
    print(name, out[name], flush=True); del m, v; torch.cuda.empty_cache()
(work / "encode_a.json").write_text(json.dumps(out, indent=1))
print("KET QUA:", json.dumps(out))
