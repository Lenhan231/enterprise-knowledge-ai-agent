from __future__ import annotations

import csv
import hashlib
import json
import math
import os
import platform
import re
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from statistics import mean
from time import perf_counter
from typing import Any

import numpy as np
import sklearn
import torch
import sentence_transformers
from sentence_transformers import SentenceTransformer
from sklearn.feature_extraction.text import TfidfVectorizer

HERE = Path(__file__).resolve().parent
RQ1_ROOT = HERE.parent
PROJECT_ROOT = RQ1_ROOT.parents[2]
sys.path.insert(0, str(PROJECT_ROOT / "src"))
from core.retrieval.lexical import lexical_tsquery  # noqa: E402

RUN_ID = ""
OUTPUT_DIR = RQ1_ROOT
PACKAGE_ROOT: Path | None = None
INPUTS: dict[str, Path] = {}
METHODS = ["bm25", "tfidf", "dense", "hybrid_bm25_dense_rrf"]
BM25_K1 = 1.2
BM25_B = 0.75
RRF_K = 60
MODEL_NAME = "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
MODEL_REVISION = "e8f8c211226b894fcb81acc59f3b34ba3efd5f42"
MAX_SEQ_LENGTH = 512
TOP_K = 5
EXPECTED_SPLITS = {"dev": 274, "test": 72}
EXPECTED_EXCLUSION_COUNT = 4


def configure(package_root: Path, run_id: str, output_dir: Path, input_paths: dict[str, str]) -> None:
    global PACKAGE_ROOT, RUN_ID, OUTPUT_DIR, INPUTS
    PACKAGE_ROOT = package_root.resolve()
    RUN_ID = run_id
    OUTPUT_DIR = output_dir.resolve()
    INPUTS = {name: PACKAGE_ROOT / relative for name, relative in input_paths.items()}


def validate_config(config: dict[str, Any]) -> None:
    expected_shape = {
        "pages": 119, "chunks": 619, "qa_rows": 447, "approved_retrieval": 350,
        "answerability_separate": 94, "rejected": 3, "run_exclusions": 4,
        "run_population": 346, "split_counts": EXPECTED_SPLITS, "qrel_rows": 432,
        "evidence_bundles": 346,
        "evidence_cardinality": {
            "dev": {"single_chunk": 242, "multi_chunk": 32},
            "test": {"single_chunk": 65, "multi_chunk": 7},
        },
    }
    expected = {
        "methods": METHODS,
        "expected_shape": expected_shape,
        "chunking": {"strategy": "sentence", "max_characters": 600, "overlap_characters": 0},
        "retrievers": {
            "bm25": {"k1": BM25_K1, "b": BM25_B, "tokenization": "Unicode word tokens; casefold; project lexical_tsquery cleanup"},
            "tfidf": {"ngram_range": [1, 2], "lowercase": True, "strip_accents": None, "sublinear_tf": True, "norm": "l2", "fit_on": "corpus chunks only"},
            "dense": {
                "model": MODEL_NAME, "revision": MODEL_REVISION, "device": "cpu",
                "max_sequence_length": MAX_SEQ_LENGTH, "normalize_embeddings": True,
                "batch_size": 8, "local_files_only": True,
            },
            "hybrid_bm25_dense_rrf": {
                "fusion": "unweighted reciprocal rank fusion",
                "inputs": ["positive-score BM25 list", "full dense ranked list"],
                "k": RRF_K, "tie_break": "chunk ID ascending",
            },
        },
        "ranking": {"top_k": TOP_K, "score_tie_break": "chunk ID ascending; zero-score lexical results remain ranked after positive scores"},
        "selection": {
            "split": "dev only", "primary": "full_evidence@5",
            "tie_break_metrics": ["ndcg@5", "mrr@5"],
            "final_tie_break_order": METHODS,
        },
    }
    for key, value in expected.items():
        if config.get(key) != value:
            raise ValueError(f"locked config mismatch for {key}; refusing to run with changed settings")


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def read_tsv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle, delimiter="\t"))


def write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")


def tokenize(text: str) -> list[str]:
    return re.findall(r"[\w]+", text.casefold(), flags=re.UNICODE)


