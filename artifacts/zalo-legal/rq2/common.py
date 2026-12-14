"""RQ2 shared code: the fixed hyperparameters (README.md), hooks into the frozen RQ1 code, encoding and caches."""
from __future__ import annotations

import importlib.util
import json
import os
import pickle
import sys
from pathlib import Path
from time import perf_counter

HERE = Path(__file__).resolve().parent
ZL = HERE.parent
TL = ZL.parent / "trunglam" / "rq1"
sys.path.insert(0, str(TL))  # trunglam's `config` must win, as in rq1/run.py
os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")
_spec = importlib.util.spec_from_file_location("zconfig", ZL / "rq1" / "config.py")
Z = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(Z)

import numpy as np  # noqa: E402

from methods import lexical  # noqa: E402
from tools.data import load  # noqa: E402,F401  (re-exported)

SEED = 42  # split, mining fill and default training seed; --seed changes training only
# 2026-12-12 (README "Thay đổi sau khi chạy"): max 5 epochs + early stopping on dev nDCG@10, global batch 64
EPOCHS, PATIENCE, BATCH, WARMUP, WEIGHT_DECAY, SCALE, MAX_LEN = 5, 1, 64, 0.10, 0.01, 20.0, 512
N_NEG, POOL, MARGIN, SKIP_TOP = 4, 50, 0.95, 0
HP = {"bgem3": dict(lr=1e-5, mini_batch=4), "aiteam": dict(lr=1e-5, mini_batch=4), "e5base": dict(lr=2e-5, mini_batch=8)}
MODELS = {code: {**Z.DENSE[code], **hp, "max_len": MAX_LEN} for code, hp in HP.items()}  # same revisions as RQ1


def per_device_batch(n_gpu: int) -> int:
    """Global batch stays BATCH whatever the GPU count (Kaggle 2xT4: 32 per device; one GPU: all 64 on it, no
    gradient accumulation, which would shrink the in-batch negatives of MNRL)."""
    assert n_gpu >= 1 and BATCH % n_gpu == 0, (BATCH, n_gpu)
    return BATCH // n_gpu


def jsonl(path: Path) -> list[dict]:
    return [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line]


def write_json(path: Path, obj) -> None:
    Path(path).write_text(json.dumps(obj, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def peak_mb():
    import torch
    return round(torch.cuda.max_memory_allocated() / 2**20, 1) if torch.cuda.is_available() else None


def load_model(cfg: dict, device: str, path: str | None = None):
    """Base model at its pinned revision, or a fine-tuned checkpoint folder; FP16 on GPU as in RQ1."""
    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer(path or cfg["name"], revision=None if path else cfg["revision"], device=device)
    if device == "cuda":
        model.half()
    else:  # checkpoints are saved in FP16; FP16 on CPU is several times slower, so CPU always runs FP32
        model.float()
    model.max_seq_length = cfg["max_len"]
    model.eval()
    return model


def encode(model, texts, prefix):
    return model.encode([prefix + t for t in texts], batch_size=Z.DENSE_BATCH_SIZE, normalize_embeddings=True,
                        convert_to_numpy=True, show_progress_bar=False).astype(np.float32)


def emb_file(cache_dir: Path | None, cfg: dict, data: dict) -> Path | None:
    """Base-model corpus vectors, keyed by model and corpus hash: dev and train share the same 61.425-article corpus."""
    return cache_dir / f"emb_{cfg['name'].replace('/', '_')}_{data['file_hashes']['corpus.jsonl'][:12]}.npy" if cache_dir else None


def corpus_embeddings(model, cfg, docs, cache: Path | None):
    """(vectors, seconds); seconds is None when read from cache."""
    if cache and cache.exists():
        return np.load(cache), None
    t = perf_counter()
    dv = encode(model, [d["text"] for d in docs], cfg["dp"])
    secs = perf_counter() - t
    if cache:
        cache.parent.mkdir(parents=True, exist_ok=True)
        np.save(cache, dv)
    return dv, secs


def bm25(docs, queries, cache: Path | None, keep: int | None = None):
    """RQ1 BM25 (deterministic terms), ranking cut to positive-score docs (all rrf_rank reads) and to `keep` if given."""
    if cache and cache.exists():
        return pickle.loads(cache.read_bytes())
    ranked, _, pos = lexical.bm25_rank(docs, queries, deterministic_terms=True)
    out = ({q: r[: min(pos[q], keep or pos[q])] for q, r in ranked.items()}, pos)
    if cache:
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_bytes(pickle.dumps(out))
    return out
