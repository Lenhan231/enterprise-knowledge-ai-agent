"""Helper shared by the methods: turn scores into a full ranking."""

from __future__ import annotations

import numpy as np

from config import TOP_K


def score_ordered(doc_ids: list[str], scores: np.ndarray, top_scores_out: dict[str, float]) -> list[str]:
    order = sorted(range(len(doc_ids)), key=lambda i: (-float(scores[i]), doc_ids[i]))
    top = order[:TOP_K]
    top_scores_out.update({doc_ids[i]: float(scores[i]) for i in top})
    return [doc_ids[i] for i in order]