def preflight(config: dict[str, Any]) -> dict[str, Any]:
    actual_hashes = {name: sha256(path) for name, path in INPUTS.items()}
    for name, expected in config["expected_input_sha256"].items():
        if actual_hashes.get(name) != expected:
            raise ValueError(f"Snapshot hash mismatch for {name}: expected {expected}, got {actual_hashes.get(name)}")

    docs = read_jsonl(INPUTS["corpus.jsonl"])
    pages = read_jsonl(INPUTS["documents.jsonl"])
    gt_payload = json.loads(INPUTS["trunglam-gt-neutral-style.json"].read_text(encoding="utf-8"))
    gt_rows = gt_payload["queries"]
    gt = {row["_id"]: row for row in gt_rows}
    assignments = read_tsv(INPUTS["assignments.tsv"])
    population = read_tsv(INPUTS["run_population.tsv"])
    qrel_rows = read_tsv(INPUTS["qrels.tsv"])
    bundle_rows = read_jsonl(INPUTS["evidence_bundles.jsonl"])
    overlay_rows = read_tsv(INPUTS["run_exclusion_overlay.tsv"])
    corpus_by_id = {row["_id"]: row for row in docs}
    if len(corpus_by_id) != len(docs):
        raise ValueError("Duplicate corpus chunk IDs")
    page_ids = {row["id"] for row in pages}
    chunk_page_ids = {row["metadata"]["source_page_id"] for row in docs}
    chunking = {
        (row["metadata"].get("chunk_strategy"), row["metadata"].get("chunk_size_chars"), row["metadata"].get("chunk_overlap_chars"))
        for row in docs
    }
    if len(pages) != 119 or len(page_ids) != 119 or len(docs) != 619 or chunk_page_ids != page_ids:
        raise ValueError(f"Corpus shape mismatch: pages={len(pages)}/{len(page_ids)}, chunks={len(docs)}, chunk_pages={len(chunk_page_ids)}")
    if chunking != {("sentence", 600, 0)}:
        raise ValueError(f"Chunker config mismatch: {sorted(chunking)}")

    base_assignments = {row["query_id"]: row for row in assignments}
    approved_retrieval = {qid for qid, row in base_assignments.items() if row["track"] == "base_retrieval" and row["decision"] == "approve"}
    approved_answerability = {qid for qid, row in base_assignments.items() if row["track"] == "answerability_review" and row["decision"] == "approve"}
    rejected = {qid for qid, row in base_assignments.items() if row["decision"] == "reject"}
    excluded = {row["query_id"] for row in overlay_rows if row["exclude_from_run"].lower() == "true"}
    if len(excluded) != EXPECTED_EXCLUSION_COUNT or not excluded <= approved_retrieval:
        raise ValueError(f"Run overlay must exclude {EXPECTED_EXCLUSION_COUNT} approved retrieval rows; got {len(excluded)}")
    if (len(gt_rows), len(assignments), len(approved_retrieval), len(approved_answerability), len(rejected)) != (447, 447, 350, 94, 3):
        raise ValueError(f"GT/assignment counts mismatch: gt={len(gt_rows)}, assignments={len(assignments)}, retrieval={len(approved_retrieval)}, answerability={len(approved_answerability)}, rejected={len(rejected)}")

    population_by_id = {row["query_id"]: row for row in population}
    population_ids = set(population_by_id)
    expected_population = approved_retrieval - excluded
    if len(population_by_id) != len(population) or population_ids != expected_population:
        raise ValueError(f"Run population does not equal approved retrieval minus overlay: expected {len(expected_population)}, got {len(population_ids)}")
    split_counts = dict(Counter(row["split"] for row in population))
    if split_counts != EXPECTED_SPLITS:
        raise ValueError(f"Run split counts mismatch: {split_counts}")
    if any(row["track"] != "base_retrieval" or row["decision"] != "approve" for row in population):
        raise ValueError("Non-approved or non-retrieval row present in run population")

    qrels: dict[str, set[str]] = {}
    qrel_pairs = set()
    for row in qrel_rows:
        if int(row["score"]) <= 0:
            continue
        pair = (row["query_id"], row["corpus_id"])
        if pair in qrel_pairs:
            raise ValueError(f"Duplicate qrel pair: {pair}")
        qrel_pairs.add(pair)
        qrels.setdefault(row["query_id"], set()).add(row["corpus_id"])
    bundles = {row["query_id"]: row for row in bundle_rows}
    if len(bundles) != len(bundle_rows) or set(qrels) != population_ids or set(bundles) != population_ids:
        raise ValueError("Qrels/evidence bundle IDs do not exactly match run population")
    if len(qrel_rows) != 432 or len(bundle_rows) != 346:
        raise ValueError(f"Qrels/bundle row count mismatch: {len(qrel_rows)}/{len(bundle_rows)}")

    evidence_by_query: dict[str, list[set[str]]] = {}
    for qid in population_ids:
        bundle = bundles[qid]
        assignment = base_assignments[qid]
        pop = population_by_id[qid]
        if bundle["split"] != pop["split"] or bundle["group_id"] != pop["group_id"]:
            raise ValueError(f"Split/group mismatch for evidence bundle {qid}")
        sets = [set(values) for values in bundle["sufficient_evidence_sets"]]
        if not sets or any(not values for values in sets):
            raise ValueError(f"Missing/empty sufficient evidence sets for {qid}")
        evidence_union = set.union(*sets)
        if evidence_union != qrels[qid]:
            raise ValueError(f"Evidence union and qrels differ for {qid}")
        if not evidence_union <= set(corpus_by_id):
            raise ValueError(f"Unknown evidence chunk for {qid}: {sorted(evidence_union - set(corpus_by_id))}")
        if not qrels[qid] <= set(corpus_by_id):
            raise ValueError(f"Qrel points to missing corpus chunk for {qid}")
        if qid not in gt or gt[qid].get("decision") != "approve" or gt[qid].get("track") != "base_retrieval":
            raise ValueError(f"GT decision/track mismatch for {qid}")
        gt_sets = {frozenset(s) for s in gt[qid].get("sufficient_evidence_sets", [])}
        if gt_sets != {frozenset(s) for s in sets}:
            raise ValueError(f"GT and evidence bundle sufficient sets differ for {qid}")
        evidence_by_query[qid] = sets

    split_groups: dict[str, list[dict[str, Any]]] = {"dev": [], "test": []}
    for row in population:
        qid = row["query_id"]
        split_groups[row["split"]].append({
            "query_id": qid,
            "group_id": row["group_id"],
            "split": row["split"],
            "text": gt[qid]["text"],
            "evidence_pattern": "multi_chunk" if any(len(s) > 1 for s in evidence_by_query[qid]) else "single_chunk",
            "sufficient_evidence_sets": [sorted(s) for s in evidence_by_query[qid]],
            "qrel_chunk_ids": sorted(qrels[qid]),
        })
    cardinality = {
        split: dict(Counter(row["evidence_pattern"] for row in rows))
        for split, rows in split_groups.items()
    }
    if cardinality != {"dev": {"single_chunk": 242, "multi_chunk": 32}, "test": {"single_chunk": 65, "multi_chunk": 7}}:
        raise ValueError(f"Evidence cardinality mismatch: {cardinality}")

    manifest = json.loads(INPUTS["chunks-600-manifest.json"].read_text(encoding="utf-8"))
    if manifest.get("documents") != 119 or manifest.get("chunks") != 619 or manifest.get("corpus_sha256") != actual_hashes["corpus.jsonl"]:
        raise ValueError(f"Chunk manifest mismatch: {manifest}")
    split_manifest = json.loads(INPUTS["split-manifest.json"].read_text(encoding="utf-8"))
    if split_manifest.get("source_gt", {}).get("sha256") != actual_hashes["trunglam-gt-neutral-style.json"] or split_manifest.get("source_corpus", {}).get("sha256") != actual_hashes["corpus.jsonl"]:
        raise ValueError("Split manifest source hashes differ from active snapshots")

    validation = {
        "validated_at_utc": now(),
        "counts": {
            "source_pages": len(pages), "corpus_chunks": len(docs), "source_gt_rows": len(gt_rows),
            "approved_base_retrieval": len(approved_retrieval), "approved_answerability_separate": len(approved_answerability),
            "rejected": len(rejected), "run_exclusions": len(excluded), "run_population": len(population),
            "split": split_counts, "evidence_cardinality": cardinality, "qrel_rows": len(qrel_rows), "evidence_bundle_rows": len(bundle_rows),
        },
        "chunker": {"strategy": "sentence", "size_chars": 600, "overlap_chars": 0},
        "checks": {
            "all_query_ids_join_gt": True, "population_equals_approved_retrieval_minus_overlay": True,
            "answerability_absent_from_qrels_and_population": True, "qrels_ids_equal_population_ids": True,
            "bundles_ids_equal_population_ids": True, "qrels_equal_evidence_union": True,
            "all_evidence_chunk_ids_in_corpus": True, "all_619_chunks_preserved_for_index": True,
            "gt_evidence_sets_equal_bundle_sets": True,
        },
        "input_sha256": actual_hashes,
        "excluded_full_ids": sorted(excluded),
    }
    write_json(OUTPUT_DIR / "input_validation.json", validation)
    return {"docs": docs, "corpus_by_id": corpus_by_id, "qrels": qrels, "bundles": bundles,
            "evidence_by_query": evidence_by_query, "split_groups": split_groups,
            "input_hashes": actual_hashes, "validation": validation}


