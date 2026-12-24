#!/usr/bin/env python3
"""RQ5 part 1: rank the chunks for every question with each embedding x reranker pair, and time it.

The search steps (amount rewriting, dense pool of 100, top 30, MaxP reranking) are main's own RetrievalService; only
the vector table is replaced by one in memory with the same access rule, and the two models are swapped.

  git archive <main commit> src | tar -x -C prod-src
  python run_retrieval.py --src prod-src/src --chunks chunks.jsonl --documents documents.csv \
      --questions questions.csv --rq2 <e5-small s42> --rq3 <mMiniLM s42> --out runs/ [--device cpu --limit 10]

--questions: CSV with question_id, question, asker_role. An optional JSON column "queries" (list of rewritten
questions) is searched instead of the question; two lists are merged the way the answering service merges them.
Writes runs/<config>-<device>.jsonl (one row per question: dense top 100, final top 30, scores, times) and
runs/<config>-<device>.meta.json. A finished configuration with the same inputs is skipped, so a stopped run resumes.
"""
import argparse
import csv
import gc
import hashlib
import json
import os
import statistics
import sys
from pathlib import Path
from time import perf_counter

CONFIGS = {"S0": ("e5base", "mminilm"), "G": ("rq2", None), "D": ("rq2", "rq3"), "E": ("rq2", "aiteamrr"),
           "F": ("aiteam", None), "C": ("aiteam", "rq3"), "B": ("aiteam", "aiteamrr")}
API = {"V1": ("voyage", None), "V2": ("voyage", "voyagerr")}  # paid models, --device api; see voyage.py
TOP, POOL, WARM = 30, 100, 3
sha = lambda path: hashlib.sha256(Path(path).read_bytes()).hexdigest()
stats = lambda xs: {"median_ms": round(statistics.median(xs), 1), "p95_ms": round(sorted(xs)[int(0.95 * (len(xs) - 1))], 1)}


def models(args):
    """name -> (path, pinned revision, question prefix, passage prefix)"""
    emb = {"e5base": ("intfloat/multilingual-e5-base", "d128750597153bb5987e10b1c3493a34e5a4502a", "query: ", "passage: "),
           "rq2": (args.rq2, None, "query: ", "passage: "),
           "aiteam": ("AITeamVN/Vietnamese_Embedding", "dea33aa1ab339f38d66ae0a40e6c40e0a9249568", "", ""),
           "voyage": ("voyage-4-large", None)}
    rerank = {"mminilm": ("cross-encoder/mmarco-mMiniLMv2-L12-H384-v1", "1427fd652930e4ba29e8149678df786c240d8825"),
              "rq3": (args.rq3, None),
              "aiteamrr": ("AITeamVN/Vietnamese_Reranker", "f536976248403314225d7fdfdbc87f0e9516a54e"),
              "voyagerr": ("rerank-3", None)}
    return emb, rerank


def memory_guard(need_gb=4):
    free = next(int(line.split()[1]) for line in open("/proc/meminfo") if line.startswith("MemAvailable")) / 2**20
    if free < need_gb:
        sys.exit(f"Only {free:.1f} GB of RAM left; stopping before the next model is loaded")


