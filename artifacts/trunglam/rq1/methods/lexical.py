"""Methods 1-2: BM25 and TF-IDF (match words)."""

from __future__ import annotations

import math
import re
import sys
from collections import Counter
from pathlib import Path
from statistics import mean
from typing import Any

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from config import BM25_B, BM25_K1, TFIDF_PARAMS
from methods.common import score_ordered

sys.path.insert(0, str(Path(__file__).resolve().parents[4] / "src"))
from core.retrieval.lexical import lexical_tsquery  # noqa: E402


def tokenize(text: str) -> list[str]:
    return re.findall(r"[\w]+", text.casefold(), flags=re.UNICODE)


def bm25_rank(docs: list[dict[str, Any]], queries: list[dict[str, Any]], *,
              deterministic_terms: bool = False) -> tuple[dict[str, list[str]], dict[str, dict[str, float]], dict[str, int]]:
    tokenized = {doc["_id"]: tokenize(doc["text"]) for doc in docs}
    lengths = {qid: len(tokens) for qid, tokens in tokenized.items()}
    average_length = mean(lengths.values())
    doc_frequency: Counter[str] = Counter()
    frequencies = {}
    for doc_id, tokens in tokenized.items():
        frequencies[doc_id] = Counter(tokens)
        doc_frequency.update(set(tokens))
    doc_ids = [doc["_id"] for doc in docs]
    rankings, top_scores, positive_counts = {}, {}, {}
    for query in queries:
        terms = set(tokenize(lexical_tsquery(query["text"])))
        ordered_terms = sorted(terms) if deterministic_terms else terms
        scores = np.zeros(len(docs), dtype=np.float64)
        for i, doc in enumerate(docs):
            doc_id = doc["_id"]
            doc_len = lengths[doc_id]
            total = 0.0
            for term in ordered_terms:
                tf = frequencies[doc_id].get(term, 0)
                df = doc_frequency.get(term, 0)
                if tf and df:
                    idf = math.log(1.0 + (len(docs) - df + 0.5) / (df + 0.5))
                    total += idf * (tf * (BM25_K1 + 1.0)) / (tf + BM25_K1 * (1.0 - BM25_B + BM25_B * doc_len / average_length))
            scores[i] = total
        rankings[query["query_id"]] = score_ordered(doc_ids, scores, top_scores.setdefault(query["query_id"], {}))
        positive_counts[query["query_id"]] = int(np.count_nonzero(scores > 0))
    return rankings, top_scores, positive_counts


def tfidf_rank(docs: list[dict[str, Any]], queries: list[dict[str, Any]]) -> tuple[dict[str, list[str]], dict[str, dict[str, float]], dict[str, int]]:
    vectorizer = TfidfVectorizer(**TFIDF_PARAMS)
    doc_ids = [doc["_id"] for doc in docs]
    matrix = vectorizer.fit_transform([doc["text"] for doc in docs])
    rankings, top_scores, positive_counts = {}, {}, {}
    for query in queries:
        scores = (vectorizer.transform([query["text"]]) @ matrix.T).toarray().ravel()
        qid = query["query_id"]
        rankings[qid] = score_ordered(doc_ids, scores, top_scores.setdefault(qid, {}))
        positive_counts[qid] = int(np.count_nonzero(scores > 0))
    return rankings, top_scores, positive_counts