def score_ordered(doc_ids: list[str], scores: np.ndarray, top_scores_out: dict[str, float]) -> list[str]:
    order = sorted(range(len(doc_ids)), key=lambda i: (-float(scores[i]), doc_ids[i]))
    top = order[:TOP_K]
    top_scores_out.update({doc_ids[i]: float(scores[i]) for i in top})
    return [doc_ids[i] for i in order]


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


def tfidf_rank(docs: list[dict[str, Any]], queries: list[dict[str, Any]]) -> tuple[dict[str, list[str]], dict[str, dict[str, float]], dict[str, int], dict[str, Any]]:
    vectorizer = TfidfVectorizer(
        analyzer="word", token_pattern=r"(?u)\b\w+\b", ngram_range=(1, 2), lowercase=True,
        strip_accents=None, use_idf=True, smooth_idf=True, sublinear_tf=True, norm="l2",
    )
    doc_ids = [doc["_id"] for doc in docs]
    matrix = vectorizer.fit_transform([doc["text"] for doc in docs])
    rankings, top_scores, positive_counts = {}, {}, {}
    for query in queries:
        scores = (vectorizer.transform([query["text"]]) @ matrix.T).toarray().ravel()
        qid = query["query_id"]
        rankings[qid] = score_ordered(doc_ids, scores, top_scores.setdefault(qid, {}))
        positive_counts[qid] = int(np.count_nonzero(scores > 0))
    config = {"fit_on": "corpus chunks only", "ngram_range": [1, 2], "lowercase": True,
              "strip_accents": None, "sublinear_tf": True, "norm": "l2",
              "zero_score_tie_break": "chunk ID ascending"}
    return rankings, top_scores, positive_counts, config


