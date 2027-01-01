"""Lazy, pinned BGE cross-encoder; original chunks retain their citation identity."""
import math
import os
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from threading import Lock
from time import perf_counter
from core.latency import measure

MODELS = {  # name -> (model id, pinned revision, max pair tokens)
    "bge": ("BAAI/bge-reranker-v2-m3", "953dc6f6f85a1b2dbfca4c34a2796e7dde08d41e", 1024),
    # ~5x smaller; VietStyle 80-case top-5 evidence 182 vs 183 for BGE, ~1.5x faster than BGE int8 on CPU.
    "mminilm": ("cross-encoder/mmarco-mMiniLMv2-L12-H384-v1", "1427fd652930e4ba29e8149678df786c240d8825", 512),
    # The team's distilled mMiniLM; its repository has one folder per training seed.
    "mminilm-zalo": ("lenhanm1/zalo-legal-mminilm-distill", "3202b81d1d5c87c879bec5bf5bbf91392d8b7f45", 512),
    # The teacher it was distilled from. 1,024 tokens fit a full chunk and the question in one window.
    "aiteamrr": ("AITeamVN/Vietnamese_Reranker", "f536976248403314225d7fdfdbc87f0e9516a54e", 1024),
}
FOLDERS = {"lenhanm1/zalo-legal-mminilm-distill": "s42"}
# shortcut: 7 to 15 s a passage on the 6-vCPU server (its speed varies). Chat waits for 30 passages (search_settings.answer_seconds);
# reports and data questions wait 15 to 60 s, so there it reads only the first 3. Drop both limits when it runs on a GPU.
MAX_PASSAGES = {"aiteamrr": 3}
CHAT_PASSAGES = {"aiteamrr": 30}
# Models an administrator may switch to, with their labels; the reranker service loads the others on first use.
SWITCHABLE = {"mminilm-zalo": "mMiniLM distilled", "mminilm": "mMiniLM original",
              "aiteamrr": "AITeam reranker"}
MODEL_ID, REVISION, MAX_LENGTH = MODELS[os.getenv("RERANKER_MODEL", "bge")]
_INFERENCE_LOCK = Lock()


@lru_cache(maxsize=2)
def _load_model(name=None):
    import torch
    from sentence_transformers import CrossEncoder
    quantize, device = os.getenv("RERANKER_QUANTIZE", ""), os.getenv("RERANKER_DEVICE", "cpu")
    if quantize not in ("", "int8") or (quantize and device != "cpu"):
        raise ValueError("RERANKER_QUANTIZE supports only int8 on cpu")
    model_id, revision, max_length = MODELS[name] if name else (MODEL_ID, REVISION, MAX_LENGTH)
    offline = os.getenv("RERANKER_ALLOW_DOWNLOAD", "0") != "1"
    if folder := FOLDERS.get(model_id):
        from huggingface_hub import snapshot_download
        path = snapshot_download(model_id, revision=revision, allow_patterns=[f"{folder}/*"], local_files_only=offline)
        model_id, revision = os.path.join(path, folder), None
    model = CrossEncoder(
        model_id, revision=revision, max_length=max_length, device=device,
        local_files_only=offline,
        model_kwargs={"torch_dtype": torch.float32},
    )
    if quantize:
        # ~1.75x faster on the 6-core VPS; 80-case VietStyle eval: full@10 57 vs 55 fp32.
        # shortcut: torch.ao quantize_dynamic is deprecated (pytorch/ao#2259), move to torchao when torch drops it.
        torch.ao.quantization.quantize_dynamic(model, {torch.nn.Linear}, dtype=torch.qint8, inplace=True)
    return model


def predict(encoder, pairs):
    """The raw score of every pair, as encoder.predict gives it, but with a small batch on each core. Several threads on
    one batch mostly wait for each other: on the 6-core VPS the same scores took 2 to 3 times as long."""
    import torch
    if encoder.device.type != "cpu":
        return encoder.predict(pairs, batch_size=4, show_progress_bar=False, convert_to_numpy=True,
                               activation_fn=torch.nn.Identity())
    cores = int(os.getenv("OMP_NUM_THREADS") or os.cpu_count() or 1)
    size = min(4, math.ceil(len(pairs) / cores))
    order = sorted(range(len(pairs)), key=lambda index: -sum(map(len, pairs[index])))  # equal lengths need no padding
    groups = [order[start:start + size] for start in range(0, len(order), size)]
    # The tokenizer cannot be shared between threads, so the texts are prepared here.
    batches = [encoder.preprocess([pairs[index] for index in group]) for group in groups]

    def score(batch):
        with torch.inference_mode():
            return encoder(batch)["scores"].float().reshape(-1).tolist()

    encoder.eval()
    with ThreadPoolExecutor(cores, initializer=torch.set_num_threads, initargs=(1,)) as pool:
        results = list(pool.map(score, batches))
    scores = [0.0] * len(pairs)
    for group, values in zip(groups, results):
        for index, value in zip(group, values, strict=True):
            scores[index] = value
    return scores