class Embedder:
    def __init__(self, spec, device):
        from sentence_transformers import SentenceTransformer
        memory_guard()
        path, revision, self.query_prefix, self.passage_prefix = spec
        self.model = SentenceTransformer(path, revision=revision, device=device, local_files_only=True)
        self.model.max_seq_length = 512
        self.model = self.model.half() if device == "cuda" else self.model.float()
        self.last_ms = 0.0

    def passages(self, texts):
        inputs = [self.passage_prefix + text for text in texts]
        # Every chunk was cut to fit 512 tokens; a longer one would be read only in part, without a warning.
        longest = max(len(ids) for ids in self.model.tokenizer(inputs)["input_ids"])
        assert longest <= 512, f"a chunk has {longest} tokens for this model"
        return self.model.encode(inputs, batch_size=16, normalize_embeddings=True, show_progress_bar=False)

    def embed_query(self, text):
        started = perf_counter()
        vector = self.model.encode([self.query_prefix + text], normalize_embeddings=True, show_progress_bar=False)[0]
        self.last_ms = (perf_counter() - started) * 1e3
        return vector


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("--src", "--chunks", "--documents", "--questions", "--rq2", "--rq3", "--out"):
        ap.add_argument(name, required=True)
    ap.add_argument("--configs", default=",".join(CONFIGS))
    ap.add_argument("--device", default="cuda", choices=("cuda", "cpu", "api"))
    ap.add_argument("--rerank-size", type=int, default=1000, help="api: passages per rerank call; 15 fits the limit of a key without a payment method")
    ap.add_argument("--limit", type=int)
    args = ap.parse_args()
    api = args.device == "api"
    configs = {**CONFIGS, **API}
    # Never reach a real database or service: main's code reads these, and a .env must not fill them in.
    os.environ.update(DATABASE_URL="", RERANKER_URL="", EMBEDDINGS_URL="", EMBEDDING_BACKEND="local", KNOWLEDGE_CONTEXT_RADIUS="0",
                      RERANKER_MODEL="mminilm", HF_HUB_OFFLINE="1", TOKENIZERS_PARALLELISM="false")  # mminilm: 512-token pairs
    sys.path.insert(0, args.src)
    import numpy as np
    import torch
    from sentence_transformers import CrossEncoder
    from transformers import AutoConfig, AutoTokenizer
    from core.retrieval import reranker as main_reranker
    from core.retrieval.retrieval import RetrievalRequest, RetrievedChunk
    from core.retrieval.retrieval_service import RetrievalService
    assert main_reranker.MAX_LENGTH == 512
    if args.device == "cuda":
        assert torch.cuda.is_available(), "No GPU"
    else:
        torch.set_num_threads(4)

    chunks = [json.loads(line) for line in open(args.chunks, encoding="utf-8")]
    roles = {r["doc_id"]: set(r["roles"].split(";")) for r in csv.DictReader(open(args.documents, encoding="utf-8-sig"))}
    ids = [c["chunk_id"] for c in chunks]
    chunk_id = {(c["doc_id"], c["chunk_index"]): c["chunk_id"] for c in chunks}
    assert len(set(ids)) == len(ids) == len(chunk_id) and all(c["doc_id"] in roles for c in chunks)
    questions = list(csv.DictReader(open(args.questions, encoding="utf-8-sig")))[:args.limit]
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)

    class Table:
        """document_chunks in memory: the dense search of core/retrieval/methods/dense.py with its access rule.
        Its fiscal-year boost never applies here: the RQ5 uploads carry no fiscal year."""

        def __init__(self, vectors):
            self.vectors, self.last_ms = np.asarray(vectors, dtype=np.float32), 0.0

        def similarity_search(self, vector, limit, query=None, method="dense", company=None, roles=None):
            assert method == "dense" and company is None and roles
            started = perf_counter()
            allowed = np.array([bool(ROLES[c["doc_id"]] & set(roles)) for c in chunks])
            scores = np.where(allowed, self.vectors @ np.asarray(vector, dtype=np.float32), -np.inf)
            order = [i for i in np.argsort(-scores, kind="stable")[:limit] if allowed[i]]
            found = [RetrievedChunk(document_name=chunks[i]["file_name"], chunk_index=chunks[i]["chunk_index"], content=chunks[i]["text"],
                                    metadata={"document_id": chunks[i]["doc_id"], "page_number": chunks[i]["page"]},
                                    retrieval_score=float(scores[i])) for i in order]
            self.last_ms = (perf_counter() - started) * 1e3
            return found

    ROLES = roles
    embedders, rerankers = models(args)
    inputs = {name: sha(getattr(args, name)) for name in ("chunks", "documents", "questions")}
    # Find a missing file or library now, not after an hour: aiteamrr's tokenizer needs the sentencepiece package.
    wanted = [configs[c] for c in args.configs.split(",")]
    assert all((c in API) == api for c in args.configs.split(","))
    if api:
        import voyage
        client = voyage.Client(out / "voyage-calls.jsonl")
    for path, revision, *_ in [embedders[e] for e, _ in wanted] + [rerankers[r] for _, r in wanted if r] if not api else []:
        AutoTokenizer.from_pretrained(path, revision=revision, local_files_only=True)
        AutoConfig.from_pretrained(path, revision=revision, local_files_only=True)
    current, embedder, table, index_info = None, None, None, None
    for config in args.configs.split(","):
        emb_name, rerank_name = configs[config]
        run, meta_path = out / f"{config}-{args.device}.jsonl", out / f"{config}-{args.device}.meta.json"
        key = {**inputs, "config": config, "device": args.device, "limit": args.limit, "embedding": embedders[emb_name][:2],
               "reranker": rerankers.get(rerank_name)}
        key = json.loads(json.dumps(key))
        if meta_path.exists() and json.loads(meta_path.read_text())["key"] == key:
            print(config, "already done", flush=True)
            continue
        if current != emb_name:
            embedder = table = service = None
            gc.collect()
            torch.cuda.empty_cache()
            embedder = voyage.Embedder(client, embedders[emb_name][0]) if api else Embedder(embedders[emb_name], args.device)
            torch.cuda.reset_peak_memory_stats() if args.device == "cuda" else None
            # Vectors come from the GPU pass on both devices, as in the RQ4 timings; the CPU run only times questions.
            cache = out / f"index-{emb_name}-{inputs['chunks'][:12]}.npz"
            if args.device != "cpu" and not cache.exists():
                started = perf_counter()
                vectors = embedder.passages([c["text"] for c in chunks])
                index_info = {"chunks": len(chunks), "dim": int(vectors.shape[1]), "encode_s": round(embedder.encode_ms / 1e3 if api else perf_counter() - started, 1),
                              "index_fp16_mb": round(vectors.size * 2 / 2**20, 2),
                              "peak_gpu_mb_encode": None if api else round(torch.cuda.max_memory_allocated() / 2**20)}
                np.savez(cache, vectors=vectors, info=json.dumps(index_info))
            assert cache.exists(), "run the GPU pass first"
            saved = np.load(cache)
            table, index_info, current = Table(saved["vectors"]), json.loads(str(saved["info"])), emb_name
            assert len(table.vectors) == len(chunks)
        cross, pair_counts = None, []
        if api and rerank_name:
            cross = voyage.Reranker(client, rerankers[rerank_name][0], args.rerank_size)
        elif rerank_name:
            memory_guard()
            path, revision = rerankers[rerank_name]
            cross = CrossEncoder(path, revision=revision, max_length=512, device=args.device, local_files_only=True)
            cross.model.eval()
            cross.model.half() if args.device == "cuda" else cross.model.float()
            predict = cross.predict
            cross.predict = lambda pairs, **options: (pair_counts.append(len(pairs)), predict(pairs, **options))[1]
        service = RetrievalService(embedding_service=embedder, repository=table, reranker=cross if api or not cross else main_reranker.BGEReranker(cross))
        method = "dense_rerank" if cross else "dense"
        if args.device == "cuda":
            torch.cuda.empty_cache()
            torch.cuda.reset_peak_memory_stats()
        rows = []
        warm = [] if api else questions[:WARM]
        for position, question in enumerate(warm + questions):  # the first few only warm the models up
            pair_counts.clear()
            queries = json.loads(question.get("queries") or "null") or [question["question"]]
            groups, timing = [], {"total": 0.0, "embed": 0.0, "search": 0.0, "rerank": 0.0}
            for query in queries:
                started = perf_counter()
                found = service.retrieve(RetrievalRequest(query=query, top_k=TOP), roles=[question["asker_role"]], method=method)
                timing["total"] += (perf_counter() - started) * 1e3 if not api else embedder.last_ms + table.last_ms + (cross.last_ms if cross else 0)
                timing["embed"] += embedder.last_ms
                timing["search"] += table.last_ms
                timing["rerank"] += (found.retrieval_details or {}).get("reranker_latency_ms", 0.0)
                groups.append([{"document_id": r.document_id, "chunk_index": r.location.chunk_index, "score": r.score} for r in found.results])
            if position < len(warm):
                continue
            ranked = groups[0]
            if len(groups) > 1:
                seen, ranked = set(), []
                for rank in range(TOP):
                    for group in groups:
                        item = group[rank] if rank < len(group) else None
                        if item and (item["document_id"], item["chunk_index"]) not in seen:
                            seen.add((item["document_id"], item["chunk_index"]))
                            ranked.append(item)
                ranked = ranked[:TOP]
            pool = [table.similarity_search(embedder.embed_query(query), POOL, roles=[question["asker_role"]]) for query in queries]
            rows.append({"question_id": question["question_id"], "queries": queries,
                         "ranked": [[chunk_id[r["document_id"], r["chunk_index"]], r["score"]] for r in ranked],
                         "dense_pool": [[[chunk_id[c.document_id, c.chunk_index], c.retrieval_score] for c in p] for p in pool],
                         "pairs": sum(len(g) for g in groups) if api and cross else sum(pair_counts),
                         "ms": {k: round(v, 2) for k, v in timing.items()}})
            assert rows[-1]["ranked"] and all(b[1] <= a[1] for a, b in zip(rows[-1]["ranked"], rows[-1]["ranked"][1:]) if len(groups) == 1)
        run.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
        params = None if api else sum(p.numel() for p in embedder.model.parameters()) + (sum(p.numel() for p in cross.model.parameters()) if cross else 0)
        meta = {"key": key, "questions": len(rows), "index": index_info, "params_m": params and round(params / 1e6, 1),
                "time": {part: stats([r["ms"][part] for r in rows]) for part in ("total", "embed", "search", "rerank")},
                "pairs_per_question": round(statistics.fmean(r["pairs"] for r in rows), 1),
                "peak_gpu_mb_query": round(torch.cuda.max_memory_allocated() / 2**20) if args.device == "cuda" else None,
                "machine": torch.cuda.get_device_name() if args.device == "cuda" else f"Voyage API, {client.limited} calls refused by the rate limit" if api else f"CPU, {torch.get_num_threads()} threads",
                "torch": torch.__version__}
        meta_path.write_text(json.dumps(meta, indent=1))
        print(config, len(rows), "questions", meta["time"]["total"], "GPU MB", meta["peak_gpu_mb_query"], flush=True)
        service = cross = predict = None
        gc.collect()  # the counting wrapper keeps the reranker in a cycle; left alone it is counted in the next run's memory


if __name__ == "__main__":
    main()