def encode_dense(model: SentenceTransformer, docs: list[dict[str, Any]], queries: list[dict[str, Any]]) -> tuple[dict[str, list[str]], dict[str, dict[str, float]], np.ndarray, dict[str, Any]]:
    doc_ids = [doc["_id"] for doc in docs]
    doc_vectors = model.encode([doc["text"] for doc in docs], batch_size=8, normalize_embeddings=True,
                               convert_to_numpy=True, show_progress_bar=False)
    query_vectors = model.encode([query["text"] for query in queries], batch_size=8, normalize_embeddings=True,
                                 convert_to_numpy=True, show_progress_bar=False)
    rankings, top_scores = {}, {}
    for i, query in enumerate(queries):
        scores = doc_vectors @ query_vectors[i]
        qid = query["query_id"]
        rankings[qid] = score_ordered(doc_ids, scores, top_scores.setdefault(qid, {}))
    return rankings, top_scores, doc_vectors, {"model": MODEL_NAME, "revision": MODEL_REVISION, "device": str(model.device),
        "max_seq_length": model.max_seq_length, "normalize_embeddings": True, "batch_size": 8,
        "similarity": "dot product on L2-normalized embeddings", "local_files_only": True}


def encode_dense_queries(model: SentenceTransformer, docs: list[dict[str, Any]], doc_vectors: np.ndarray,
                         queries: list[dict[str, Any]]) -> tuple[dict[str, list[str]], dict[str, dict[str, float]]]:
    doc_ids = [doc["_id"] for doc in docs]
    query_vectors = model.encode([query["text"] for query in queries], batch_size=8, normalize_embeddings=True,
                                 convert_to_numpy=True, show_progress_bar=False)
    rankings, top_scores = {}, {}
    for i, query in enumerate(queries):
        scores = doc_vectors @ query_vectors[i]
        qid = query["query_id"]
        rankings[qid] = score_ordered(doc_ids, scores, top_scores.setdefault(qid, {}))
    return rankings, top_scores


