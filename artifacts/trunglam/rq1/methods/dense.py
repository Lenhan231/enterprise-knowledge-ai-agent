"""Method 3: dense retrieval (match meaning with sentence embeddings)."""

from __future__ import annotations

import math
from typing import Any

import numpy as np
from sentence_transformers import SentenceTransformer

from config import DENSE_BATCH_SIZE
from methods.common import score_ordered
from tools.output import emit_stage


def encode_dense(model: SentenceTransformer, docs: list[dict[str, Any]], queries: list[dict[str, Any]]) -> tuple[dict[str, list[str]], dict[str, dict[str, float]], np.ndarray]:
    doc_ids = [doc["_id"] for doc in docs]
    doc_vectors = model.encode([doc["text"] for doc in docs], batch_size=DENSE_BATCH_SIZE, normalize_embeddings=True,
                               convert_to_numpy=True, show_progress_bar=False)
    query_vectors = model.encode([query["text"] for query in queries], batch_size=DENSE_BATCH_SIZE, normalize_embeddings=True,
                                 convert_to_numpy=True, show_progress_bar=False)
    rankings, top_scores = {}, {}
    for i, query in enumerate(queries):
        scores = doc_vectors @ query_vectors[i]
        qid = query["query_id"]
        rankings[qid] = score_ordered(doc_ids, scores, top_scores.setdefault(qid, {}))
    return rankings, top_scores, doc_vectors


def probe_encoder(model: Any) -> None:
    emit_stage("encoder_probe")
    probe = model.encode(["synthetic RQ1 encoder probe"], normalize_embeddings=True,
                         convert_to_numpy=True, show_progress_bar=False)
    if probe.ndim != 2 or probe.shape[0] != 1 or probe.shape[1] == 0 or not all(
            math.isfinite(float(value)) for value in probe[0]):
        raise RuntimeError("synthetic encoder probe returned an invalid embedding")
    emit_stage("encoder_probe_ok")
