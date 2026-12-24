"""voyage-4-large and rerank-3 behind the two interfaces run_retrieval.py needs. The key comes from VOYAGE_API_KEY only.

Every answer is saved with the time its call took, so a stopped run resumes without paying again and the waits forced by
the rate limit are never counted as search time.
"""
import base64
import hashlib
import json
import os
from time import perf_counter, sleep

import httpx
import numpy as np


class Client:
    def __init__(self, cache):
        self.http = httpx.Client(base_url="https://api.voyageai.com/v1/", timeout=120, headers={"Authorization": f"Bearer {os.environ['VOYAGE_API_KEY']}"})
        self.saved = {r["key"]: r for r in map(json.loads, open(cache, encoding="utf-8"))} if cache.exists() else {}
        self.file, self.limited = open(cache, "a", encoding="utf-8"), 0

    def post(self, path, body):
        """(answer, milliseconds of the call that succeeded)"""
        key = hashlib.sha256(json.dumps([path, body], sort_keys=True, ensure_ascii=False).encode()).hexdigest()
        failures = 0
        while key not in self.saved:
            started = perf_counter()
            try:
                answer = self.http.post(path, json=body)
                status = answer.status_code
            except httpx.TransportError:
                status = 503
            ms = (perf_counter() - started) * 1e3
            if status == 200:
                self.saved[key] = {"key": key, "ms": ms, "answer": answer.json()}
                self.file.write(json.dumps(self.saved[key]) + "\n")
                self.file.flush()
            elif status == 429:
                self.limited += 1
                sleep(21)  # without a payment method: 3 calls and 10,000 tokens a minute
            elif status >= 500 and failures < 10:
                failures += 1
                sleep(10)
            else:
                raise RuntimeError(f"Voyage {path}: {status} {answer.text[:300] if status < 500 else ''}")
        return self.saved[key]["answer"], self.saved[key]["ms"]


class Embedder:
    def __init__(self, client, model):
        self.client, self.model_name, self.last_ms, self.encode_ms = client, model, 0.0, 0.0

    def _embed(self, texts, kind):
        answer, ms = self.client.post("embeddings", {"model": self.model_name, "input": texts, "input_type": kind, "truncation": False, "encoding_format": "base64"})
        assert [d["index"] for d in answer["data"]] == list(range(len(texts)))
        vectors = np.stack([np.frombuffer(base64.b64decode(d["embedding"]), dtype=np.float32) for d in answer["data"]])
        assert np.allclose(np.linalg.norm(vectors, axis=1), 1, atol=1e-3)
        return vectors, ms

    def passages(self, texts, size=16):
        parts = []
        for start in range(0, len(texts), size):
            vectors, ms = self._embed(texts[start:start + size], "document")
            parts.append(vectors)
            self.encode_ms += ms
            print("embedded", min(start + size, len(texts)), "/", len(texts), flush=True)
        return np.concatenate(parts)

    def embed_query(self, text):
        vectors, self.last_ms = self._embed([text], "query")
        return vectors[0]


class Reranker:
    """Whole passages: rerank-3 reads 32,000 tokens, so main's 512-token windows (MaxP) are not needed."""

    def __init__(self, client, model, size=1000):
        self.client, self.model_name, self.size, self.last_ms, self.count = client, model, size, 0.0, 0

    def rerank(self, query, chunks, top_k, maxp=False, model_name=None):
        scores, self.last_ms = {}, 0.0
        for start in range(0, len(chunks), self.size):
            part = [c.content for c in chunks[start:start + self.size]]
            answer, ms = self.client.post("rerank", {"model": self.model_name, "query": query, "documents": part, "truncation": False})
            scores.update({start + d["index"]: d["relevance_score"] for d in answer["data"]})
            self.last_ms += ms
        assert sorted(scores) == list(range(len(chunks)))
        self.count += len(chunks)
        order = sorted(range(len(chunks)), key=lambda i: -scores[i])[:top_k]
        return ([chunks[i].model_copy(update={"retrieval_score": scores[i]}) for i in order],
                {"reranker_model": self.model_name, "reranker_latency_ms": self.last_ms, "reranker_applied": True})