def rrf_rank(bm25: dict[str, list[str]], bm25_positive: dict[str, int],
             dense: dict[str, list[str]], qids: list[str]) -> tuple[dict[str, list[str]], dict[str, dict[str, float]]]:
    rankings, top_scores = {}, {}
    for qid in qids:
        scores: dict[str, float] = {}
        for rank, doc_id in enumerate(bm25[qid][:bm25_positive[qid]], start=1):
            scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (RRF_K + rank)
        for rank, doc_id in enumerate(dense[qid], start=1):
            scores[doc_id] = scores.get(doc_id, 0.0) + 1.0 / (RRF_K + rank)
        ranked = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
        rankings[qid] = [doc_id for doc_id, _ in ranked]
        top_scores[qid] = {doc_id: float(score) for doc_id, score in ranked[:TOP_K]}
    return rankings, top_scores


def query_metrics(ranked: list[str], relevant: set[str], evidence_sets: list[set[str]]) -> dict[str, float]:
    top = ranked[:TOP_K]
    top_set = set(top)
    recall = sum(cid in relevant for cid in top) / len(relevant) if relevant else 0.0
    first_rank = next((rank for rank, cid in enumerate(top, start=1) if cid in relevant), None)
    mrr = 1.0 / first_rank if first_rank is not None else 0.0
    dcg = sum(1.0 / math.log2(rank + 1) for rank, cid in enumerate(top, start=1) if cid in relevant)
    ideal_hits = min(len(relevant), TOP_K)
    ideal = sum(1.0 / math.log2(rank + 1) for rank in range(1, ideal_hits + 1))
    ndcg = dcg / ideal if ideal else 0.0
    full = any(evidence <= top_set for evidence in evidence_sets)
    budget = min(len(evidence) for evidence in evidence_sets)
    budget_complete = any(evidence <= set(ranked[:budget]) for evidence in evidence_sets)
    return {"recall@5": recall, "mrr@5": mrr, "ndcg@5": ndcg,
            "full_evidence@5": float(full), "evidence_complete@budget": float(budget_complete)}