def maxp_pairs(tokenizer, max_length, query, texts):
    """MaxP as benchmarked in RQ3: a passage longer than the pair limit becomes windows that fit the limit and
    overlap by half. Returns the (query, window) pairs and the index of the passage each one belongs to."""
    budget = max_length - len(tokenizer(query, add_special_tokens=False)["input_ids"]) - 4
    if budget < 16:
        raise ValueError("Query leaves no room for passage tokens")
    half = budget // 2
    pairs, owner = [], []
    for index, text in enumerate(texts):
        ids = tokenizer(text, add_special_tokens=False)["input_ids"]
        starts = range(0, len(ids) - budget + half, half) if len(ids) > budget else [0]
        for start in starts:
            pairs.append((query, tokenizer.decode(ids[start:start + budget]) if len(ids) > budget else text))
            owner.append(index)
    return pairs, owner


def maxp_scores(owner, raw_scores, count):
    best = [float("-inf")] * count
    for index, value in zip(owner, raw_scores):
        best[index] = max(best[index], float(value))
    return best


class BGEReranker:
    def __init__(self, model=None):
        self.model = model

    @measure("reranking")
    def rerank(self, query, chunks, top_k, maxp=False, model_name=None):
        details = {"reranker_model": MODEL_ID, "reranker_revision": REVISION,
                   "reranker_candidate_count": len(chunks), "reranker_max_pair_tokens": MAX_LENGTH,
                   "reranker_score_type": "raw_logit", "reranker_maxp": maxp, "reranker_applied": False}
        if not chunks:
            return [], details
        started = perf_counter()
        if self.model is None and os.getenv("RERANKER_URL"):
            from core.services.client import post
            response = post(os.environ["RERANKER_URL"], "/rerank", {
                "query": query, "texts": [chunk.content for chunk in chunks], "maxp": maxp,
                **({"model_name": model_name} if model_name else {}),
            }, timeout=600 if model_name in CHAT_PASSAGES else 120)
            scores = response["scores"]
            # This process's RERANKER_MODEL is not the service's; never label remote scores with it.
            details.update(reranker_model=response.get("model", "remote-unreported"), reranker_revision=response.get("revision"),
                           reranker_max_pair_tokens=response.get("max_pair_tokens"), reranker_quantize=response.get("quantize"))
        else:
            details["reranker_quantize"] = os.getenv("RERANKER_QUANTIZE", "")
            import torch
            with _INFERENCE_LOCK:
                if self.model is None:
                    try:
                        self.model = _load_model()
                    except OSError as exc:
                        raise RuntimeError(
                            "BGE reranker is not cached. Provision the pinned model first or explicitly "
                            "set RERANKER_ALLOW_DOWNLOAD=1 on the compute host.") from exc
                pairs, owner = [(query, chunk.content) for chunk in chunks], list(range(len(chunks)))
                if maxp:
                    pairs, owner = maxp_pairs(self.model.tokenizer, MAX_LENGTH, query, [c.content for c in chunks])
                scores = self.model.predict(
                    pairs, batch_size=4, show_progress_bar=False, convert_to_numpy=True,
                    activation_fn=torch.nn.Identity(),
                )
                if maxp:
                    scores = maxp_scores(owner, scores, len(chunks))
        details["reranker_latency_ms"] = (perf_counter() - started) * 1000
        scores = [float(score) for score in scores]
        if len(scores) != len(chunks) or not all(math.isfinite(score) for score in scores):
            raise ValueError("Reranker returned invalid scores")
        # Python's stable sort retains fused candidate order for equal logits.
        order = sorted(range(len(chunks)), key=lambda index: -scores[index])[:top_k]
        details["reranker_applied"] = True
        return [chunks[index].model_copy(update={"retrieval_score": scores[index]})
                for index in order], details