def split_metrics(rankings: dict[str, dict[str, list[str]]], score_maps: dict[str, dict[str, dict[str, float]]], data: dict[str, Any], split_rows: list[dict[str, Any]]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    summaries, prediction_rows = {}, []
    qid_to_query = {row["query_id"]: row for row in split_rows}
    for method in METHODS:
        per_query = {}
        for row in split_rows:
            qid = row["query_id"]
            metrics = query_metrics(rankings[method][qid], data["qrels"][qid], data["evidence_by_query"][qid])
            per_query[qid] = metrics
        groups = {
            "all": split_rows,
            "single_chunk": [row for row in split_rows if row["evidence_pattern"] == "single_chunk"],
            "multi_chunk": [row for row in split_rows if row["evidence_pattern"] == "multi_chunk"],
        }
        summaries[method] = {}
        for name, rows in groups.items():
            summaries[method][name] = {"n": len(rows)}
            for metric in ("recall@5", "mrr@5", "ndcg@5", "full_evidence@5", "evidence_complete@budget"):
                summaries[method][name][metric] = mean(per_query[row["query_id"]][metric] for row in rows) if rows else None
        for row in split_rows:
            qid = row["query_id"]
            ranked = rankings[method][qid]
            ranked_ids = ranked[:TOP_K]
            score_by_id = score_maps.get(method, {}).get(qid, {})
            top = []
            for rank, chunk_id in enumerate(ranked_ids, start=1):
                chunk = data["corpus_by_id"][chunk_id]
                top.append({"rank": rank, "chunk_id": chunk_id, "score": score_by_id.get(chunk_id),
                            "source_page_id": chunk["metadata"]["source_page_id"], "title": chunk["title"]})
            prediction_rows.append({"run_id": RUN_ID, "split": row["split"], "method": method,
                "query_id": qid, "group_id": row["group_id"], "query_text": qid_to_query[qid]["text"],
                "evidence_pattern": row["evidence_pattern"], "sufficient_evidence_sets": row["sufficient_evidence_sets"],
                "qrel_chunk_ids": row["qrel_chunk_ids"], "top5": top, "metrics": per_query[qid]})
    return summaries, prediction_rows


def write_report(metrics: dict[str, Any], validation: dict[str, Any], output_path: Path) -> None:
    lines = [
        "# Trung Lâm full-corpus RQ1 retrieval run",
        "",
        f"Run ID: `{RUN_ID}`  ",
        f"Started: `{metrics['started_at_utc']}` · completed: `{metrics['completed_at_utc']}`  ",
        "Status: internal retrieval comparison; no RQ2/RQ3, Kaggle, upload, or public release.",
        "",
        "## Frozen inputs and scope",
        "",
        "119 source pages; 619 sentence chunks (600-character maximum, zero overlap). Query population: 346 approved retrieval rows (274 dev, 72 test); the 94 answerability rows remain separate; four held IDs are omitted from question scoring. All 619 chunks remain in every retrieval index.",
        "",
        "The source GT/split manifest still labels the split provisional; this run uses the explicitly requested corrected run-only population and does not promote labels or split status.",
        "",
        "## Configuration selection",
        "",
        f"Selected on dev only: **`{metrics['selected_on_dev']}`**. Primary selection metric: macro full-evidence@5; ties use nDCG@5, then MRR@5, then fixed method order. Test metrics were calculated after the dev selection was written.",
        "",
        "## Metrics",
        "",
        "| Split | Method | n | Recall@5 | MRR@5 | nDCG@5 | Full-evidence@5 | Evidence-complete@budget |",
        "|---|---|---:|---:|---:|---:|---:|---:|",
    ]
    for split in ("dev", "test"):
        for method in METHODS:
            row = metrics["splits"][split][method]["all"]
            lines.append(f"| {split} | {method} | {row['n']} | {row['recall@5']:.4f} | {row['mrr@5']:.4f} | {row['ndcg@5']:.4f} | {row['full_evidence@5']:.4f} | {row['evidence_complete@budget']:.4f} |")
    lines.extend(["", "### Test multi-chunk cases (7)", ""])
    lines.append("IDs: " + ", ".join(metrics["test_multi_chunk_ids"]))
    lines.append("")
    lines.append("| Method | Recall@5 | MRR@5 | nDCG@5 | Full-evidence@5 | Evidence-complete@budget |")
    lines.append("|---|---:|---:|---:|---:|---:|")
    for method in METHODS:
        row = metrics["splits"]["test"][method]["multi_chunk"]
        lines.append(f"| {method} | {row['recall@5']:.4f} | {row['mrr@5']:.4f} | {row['ndcg@5']:.4f} | {row['full_evidence@5']:.4f} | {row['evidence_complete@budget']:.4f} |")
    lines.extend(["", "## Integrity and caveats", "", "Preflight verified all input hashes, page/chunk counts, chunker metadata, split population, qrels, sufficient evidence sets, and chunk IDs. Any nonzero lexical-score shortage is listed as a zero-score fallback in `warnings.jsonl`; tied zero-score chunks are ordered by chunk ID. Unlisted retrieved chunks remain unjudged by the qrels.", "", "See `run_manifest.json` for input/output hashes and `dev_predictions.jsonl` / `test_predictions.jsonl` for the ordered top-5 per query and method.", ""])
    output_path.write_text("\n".join(lines), encoding="utf-8")


def execute(config: dict[str, Any]) -> None:
    started_at = now()
    write_json(OUTPUT_DIR / "run_started.json", {"run_id": RUN_ID, "status": "running", "pid": os.getpid(),
               "started_at_utc": started_at, "argv": sys.argv, "cwd": str(PROJECT_ROOT)})
    print(f"RUN_STARTED run_id={RUN_ID} pid={os.getpid()} started_at_utc={started_at}", flush=True)
    write_json(OUTPUT_DIR / "run_config.json", config)
    data = preflight(config)
    print("PREFLIGHT_OK " + json.dumps(data["validation"]["counts"], ensure_ascii=False), flush=True)

    thread_count = min(4, len(os.sched_getaffinity(0))) if hasattr(os, "sched_getaffinity") else min(4, os.cpu_count() or 1)
    torch.set_num_threads(thread_count)
    docs = data["docs"]
    model = SentenceTransformer(MODEL_NAME, revision=MODEL_REVISION, local_files_only=True, device="cpu")
    checkpoint_default_seq = model.max_seq_length
    model.max_seq_length = MAX_SEQ_LENGTH
    token_lengths = [len(model.tokenizer.encode(doc["text"], add_special_tokens=True, truncation=False)) for doc in docs]
    truncation_count = sum(length > MAX_SEQ_LENGTH for length in token_lengths)

    started_retrieval = perf_counter()
    timings: dict[str, float] = {}
    system_cfg: dict[str, Any] = {}
    split_rankings: dict[str, dict[str, dict[str, list[str]]]] = {}
    split_scores: dict[str, dict[str, dict[str, dict[str, float]]]] = {}
    lexical_shortages: list[dict[str, Any]] = []
    dense_doc_vectors = None

    for split in ("dev",):
        queries = data["split_groups"][split]
        start = perf_counter(); bm25, bm25_scores, bm25_positive = bm25_rank(docs, queries); timings[f"{split}_bm25_seconds"] = perf_counter() - start
        start = perf_counter(); tfidf, tfidf_scores, tfidf_positive, tfidf_cfg = tfidf_rank(docs, queries); timings[f"{split}_tfidf_seconds"] = perf_counter() - start
        print(f"DEV_LEXICAL_READY queries={len(queries)}", flush=True)
        start = perf_counter(); dense, dense_scores, dense_doc_vectors, dense_cfg = encode_dense(model, docs, queries); timings[f"{split}_dense_seconds"] = perf_counter() - start
        hybrid, hybrid_scores = rrf_rank(bm25, bm25_positive, dense, [q["query_id"] for q in queries])
        split_rankings[split] = {"bm25": bm25, "tfidf": tfidf, "dense": dense, "hybrid_bm25_dense_rrf": hybrid}
        split_scores[split] = {"bm25": bm25_scores, "tfidf": tfidf_scores, "dense": dense_scores, "hybrid_bm25_dense_rrf": hybrid_scores}
        for method, positives in (("bm25", bm25_positive), ("tfidf", tfidf_positive)):
            for qid, count in positives.items():
                if count < TOP_K:
                    lexical_shortages.append({"split": split, "method": method, "query_id": qid,
                        "warning": "fewer_than_5_positive_score_matches; remaining top5 positions are zero-score ties sorted by chunk ID",
                        "positive_score_matches": count})
        system_cfg = {"bm25": {"k1": BM25_K1, "b": BM25_B, "query_cleanup": "existing lexical_tsquery", "unicode_tokenizer": True},
            "tfidf": tfidf_cfg, "dense": {**dense_cfg, "checkpoint_default_max_seq_length": checkpoint_default_seq,
                "token_count_max_including_special_tokens": max(token_lengths), "chunks_over_512_tokens": truncation_count},
            "hybrid_bm25_dense_rrf": {"rrf_k": RRF_K, "inputs": "positive-score BM25 list plus full dense list", "weights": "equal"}}

    dev_summaries, dev_predictions = split_metrics(split_rankings["dev"], split_scores["dev"], data, data["split_groups"]["dev"])
    method_order = {method: index for index, method in enumerate(METHODS)}
    selected = sorted(METHODS, key=lambda method: (
        -dev_summaries[method]["all"]["full_evidence@5"],
        -dev_summaries[method]["all"]["ndcg@5"],
        -dev_summaries[method]["all"]["mrr@5"],
        method_order[method],
    ))[0]
    write_json(OUTPUT_DIR / "dev_selection.json", {"run_id": RUN_ID, "selected_on_dev": selected,
        "selection_metric": "macro full_evidence@5", "tie_break": ["ndcg@5", "mrr@5", "fixed method order"],
        "dev_metrics": dev_summaries, "test_opened_after_selection_at_utc": now()})
    write_jsonl(OUTPUT_DIR / "dev_predictions.jsonl", dev_predictions)
    print(f"DEV_SELECTION_LOCKED selected={selected} full_evidence@5={dev_summaries[selected]['all']['full_evidence@5']:.4f}", flush=True)

    # Test retrieval and scoring happens only after the dev selection/config lock above.
    split = "test"
    queries = data["split_groups"][split]
    start = perf_counter(); bm25, bm25_scores, bm25_positive = bm25_rank(docs, queries); timings[f"{split}_bm25_seconds"] = perf_counter() - start
    start = perf_counter(); tfidf, tfidf_scores, tfidf_positive, _ = tfidf_rank(docs, queries); timings[f"{split}_tfidf_seconds"] = perf_counter() - start
    start = perf_counter(); dense, dense_scores = encode_dense_queries(model, docs, dense_doc_vectors, queries); timings[f"{split}_dense_seconds"] = perf_counter() - start
    hybrid, hybrid_scores = rrf_rank(bm25, bm25_positive, dense, [q["query_id"] for q in queries])
    split_rankings[split] = {"bm25": bm25, "tfidf": tfidf, "dense": dense, "hybrid_bm25_dense_rrf": hybrid}
    split_scores[split] = {"bm25": bm25_scores, "tfidf": tfidf_scores, "dense": dense_scores, "hybrid_bm25_dense_rrf": hybrid_scores}
    for method, positives in (("bm25", bm25_positive), ("tfidf", tfidf_positive)):
        for qid, count in positives.items():
            if count < TOP_K:
                lexical_shortages.append({"split": split, "method": method, "query_id": qid,
                    "warning": "fewer_than_5_positive_score_matches; remaining top5 positions are zero-score ties sorted by chunk ID",
                    "positive_score_matches": count})
    test_summaries, test_predictions = split_metrics(split_rankings["test"], split_scores["test"], data, data["split_groups"]["test"])
    write_jsonl(OUTPUT_DIR / "test_predictions.jsonl", test_predictions)
    write_jsonl(OUTPUT_DIR / "warnings.jsonl", lexical_shortages)

    metrics = {
        "run_id": RUN_ID, "status": "completed", "started_at_utc": started_at, "completed_at_utc": now(),
        "selected_on_dev": selected, "selection_metric": "full_evidence@5", "tie_break": ["ndcg@5", "mrr@5", "fixed method order"],
        "methods": METHODS, "split_counts": data["validation"]["counts"]["split"],
        "test_multi_chunk_ids": sorted(row["query_id"] for row in data["split_groups"]["test"] if row["evidence_pattern"] == "multi_chunk"),
        "splits": {"dev": dev_summaries, "test": test_summaries},
        "configuration": system_cfg,
        "timings_seconds": {**timings, "retrieval_total": round(perf_counter() - started_retrieval, 3)},
        "runtime": {"python": platform.python_version(), "numpy": np.__version__, "scikit_learn": sklearn.__version__,
                    "sentence_transformers": sentence_transformers.__version__, "torch": torch.__version__, "cpu_threads": thread_count},
        "errors": {"runtime_errors": 0, "lexical_zero_score_warnings": len(lexical_shortages),
                   "chunk_truncations_at_512_tokens": truncation_count},
        "label_caveat": "This is an internal run on the explicitly requested current candidate labels/split; no label or split freeze is implied. Unlisted retrieved chunks remain unjudged.",
        "input_sha256": data["input_hashes"],
    }
    if len(metrics["test_multi_chunk_ids"]) != 7:
        raise ValueError(f"Expected 7 test multi-chunk queries, got {len(metrics['test_multi_chunk_ids'])}")
    write_json(OUTPUT_DIR / "metrics.json", metrics)
    write_report(metrics, data["validation"], OUTPUT_DIR / "report.md")
    outputs = ["run_config.json", "run_started.json", "input_validation.json", "dev_selection.json",
               "dev_predictions.jsonl", "test_predictions.jsonl", "warnings.jsonl", "metrics.json", "report.md"]
    manifest = {"run_id": RUN_ID, "status": "completed", "pid": os.getpid(), "started_at_utc": started_at,
        "completed_at_utc": metrics["completed_at_utc"], "command": " ".join(sys.argv),
        "package_manifest_sha256": config["private_package"]["manifest_sha256"],
        "runner_sha256": {"run.py": sha256(RQ1_ROOT / "smoke" / "run.py"), "full_engine.py": sha256(HERE / "full_engine.py")},
        "input_sha256": data["input_hashes"], "output_sha256": {name: sha256(OUTPUT_DIR / name) for name in outputs},
        "counts": data["validation"]["counts"], "selected_on_dev": selected,
        "test_multi_chunk_ids": metrics["test_multi_chunk_ids"], "no_network_model_load": True}
    write_json(OUTPUT_DIR / "run_manifest.json", manifest)
    print("RUN_COMPLETED " + json.dumps({"run_id": RUN_ID, "selected_on_dev": selected,
          "dev": {m: dev_summaries[m]["all"] for m in METHODS},
          "test": {m: test_summaries[m]["all"] for m in METHODS},
          "test_multi_chunk_ids": metrics["test_multi_chunk_ids"], "warnings": len(lexical_shortages),
          "manifest_sha256": sha256(OUTPUT_DIR / "run_manifest.json")}, ensure_ascii=False), flush=True)


def run_full(package_root: Path, run_id: str, output_dir: Path, config: dict[str, Any], expected_hashes: dict[str, str]) -> None:
    validate_config(config)
    configure(package_root, run_id, output_dir, config["input_paths"])
    config = {**config, "expected_input_sha256": expected_hashes}
    execute(config)
