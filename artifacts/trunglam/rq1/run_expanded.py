#!/usr/bin/env python3
"""Run six fixed RQ1 retrieval configurations without changing the run01 lock."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import os
import re
import sys
import traceback
import uuid
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from statistics import mean
from time import perf_counter
from typing import Any


HERE = Path(__file__).resolve().parent
REPO_ROOT = HERE.parents[2]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO_ROOT / "src"))

MATRIX_PATH = HERE / "expanded_method_matrix.json"
TOP_K = 5
RRF_K = 60
BASELINE_METHODS = ["bm25", "tfidf", "dense", "hybrid_bm25_dense_rrf"]
ADDITIONAL_METHOD = "hybrid_bm25_tfidf_dense_rrf"
RERANKER_METHOD = "tfidf_top20_mminilm_rerank_top5"
RERANKER_MODEL = "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"
RERANKER_REVISION = "1427fd652930e4ba29e8149678df786c240d8825"
RERANKER_MAX_LENGTH = 512
RERANKER_CANDIDATE_K = 20
RERANKER_BATCH_SIZE = 8
METHODS = BASELINE_METHODS + [ADDITIONAL_METHOD, RERANKER_METHOD]
engine = None


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def emit_stage(name: str, revision: str | None = None) -> None:
    suffix = f" revision={revision}" if revision else ""
    print(f"RQ1_STAGE {name}{suffix}", flush=True)


def import_full_engine():
    emit_stage("import_dependencies")
    try:
        import full_engine as module  # noqa: E402
    except ModuleNotFoundError as exc:
        missing_module = exc.name if isinstance(exc.name, str) and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]*", exc.name) else "unknown"
        exception_class = type(exc).__name__
        print(f"RQ1_IMPORT_FAILURE missing_module={missing_module} exception={exception_class}", flush=True)
        traceback.print_exc(file=sys.stderr)
        raise SystemExit(1) from None
    return module


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def read_tsv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream, delimiter="\t"))


def safe_file(root: Path, rel: str) -> Path:
    pure = PurePosixPath(rel)
    if pure.is_absolute() or ".." in pure.parts or not pure.parts:
        raise ValueError("dataset manifest contains an unsafe path")
    path = (root / Path(*pure.parts)).resolve()
    if root.resolve() not in path.parents or not path.is_file():
        raise FileNotFoundError("dataset manifest lists a missing or unsafe file")
    return path


def verify_package(root: Path, expected_ref: str, expected_version: int, expected_manifest_sha: str) -> dict[str, Any]:
    root = root.expanduser().resolve()
    manifest_path = root / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError("expected private dataset manifest.json; no dataset fallback is allowed")
    actual_manifest_sha = sha256(manifest_path)
    if actual_manifest_sha != expected_manifest_sha:
        raise ValueError("private dataset manifest SHA-256 mismatch")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("package_id") != "trunglam-rq1-kaggle-private-v1":
        raise ValueError("unexpected private dataset package ID")
    if manifest.get("package_status") != "frozen_run_transfer":
        raise ValueError("private dataset package status mismatch")
    release_path = root / "release.json"
    release = json.loads(release_path.read_text(encoding="utf-8"))
    if release.get("dataset_ref") != expected_ref or release.get("version") != expected_version:
        raise ValueError("private dataset owner/slug/version does not match the notebook pin")
    if release.get("package_id") != manifest["package_id"]:
        raise ValueError("private dataset release/package IDs differ")
    files = manifest.get("files")
    if not isinstance(files, list) or manifest.get("file_count") != len(files):
        raise ValueError("private dataset manifest file list is malformed")
    listed: set[str] = set()
    for entry in files:
        rel = entry.get("path")
        expected = entry.get("sha256")
        if not isinstance(rel, str) or rel in listed or not isinstance(expected, str):
            raise ValueError("private dataset manifest contains duplicate or invalid entries")
        listed.add(rel)
        if sha256(safe_file(root, rel)) != expected:
            raise ValueError("private dataset file hash mismatch")
    return {"root": root, "manifest": manifest, "release": release, "manifest_sha256": actual_manifest_sha,
            "listed_files": listed}


def load_and_validate(package: dict[str, Any], matrix: dict[str, Any]) -> dict[str, Any]:
    root: Path = package["root"]
    paths = {
        "corpus": "corpus.jsonl",
        "queries": "queries.jsonl",
        "population": "run_population.tsv",
        "qrels": "qrels.tsv",
        "bundles": "evidence_bundles.jsonl",
        "overlay": "run_exclusion_overlay.tsv",
        "chunks_manifest": "chunks_manifest.json",
        "split_manifest": "split_manifest.json",
        "baseline_dev": "run01_dev_predictions.jsonl",
        "baseline_test": "run01_test_predictions.jsonl",
        "baseline_metrics": "run01_metrics.json",
        "baseline_selection": "run01_dev_selection.json",
        "baseline_config": "run01_run_config.json",
        "baseline_manifest": "run01_run_manifest.json",
    }
    for path in paths.values():
        if path not in package["listed_files"]:
            raise ValueError("private dataset is missing an RQ1-required file")
    files = {key: safe_file(root, rel) for key, rel in paths.items()}
    data = {
        "docs": read_jsonl(files["corpus"]),
        "queries": read_jsonl(files["queries"]),
        "population": read_tsv(files["population"]),
        "qrel_rows": read_tsv(files["qrels"]),
        "bundle_rows": read_jsonl(files["bundles"]),
        "overlay": read_tsv(files["overlay"]),
        "chunk_manifest": json.loads(files["chunks_manifest"].read_text(encoding="utf-8")),
        "split_manifest": json.loads(files["split_manifest"].read_text(encoding="utf-8")),
        "baseline_dev": read_jsonl(files["baseline_dev"]),
        "baseline_test": read_jsonl(files["baseline_test"]),
        "baseline_metrics": json.loads(files["baseline_metrics"].read_text(encoding="utf-8")),
        "baseline_selection": json.loads(files["baseline_selection"].read_text(encoding="utf-8")),
        "baseline_config": json.loads(files["baseline_config"].read_text(encoding="utf-8")),
        "baseline_manifest": json.loads(files["baseline_manifest"].read_text(encoding="utf-8")),
        "file_hashes": {key: sha256(path) for key, path in files.items()},
    }
    docs = data["docs"]
    queries = data["queries"]
    population = data["population"]
    corpus_ids = [row.get("_id") for row in docs]
    corpus_id_set = set(corpus_ids)
    page_ids = {row.get("metadata", {}).get("source_page_id") for row in docs}
    if len(corpus_ids) != 619 or len(corpus_id_set) != 619 or len(page_ids) != 119:
        raise ValueError("locked RQ1 corpus dimensions do not match 119 pages / 619 chunks")
    if data["chunk_manifest"].get("documents") != 119 or data["chunk_manifest"].get("chunks") != 619:
        raise ValueError("chunk manifest dimensions mismatch")
    if sha256(files["corpus"]) != matrix["snapshot"]["corpus_sha256"]:
        raise ValueError("locked corpus hash mismatch")
    snapshot = package["manifest"].get("source_snapshot", {})
    source_hash_keys = {
        "source_gt_sha256": "source_gt_sha256_not_transferred",
        "source_documents_sha256_not_transferred": "source_documents_sha256_not_transferred",
        "queries_sha256": "query_only_sha256",
        "run_population_sha256": "run_population_sha256",
        "qrels_sha256": "qrels_sha256",
        "evidence_bundles_sha256": "evidence_bundles_sha256",
        "run_exclusion_overlay_sha256": "run_exclusion_overlay_sha256",
    }
    for expected_key, manifest_key in source_hash_keys.items():
        if snapshot.get(manifest_key) != matrix["snapshot"][expected_key]:
            raise ValueError("dataset source snapshot hash differs from the locked RQ1 manifest")
    if data["chunk_manifest"].get("corpus_sha256") != matrix["snapshot"]["corpus_sha256"]:
        raise ValueError("chunk manifest references a different corpus hash")
    if sha256(files["chunks_manifest"]) != matrix["snapshot"]["chunks_manifest_sha256"]:
        raise ValueError("chunk-manifest SHA-256 mismatch")
    if sha256(files["split_manifest"]) != matrix["snapshot"]["split_manifest_sha256"]:
        raise ValueError("split-manifest SHA-256 mismatch")
    if sha256(files["queries"]) != matrix["snapshot"]["queries_sha256"]:
        raise ValueError("query-only SHA-256 mismatch")
    if sha256(files["population"]) != matrix["snapshot"]["run_population_sha256"]:
        raise ValueError("run-population SHA-256 mismatch")
    if sha256(files["qrels"]) != matrix["snapshot"]["qrels_sha256"]:
        raise ValueError("qrels SHA-256 mismatch")
    if sha256(files["bundles"]) != matrix["snapshot"]["evidence_bundles_sha256"]:
        raise ValueError("evidence-bundle SHA-256 mismatch")
    if sha256(files["overlay"]) != matrix["snapshot"]["run_exclusion_overlay_sha256"]:
        raise ValueError("run-exclusion overlay SHA-256 mismatch")
    chunking = {
        (row["metadata"].get("chunk_strategy"), row["metadata"].get("chunk_size_chars"), row["metadata"].get("chunk_overlap_chars"))
        for row in docs
    }
    if chunking != {("sentence", 600, 0)}:
        raise ValueError("chunker differs from the locked RQ1 snapshot")

    population_by_id = {row["query_id"]: row for row in population}
    query_by_id = {row["query_id"]: row for row in queries}
    if len(population_by_id) != 346 or len(query_by_id) != 346 or set(population_by_id) != set(query_by_id):
        raise ValueError("query-only package population must be exactly the 346 scored IDs")
    if any(set(row) != {"query_id", "text", "group_id", "split"} for row in queries):
        raise ValueError("query-only rows must not contain answer/reference fields")
    if any(not isinstance(row["text"], str) or not row["text"] for row in queries):
        raise ValueError("query-only rows contain empty text")
    for qid, row in query_by_id.items():
        pop = population_by_id[qid]
        if (row["split"], row["group_id"]) != (pop["split"], pop["group_id"]):
            raise ValueError("query/group/split labels differ from run population")
    counts = dict(Counter(row["split"] for row in population))
    if counts != {"dev": 274, "test": 72}:
        raise ValueError("split population must remain 274 dev / 72 test")
    excluded = {row["query_id"] for row in data["overlay"] if row.get("exclude_from_run", "").lower() == "true"}
    if len(excluded) != 4 or excluded & set(population_by_id):
        raise ValueError("run-only exclusion overlay must hold four separate IDs outside the scored population")

    qrels: dict[str, set[str]] = {}
    qrel_pairs: set[tuple[str, str]] = set()
    for row in data["qrel_rows"]:
        if int(row["score"]) <= 0:
            continue
        pair = (row["query_id"], row["corpus_id"])
        if pair in qrel_pairs:
            raise ValueError("duplicate qrel pair")
        qrel_pairs.add(pair)
        qrels.setdefault(pair[0], set()).add(pair[1])
    bundles = {row["query_id"]: row for row in data["bundle_rows"]}
    if len(qrel_pairs) != 432 or set(qrels) != set(population_by_id) or set(bundles) != set(population_by_id):
        raise ValueError("qrels/evidence IDs do not match the locked run population")
    evidence: dict[str, list[set[str]]] = {}
    for qid, row in bundles.items():
        if row["split"] != population_by_id[qid]["split"] or row["group_id"] != population_by_id[qid]["group_id"]:
            raise ValueError("evidence bundle split/group differs from run population")
        sets = [set(bundle) for bundle in row["sufficient_evidence_sets"]]
        if not sets or any(not bundle for bundle in sets):
            raise ValueError("empty evidence bundle")
        union = set.union(*sets)
        if union != qrels[qid] or not union <= corpus_id_set:
            raise ValueError("qrels/evidence bundle/corpus chunk IDs do not agree")
        evidence[qid] = sets

    multi_by_split = {
        split: sum(any(len(bundle) > 1 for bundle in evidence[qid]) for qid, row in population_by_id.items() if row["split"] == split)
        for split in ("dev", "test")
    }
    if multi_by_split != {"dev": 32, "test": 7}:
        raise ValueError("multi-chunk counts differ from locked run01")
    if data["baseline_manifest"].get("run_id") != matrix["source_run_id"] or data["baseline_manifest"].get("status") != "completed":
        raise ValueError("frozen run01 reference manifest is missing or mismatched")
    if data["baseline_selection"].get("selected_on_dev") != "tfidf":
        raise ValueError("run01 TF-IDF dev selection was not preserved")
    if data["baseline_manifest"].get("input_sha256", {}).get("corpus.jsonl") != matrix["snapshot"]["corpus_sha256"]:
        raise ValueError("run01 baseline references a different corpus")
    if data["baseline_manifest"].get("input_sha256", {}).get("trunglam-gt-neutral-style.json") != matrix["snapshot"]["source_gt_sha256"]:
        raise ValueError("run01 baseline references a different source GT snapshot")
    source_input_hashes = data["baseline_manifest"].get("input_sha256", {})
    if source_input_hashes.get("documents.jsonl") != matrix["snapshot"]["source_documents_sha256_not_transferred"]:
        raise ValueError("run01 baseline source document index hash differs")
    for key, expected in (
        ("qrels.tsv", matrix["snapshot"]["qrels_sha256"]),
        ("evidence_bundles.jsonl", matrix["snapshot"]["evidence_bundles_sha256"]),
        ("run_population.tsv", matrix["snapshot"]["run_population_sha256"]),
        ("run_exclusion_overlay.tsv", matrix["snapshot"]["run_exclusion_overlay_sha256"]),
        ("chunks-600-manifest.json", matrix["snapshot"]["chunks_manifest_sha256"]),
        ("split-manifest.json", matrix["snapshot"]["split_manifest_sha256"]),
    ):
        if source_input_hashes.get(key) != expected:
            raise ValueError("run01 baseline reference input hashes do not match the locked snapshot")
    if data["split_manifest"].get("source_gt", {}).get("sha256") != matrix["snapshot"]["source_gt_sha256"]:
        raise ValueError("split manifest references a different GT snapshot")
    if data["split_manifest"].get("source_corpus", {}).get("sha256") != matrix["snapshot"]["corpus_sha256"]:
        raise ValueError("split manifest references a different corpus snapshot")
    if sha256(files["baseline_manifest"]) != snapshot.get("source_run_manifest_sha256"):
        raise ValueError("run01 reference manifest SHA-256 mismatch")
    if len(data["baseline_test"]) != 72 * 4 or len(data["baseline_dev"]) != 274 * 4:
        raise ValueError("run01 reference prediction rows are incomplete")
    for prediction in data["baseline_dev"] + data["baseline_test"]:
        qid = prediction["query_id"]
        if qid not in query_by_id or query_by_id[qid]["text"] != prediction["query_text"]:
            raise ValueError("query-only text differs from the frozen run01 baseline query")
        if prediction["split"] != query_by_id[qid]["split"]:
            raise ValueError("run01 baseline query split differs from query-only assignment")

    data.update({
        "query_by_id": query_by_id,
        "population_by_id": population_by_id,
        "corpus_by_id": {row["_id"]: row for row in docs},
        "qrels": qrels,
        "evidence": evidence,
        "split_queries": {
            split: [query_by_id[row["query_id"]] for row in population if row["split"] == split]
            for split in ("dev", "test")
        },
        "multi_by_split": multi_by_split,
        "validation_counts": {"pages": 119, "chunks": 619, "dev": 274, "test": 72,
                              "qrel_pairs": 432, "evidence_bundles": 346,
                              "single_dev": 242, "multi_dev": 32, "single_test": 65, "multi_test": 7,
                              "answerability_rows_transferred": 0},
    })
    return data


def three_way_rrf(bm25: dict[str, list[str]], bm25_positive: dict[str, int],
                  tfidf: dict[str, list[str]], tfidf_positive: dict[str, int],
                  dense: dict[str, list[str]], qids: list[str]) -> tuple[dict[str, list[str]], dict[str, dict[str, float]]]:
    rankings: dict[str, list[str]] = {}
    score_maps: dict[str, dict[str, float]] = {}
    for qid in qids:
        scores: dict[str, float] = {}
        for ranked, positive_count in ((bm25[qid], bm25_positive[qid]), (tfidf[qid], tfidf_positive[qid])):
            for rank, chunk_id in enumerate(ranked[:positive_count], start=1):
                scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (RRF_K + rank)
        for rank, chunk_id in enumerate(dense[qid], start=1):
            scores[chunk_id] = scores.get(chunk_id, 0.0) + 1.0 / (RRF_K + rank)
        ranked = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
        rankings[qid] = [chunk_id for chunk_id, _ in ranked]
        score_maps[qid] = {chunk_id: float(score) for chunk_id, score in ranked[:TOP_K]}
    return rankings, score_maps


def rerank_tfidf_top20(tfidf_rankings: dict[str, list[str]], docs: list[dict[str, Any]],
                       queries: list[dict[str, Any]], evidence_by_query: dict[str, list[set[str]]],
                       cross_encoder: Any) -> tuple[dict[str, list[str]], dict[str, list[str]], dict[str, float], float]:
    started = perf_counter()
    docs_by_id = {row["_id"]: row for row in docs}
    candidate_pools: dict[str, list[str]] = {}
    pairs: list[tuple[str, str]] = []
    pair_slices: dict[str, tuple[int, int]] = {}
    candidate_sufficiency: dict[str, float] = {}
    for query in queries:
        qid = query["query_id"]
        candidate_ids = tfidf_rankings[qid][:RERANKER_CANDIDATE_K]
        if not candidate_ids or any(chunk_id not in docs_by_id for chunk_id in candidate_ids):
            raise ValueError("TF-IDF candidate list is empty or contains an unknown chunk ID")
        candidate_pools[qid] = candidate_ids
        start = len(pairs)
        pairs.extend((query["text"], docs_by_id[chunk_id]["text"]) for chunk_id in candidate_ids)
        pair_slices[qid] = (start, len(pairs))
        candidate_set = set(candidate_ids)
        candidate_sufficiency[qid] = float(any(bundle <= candidate_set for bundle in evidence_by_query[qid]))

    raw_scores = cross_encoder.predict(pairs, batch_size=RERANKER_BATCH_SIZE,
                                       show_progress_bar=False, convert_to_numpy=True)
    if hasattr(raw_scores, "tolist"):
        raw_scores = raw_scores.tolist()
    if raw_scores and isinstance(raw_scores[0], list):
        if any(len(row) != 1 for row in raw_scores):
            raise ValueError("CrossEncoder must return one scalar relevance score per candidate")
        raw_scores = [row[0] for row in raw_scores]
    if len(raw_scores) != len(pairs) or not all(math.isfinite(float(score)) for score in raw_scores):
        raise ValueError("CrossEncoder returned invalid candidate scores")

    rankings: dict[str, list[str]] = {}
    for qid, (start, end) in pair_slices.items():
        candidate_ids = candidate_pools[qid]
        candidate_scores = raw_scores[start:end]
        reranked = [candidate_ids[index] for index in sorted(
            range(len(candidate_ids)), key=lambda index: -float(candidate_scores[index]))
        ]
        candidate_set = set(candidate_ids)
        rankings[qid] = reranked + [chunk_id for chunk_id in tfidf_rankings[qid] if chunk_id not in candidate_set]
    rerank_seconds = perf_counter() - started
    return rankings, candidate_pools, candidate_sufficiency, rerank_seconds


def summarize_split(rankings: dict[str, dict[str, list[str]]], data: dict[str, Any], split: str,
                    candidate_pools: dict[str, list[str]],
                    candidate_sufficiency: dict[str, float]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    rows = data["split_queries"][split]
    groups = {
        "all": rows,
        "single_chunk": [row for row in rows if not any(len(bundle) > 1 for bundle in data["evidence"][row["query_id"]])],
        "multi_chunk": [row for row in rows if any(len(bundle) > 1 for bundle in data["evidence"][row["query_id"]])],
    }
    summaries: dict[str, Any] = {}
    predictions: list[dict[str, Any]] = []
    for method in METHODS:
        summaries[method] = {}
        for group_name, group_rows in groups.items():
            per_query = [engine.query_metrics(rankings[method][row["query_id"]], data["qrels"][row["query_id"]], data["evidence"][row["query_id"]]) for row in group_rows]
            summaries[method][group_name] = {"n": len(group_rows)}
            for metric in ("recall@5", "mrr@5", "ndcg@5", "full_evidence@5"):
                summaries[method][group_name][metric] = mean(row[metric] for row in per_query) if per_query else None
            if method == RERANKER_METHOD:
                summaries[method][group_name]["candidate_full_evidence@20"] = (
                    mean(candidate_sufficiency[row["query_id"]] for row in group_rows) if group_rows else None
                )
        for row in rows:
            qid = row["query_id"]
            multi = any(len(bundle) > 1 for bundle in data["evidence"][qid])
            prediction = {
                "run_id": "",  # filled after the run ID is allocated
                "split": split,
                "method": method,
                "query_id": qid,
                "group_id": row["group_id"],
                "evidence_pattern": "multi_chunk" if multi else "single_chunk",
                "sufficient_evidence_sets": [sorted(bundle) for bundle in data["evidence"][qid]],
                "top5_chunk_ids": rankings[method][qid][:TOP_K],
                "metrics": engine.query_metrics(rankings[method][qid], data["qrels"][qid], data["evidence"][qid]),
            }
            if method == RERANKER_METHOD:
                prediction["candidate_top20_chunk_ids"] = candidate_pools[qid]
                prediction["candidate_full_evidence@20"] = candidate_sufficiency[qid]
            predictions.append(prediction)
    return summaries, predictions


def method_latency_ms_per_query(stage_seconds: dict[str, float], query_count: int) -> dict[str, float]:
    if query_count < 1:
        return {method: 0.0 for method in METHODS}
    per_query_ms = lambda seconds: round(seconds * 1000 / query_count, 3)
    bm25, tfidf, dense = (stage_seconds[name] for name in ("bm25", "tfidf", "dense"))
    return {
        "bm25": per_query_ms(bm25),
        "tfidf": per_query_ms(tfidf),
        "dense": per_query_ms(dense),
        "hybrid_bm25_dense_rrf": per_query_ms(bm25 + dense + stage_seconds["hybrid_fusion"]),
        ADDITIONAL_METHOD: per_query_ms(bm25 + tfidf + dense + stage_seconds["three_way_fusion"]),
        RERANKER_METHOD: per_query_ms(tfidf + stage_seconds["cross_encoder_rerank"]),
    }


def probe_encoder(model: Any) -> None:
    emit_stage("encoder_probe")
    probe = model.encode(["synthetic RQ1 encoder probe"], normalize_embeddings=True,
                         convert_to_numpy=True, show_progress_bar=False)
    if probe.ndim != 2 or probe.shape[0] != 1 or probe.shape[1] == 0 or not all(
            math.isfinite(float(value)) for value in probe[0]):
        raise RuntimeError("synthetic encoder probe returned an invalid embedding")
    emit_stage("encoder_probe_ok")


def probe_reranker(cross_encoder: Any) -> None:
    emit_stage("reranker_probe", RERANKER_REVISION)
    scores = cross_encoder.predict(
        [("synthetic RQ1 query probe", "synthetic RQ1 passage probe")],
        batch_size=RERANKER_BATCH_SIZE, show_progress_bar=False, convert_to_numpy=True,
    )
    if hasattr(scores, "tolist"):
        scores = scores.tolist()
    if not isinstance(scores, list) or len(scores) != 1:
        raise RuntimeError("synthetic reranker probe returned an invalid score shape")
    score = scores[0]
    if isinstance(score, (list, tuple)):
        if len(score) != 1:
            raise RuntimeError("synthetic reranker probe returned an invalid score shape")
        score = score[0]
    try:
        finite = math.isfinite(float(score))
    except (TypeError, ValueError, OverflowError):
        finite = False
    if not finite:
        raise RuntimeError("synthetic reranker probe returned a non-finite score")
    emit_stage("reranker_probe_ok", RERANKER_REVISION)


class SyntheticEncoder:
    """Deterministic fixture that exercises the pinned encoder probe contract."""

    def encode(self, sentences, *, normalize_embeddings, convert_to_numpy, show_progress_bar):
        assert len(sentences) == 1 and normalize_embeddings and convert_to_numpy and not show_progress_bar
        import numpy as np

        return np.asarray([[0.25, -0.5, 0.75]], dtype=np.float32)


class SyntheticCrossEncoder:
    """Deterministic fixture that exercises candidate scoring without loading a model."""

    def predict(self, pairs, *, batch_size, show_progress_bar, convert_to_numpy):
        assert batch_size == RERANKER_BATCH_SIZE and not show_progress_bar and convert_to_numpy
        return [2.0 if text.endswith("passage 02") else 1.0 if text.endswith("passage 17") else 0.0
                for _, text in pairs]


def main() -> None:
    global engine
    parser = argparse.ArgumentParser()
    parser.add_argument("--smoke", action="store_true", help="import the full engine and exercise six-method plumbing on synthetic rows")
    parser.add_argument("--probe-only", action="store_true", help="load pinned models and validate synthetic inputs before any dataset access")
    parser.add_argument("--dataset-root", type=Path)
    parser.add_argument("--expected-dataset-ref")
    parser.add_argument("--expected-dataset-version", type=int)
    parser.add_argument("--expected-manifest-sha256")
    parser.add_argument("--preflight-only", action="store_true", help="verify the pinned private package and exit before retrieval/model loading")
    parser.add_argument("--output-root", type=Path, default=Path("/kaggle/working/trunglam-rq1-runs"))
    args = parser.parse_args()

    if args.probe_only:
        try:
            engine = import_full_engine()
            from sentence_transformers import CrossEncoder, SentenceTransformer  # noqa: E402
            model = SentenceTransformer(engine.MODEL_NAME, revision=engine.MODEL_REVISION,
                                       device="cpu", local_files_only=False)
            probe_encoder(model)
            reranker = CrossEncoder(RERANKER_MODEL, revision=RERANKER_REVISION,
                                    max_length=RERANKER_MAX_LENGTH, device="cpu", local_files_only=False)
            probe_reranker(reranker)
        except SystemExit:
            raise
        except Exception as exc:
            exception_class = type(exc).__name__
            missing_module = getattr(exc, "name", None) if isinstance(exc, ModuleNotFoundError) else None
            if not isinstance(missing_module, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_.]*", missing_module):
                missing_module = "unknown" if isinstance(exc, ModuleNotFoundError) else None
            suffix = f" missing_module={missing_module}" if missing_module else ""
            print(f"RQ1_PROBE_FAILURE exception={exception_class}{suffix}", flush=True)
            traceback.print_exc(file=sys.stderr)
            raise SystemExit(1) from None
        print("RQ1_PROBE_OK", flush=True)
        return

    if args.smoke:
        smoke_engine = import_full_engine()
        engine = smoke_engine
        probe_encoder(SyntheticEncoder())
        probe_reranker(SyntheticCrossEncoder())
        qids = ["SYN-Q-01"]
        bm25 = {qids[0]: ["SYN-C02", "SYN-C01", "SYN-C03"]}
        tfidf = {qids[0]: ["SYN-C01", "SYN-C03", "SYN-C02"]}
        dense = {qids[0]: ["SYN-C03", "SYN-C01", "SYN-C02"]}
        ranking, _ = three_way_rrf(
            bm25, {qids[0]: 2}, tfidf, {qids[0]: 2}, dense, qids,
        )
        if len(ranking[qids[0]]) != 3 or set(ranking[qids[0]]) != {"SYN-C01", "SYN-C02", "SYN-C03"}:
            raise ValueError("synthetic three-way RRF smoke failed")
        docs = [{"_id": f"SYN-C{index:02d}", "text": f"synthetic query passage {index:02d}"}
                for index in range(22)]
        queries = [{"query_id": "SYN-Q-01", "text": "synthetic query"}]
        tfidf, _, _, _ = smoke_engine.tfidf_rank(docs, queries)
        evidence = {"SYN-Q-01": [{"SYN-C02", "SYN-C17"}]}
        reranked, pools, candidate_ok, _ = rerank_tfidf_top20(
            tfidf, docs, queries, evidence, SyntheticCrossEncoder(),
        )
        if len(pools["SYN-Q-01"]) != RERANKER_CANDIDATE_K or candidate_ok["SYN-Q-01"] != 1.0:
            raise ValueError("synthetic reranker candidate-pool smoke failed")
        if reranked["SYN-Q-01"][0] != "SYN-C02" or not evidence["SYN-Q-01"][0] <= set(reranked["SYN-Q-01"][:TOP_K]):
            raise ValueError("synthetic reranker ranking smoke failed")
        synthetic_data = {
            "split_queries": {"dev": [{"query_id": "SYN-Q-01", "group_id": "SYN-G-01",
                                         "evidence_pattern": "multi_chunk",
                                         "sufficient_evidence_sets": [sorted(evidence["SYN-Q-01"])],
                                         "qrel_chunk_ids": sorted(evidence["SYN-Q-01"][0])}], "test": []},
            "evidence": evidence,
            "qrels": {"SYN-Q-01": evidence["SYN-Q-01"][0]},
        }
        synthetic_summaries, _ = summarize_split(
            {method: reranked for method in METHODS}, synthetic_data, "dev", pools, candidate_ok,
        )
        candidate_metric = synthetic_summaries[RERANKER_METHOD]["all"]["candidate_full_evidence@20"]
        if candidate_metric != 1.0:
            raise ValueError("synthetic candidate sufficiency metric smoke failed")
        synthetic_latency = method_latency_ms_per_query({
            "bm25": 1.0, "tfidf": 2.0, "dense": 3.0, "hybrid_fusion": 0.1,
            "three_way_fusion": 0.2, "cross_encoder_rerank": 0.5,
        }, 1)
        if synthetic_latency[RERANKER_METHOD] != 2500.0:
            raise ValueError("synthetic reranker latency aggregation smoke failed")
        print(json.dumps({"status": "smoke_ok", "methods": METHODS,
                          "synthetic_candidate_k": len(pools["SYN-Q-01"]), "synthetic_top_k": TOP_K,
                          "synthetic_candidate_full_evidence@20": candidate_metric,
                          "source_data_loaded": False}), flush=True)
        return
    if not all((args.dataset_root, args.expected_dataset_ref, args.expected_dataset_version, args.expected_manifest_sha256)):
        parser.error("full mode requires dataset root, exact dataset ref, version, and manifest SHA-256; there is no dataset fallback")

    matrix = json.loads(MATRIX_PATH.read_text(encoding="utf-8"))
    if METHODS != [row["id"] for row in matrix["control_methods"] + matrix["additional_methods"]]:
        raise ValueError("method matrix and implementation order differ")
    emit_stage("package_preflight")
    package = verify_package(args.dataset_root, args.expected_dataset_ref, args.expected_dataset_version, args.expected_manifest_sha256)
    data = load_and_validate(package, matrix)
    print("PREFLIGHT_OK " + json.dumps({**data["validation_counts"], "manifest_sha256": package["manifest_sha256"]}), flush=True)
    if args.preflight_only:
        print(json.dumps({"status": "preflight_ok", "retrieval_started": False, "model_loaded": False}), flush=True)
        return

    engine = import_full_engine()
    from sentence_transformers import CrossEncoder, SentenceTransformer  # noqa: E402
    if engine.RRF_K != RRF_K:
        raise ValueError("expanded RRF k differs from the locked run01 control value")

    run_id = "trunglam-rq1-kaggle-expanded-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:8]
    output_dir = args.output_root.expanduser().resolve() / run_id
    output_dir.mkdir(parents=True, exist_ok=False)
    config = {
        "run_id": run_id,
        "profile": matrix["run_profile"],
        "source_run_id": matrix["source_run_id"],
        "dataset_ref": args.expected_dataset_ref,
        "dataset_version": args.expected_dataset_version,
        "dataset_manifest_sha256": package["manifest_sha256"],
        "source_snapshot": package["manifest"]["source_snapshot"],
        "methods": METHODS,
        "method_matrix_sha256": sha256(MATRIX_PATH),
        "chunker": matrix["shared"]["chunker"],
        "top_k": TOP_K,
        "selection": matrix["shared"]["selection"],
        "test_status": "seen_test_diagnostic",
        "test_was_used_for_selection": False,
    }
    write_json(output_dir / "run_config.json", config)
    started = now()
    write_json(output_dir / "run_started.json", {"run_id": run_id, "status": "running", "started_at_utc": started})

    emit_stage("import_torch")
    import torch

    thread_count = min(4, len(os.sched_getaffinity(0))) if hasattr(os, "sched_getaffinity") else min(4, os.cpu_count() or 1)
    torch.set_num_threads(thread_count)
    emit_stage("load_encoder_revision", engine.MODEL_REVISION)
    model = SentenceTransformer(engine.MODEL_NAME, revision=engine.MODEL_REVISION, device="cpu", local_files_only=False)
    model.max_seq_length = engine.MAX_SEQ_LENGTH
    emit_stage("encoder_loaded", engine.MODEL_REVISION)
    probe_encoder(model)

    emit_stage("load_reranker_revision", RERANKER_REVISION)
    reranker_load_started = perf_counter()
    reranker = CrossEncoder(RERANKER_MODEL, revision=RERANKER_REVISION, max_length=RERANKER_MAX_LENGTH,
                            device="cpu", local_files_only=False)
    reranker_model_load_seconds = perf_counter() - reranker_load_started
    emit_stage("reranker_loaded", RERANKER_REVISION)
    probe_reranker(reranker)

    all_rankings: dict[str, dict[str, dict[str, list[str]]]] = {}
    all_scores: dict[str, dict[str, dict[str, dict[str, float]]]] = {}
    candidate_pools_by_split: dict[str, dict[str, list[str]]] = {}
    candidate_sufficiency_by_split: dict[str, dict[str, float]] = {}
    timings_by_split: dict[str, dict[str, float]] = {}
    dense_doc_vectors = None
    warnings: list[dict[str, Any]] = []
    method_config = json.loads(MATRIX_PATH.read_text(encoding="utf-8"))

    # Dev is the only split used for configuration selection.
    for split in ("dev",):
        queries = data["split_queries"][split]
        stage_timings: dict[str, float] = {}
        emit_stage("bm25_dev")
        stage_started = perf_counter()
        bm25, bm25_scores, bm25_positive = engine.bm25_rank(data["docs"], queries)
        stage_timings["bm25"] = perf_counter() - stage_started
        emit_stage("tfidf_dev")
        stage_started = perf_counter()
        tfidf, tfidf_scores, tfidf_positive, _ = engine.tfidf_rank(data["docs"], queries)
        stage_timings["tfidf"] = perf_counter() - stage_started
        emit_stage("dense_encode_dev")
        stage_started = perf_counter()
        dense, dense_scores, dense_doc_vectors, dense_config = engine.encode_dense(model, data["docs"], queries)
        stage_timings["dense"] = perf_counter() - stage_started
        emit_stage("rrf_dev")
        stage_started = perf_counter()
        hybrid, hybrid_scores = engine.rrf_rank(bm25, bm25_positive, dense, [row["query_id"] for row in queries])
        stage_timings["hybrid_fusion"] = perf_counter() - stage_started
        stage_started = perf_counter()
        three_way, three_way_scores = three_way_rrf(bm25, bm25_positive, tfidf, tfidf_positive, dense, [row["query_id"] for row in queries])
        stage_timings["three_way_fusion"] = perf_counter() - stage_started
        emit_stage("tfidf_rerank_dev", RERANKER_REVISION)
        reranked, candidate_pools, candidate_sufficiency, stage_timings["cross_encoder_rerank"] = rerank_tfidf_top20(
            tfidf, data["docs"], queries, data["evidence_by_query"], reranker,
        )
        all_rankings[split] = {
            "bm25": bm25, "tfidf": tfidf, "dense": dense,
            "hybrid_bm25_dense_rrf": hybrid, ADDITIONAL_METHOD: three_way, RERANKER_METHOD: reranked,
        }
        all_scores[split] = {
            "bm25": bm25_scores, "tfidf": tfidf_scores, "dense": dense_scores,
            "hybrid_bm25_dense_rrf": hybrid_scores, ADDITIONAL_METHOD: three_way_scores,
        }
        candidate_pools_by_split[split] = candidate_pools
        candidate_sufficiency_by_split[split] = candidate_sufficiency
        timings_by_split[split] = stage_timings
        for method, positive_counts in (("bm25", bm25_positive), ("tfidf", tfidf_positive)):
            for qid, count in positive_counts.items():
                if count < TOP_K:
                    warnings.append({"split": split, "method": method, "query_id": qid,
                                     "warning": "fewer_than_5_positive_score_matches; zero-score fallback remains chunk-ID ordered",
                                     "positive_score_matches": count})
    dev_metrics, dev_predictions = summarize_split(
        all_rankings["dev"], data, "dev", candidate_pools_by_split["dev"],
        candidate_sufficiency_by_split["dev"],
    )
    selection_order = {method: index for index, method in enumerate(METHODS)}
    emit_stage("dev_selection_lock")
    selected = sorted(METHODS, key=lambda method: (
        -dev_metrics[method]["all"]["full_evidence@5"],
        -dev_metrics[method]["all"]["ndcg@5"],
        -dev_metrics[method]["all"]["mrr@5"],
        selection_order[method],
    ))[0]
    selection_lock = {
        "run_id": run_id,
        "selected_on_dev": selected,
        "selection_metric": "macro full_evidence@5",
        "tie_break": ["macro ndcg@5", "macro mrr@5", "fixed method order"],
        "dev_metrics": dev_metrics,
        "locked_at_utc": now(),
        "test_status": "seen_test_diagnostic; not used for selection",
    }
    write_json(output_dir / "dev_selection.json", selection_lock)
    print("DEV_SELECTION_LOCKED " + json.dumps({"run_id": run_id, "selected_on_dev": selected}, ensure_ascii=False), flush=True)

    # The test split was already scored in run01; this pass is explicitly diagnostic.
    queries = data["split_queries"]["test"]
    stage_timings = {}
    emit_stage("bm25_test")
    stage_started = perf_counter()
    bm25, bm25_scores, bm25_positive = engine.bm25_rank(data["docs"], queries)
    stage_timings["bm25"] = perf_counter() - stage_started
    emit_stage("tfidf_test")
    stage_started = perf_counter()
    tfidf, tfidf_scores, tfidf_positive, _ = engine.tfidf_rank(data["docs"], queries)
    stage_timings["tfidf"] = perf_counter() - stage_started
    emit_stage("dense_encode_test")
    stage_started = perf_counter()
    dense, dense_scores = engine.encode_dense_queries(model, data["docs"], dense_doc_vectors, queries)
    stage_timings["dense"] = perf_counter() - stage_started
    emit_stage("rrf_test")
    stage_started = perf_counter()
    hybrid, hybrid_scores = engine.rrf_rank(bm25, bm25_positive, dense, [row["query_id"] for row in queries])
    stage_timings["hybrid_fusion"] = perf_counter() - stage_started
    stage_started = perf_counter()
    three_way, three_way_scores = three_way_rrf(bm25, bm25_positive, tfidf, tfidf_positive, dense, [row["query_id"] for row in queries])
    stage_timings["three_way_fusion"] = perf_counter() - stage_started
    emit_stage("tfidf_rerank_test", RERANKER_REVISION)
    reranked, candidate_pools, candidate_sufficiency, stage_timings["cross_encoder_rerank"] = rerank_tfidf_top20(
        tfidf, data["docs"], queries, data["evidence_by_query"], reranker,
    )
    all_rankings["test"] = {"bm25": bm25, "tfidf": tfidf, "dense": dense,
                             "hybrid_bm25_dense_rrf": hybrid, ADDITIONAL_METHOD: three_way,
                             RERANKER_METHOD: reranked}
    all_scores["test"] = {"bm25": bm25_scores, "tfidf": tfidf_scores, "dense": dense_scores,
                           "hybrid_bm25_dense_rrf": hybrid_scores, ADDITIONAL_METHOD: three_way_scores}
    candidate_pools_by_split["test"] = candidate_pools
    candidate_sufficiency_by_split["test"] = candidate_sufficiency
    timings_by_split["test"] = stage_timings
    for method, positive_counts in (("bm25", bm25_positive), ("tfidf", tfidf_positive)):
        for qid, count in positive_counts.items():
            if count < TOP_K:
                warnings.append({"split": "test", "method": method, "query_id": qid,
                                 "warning": "fewer_than_5_positive_score_matches; zero-score fallback remains chunk-ID ordered",
                                 "positive_score_matches": count})
    test_metrics, test_predictions = summarize_split(
        all_rankings["test"], data, "test", candidate_pools_by_split["test"],
        candidate_sufficiency_by_split["test"],
    )
    predictions = dev_predictions + test_predictions
    for row in predictions:
        row["run_id"] = run_id
    (output_dir / "predictions.jsonl").write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in predictions), encoding="utf-8")
    write_json(output_dir / "warnings.json", warnings)

    baseline_metrics = data["baseline_metrics"]["splits"]
    comparison = {}
    for split, results in (("dev", dev_metrics), ("test", test_metrics)):
        comparison[split] = {}
        for method in BASELINE_METHODS:
            comparison[split][method] = {
                metric: round(results[method]["all"][metric] - baseline_metrics[split][method]["all"][metric], 12)
                for metric in ("recall@5", "mrr@5", "ndcg@5", "full_evidence@5")
            }

    multi_test_ids = sorted(row["query_id"] for row in data["split_queries"]["test"]
                            if any(len(bundle) > 1 for bundle in data["evidence"][row["query_id"]]))
    metrics = {
        "run_id": run_id,
        "status": "completed",
        "started_at_utc": started,
        "completed_at_utc": now(),
        "methods": METHODS,
        "selected_on_dev": selected,
        "selection_metric": "macro full_evidence@5; tie-break macro nDCG@5 then MRR@5 then fixed method order",
        "split_counts": {"dev": 274, "test": 72},
        "test_status": "seen_test_diagnostic",
        "test_used_for_selection": False,
        "test_multi_chunk_ids": multi_test_ids,
        "splits": {"dev": dev_metrics, "test": test_metrics},
        "latency_ms_per_query": {
            split: method_latency_ms_per_query(timings_by_split[split], len(data["split_queries"][split]))
            for split in ("dev", "test")
        },
        "timings_seconds_by_split": timings_by_split,
        "reranker_model_load_seconds_excluded_from_retrieval_latency": round(reranker_model_load_seconds, 3),
        "latency_definition": "Per-method split-stage wall time divided by query count; shared index/encode work is amortized; model loading excluded. TF-IDF reranker includes the TF-IDF stage plus candidate assembly and CrossEncoder scoring.",
        "run01_control_deltas": comparison,
        "configuration": {
            "chunker": method_config["shared"]["chunker"],
            "top_k": TOP_K,
            "bm25": {"k1": engine.BM25_K1, "b": engine.BM25_B},
            "tfidf": {"ngram_range": [1, 2], "sublinear_tf": True, "norm": "l2", "fit_on": "corpus chunks only"},
            "dense": {"model": engine.MODEL_NAME, "revision": engine.MODEL_REVISION, "device": "cpu",
                      "max_sequence_length": engine.MAX_SEQ_LENGTH, "normalize_embeddings": True, "batch_size": 8,
                      "similarity": "dot product on normalized embeddings"},
            "hybrid_bm25_dense_rrf": {"rrf_k": RRF_K, "inputs": "positive BM25 plus full dense", "weights": [1, 1]},
            ADDITIONAL_METHOD: {"rrf_k": RRF_K, "inputs": "positive BM25, positive TF-IDF, full dense", "weights": [1, 1, 1]},
            RERANKER_METHOD: {"candidate_retriever": "TF-IDF", "candidate_k": RERANKER_CANDIDATE_K,
                              "model": RERANKER_MODEL, "revision": RERANKER_REVISION,
                              "max_pair_tokens": RERANKER_MAX_LENGTH, "device": "cpu",
                              "batch_size": RERANKER_BATCH_SIZE, "tie_break": "preserve TF-IDF candidate order",
                              "latency_excludes_model_load": True},
        },
        "warnings": {"lexical_zero_score_warnings": len(warnings), "runtime_errors": 0},
        "integrity": {"dataset_ref": args.expected_dataset_ref, "dataset_version": args.expected_dataset_version,
                      "dataset_manifest_sha256": package["manifest_sha256"], "file_sha256": data["file_hashes"]},
    }
    if len(multi_test_ids) != 7:
        raise ValueError("test multi-chunk count changed; refusing to report results")
    emit_stage("write_metrics")
    write_json(output_dir / "metrics.json", metrics)
    write_report(output_dir / "report.md", metrics)
    output_names = ["run_config.json", "run_started.json", "dev_selection.json", "predictions.jsonl",
                    "warnings.json", "metrics.json", "report.md"]
    run_manifest = {
        "run_id": run_id,
        "status": "completed",
        "started_at_utc": started,
        "completed_at_utc": metrics["completed_at_utc"],
        "dataset_ref": args.expected_dataset_ref,
        "dataset_version": args.expected_dataset_version,
        "dataset_manifest_sha256": package["manifest_sha256"],
        "method_matrix_sha256": sha256(MATRIX_PATH),
        "input_sha256": data["file_hashes"],
        "output_sha256": {name: sha256(output_dir / name) for name in output_names},
        "counts": data["validation_counts"],
        "selected_on_dev": selected,
        "test_status": "seen_test_diagnostic",
        "test_used_for_selection": False,
        "model_loaded_local_or_downloaded_by_name_revision": True,
    }
    write_json(output_dir / "run_manifest.json", run_manifest)
    print("RUN_COMPLETED " + json.dumps({
        "run_id": run_id,
        "status": "completed",
        "selected_on_dev": selected,
        "test_status": "seen_test_diagnostic",
        "dev": {m: dev_metrics[m]["all"] for m in METHODS},
        "test": {m: test_metrics[m]["all"] for m in METHODS},
        "test_multi_chunk_count": len(multi_test_ids),
        "warnings": len(warnings),
        "run_manifest_sha256": sha256(output_dir / "run_manifest.json"),
    }, ensure_ascii=False), flush=True)


def write_report(path: Path, metrics: dict[str, Any]) -> None:
    lines = [
        "# Trung Lâm RQ1 expanded retrieval run",
        "",
        f"Run ID: `{metrics['run_id']}`",
        "",
        "Test72 is a previously viewed test set and is reported as a seen-test diagnostic. It was not used to select a configuration.",
        "Run01's previously selected TF-IDF configuration remains unchanged.",
        "",
        "| Split | Method | n | Recall@5 | MRR@5 | nDCG@5 | Full-evidence@5 | Candidate full evidence@20 | Latency ms/query |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for split in ("dev", "test"):
        for method in METHODS:
            row = metrics["splits"][split][method]["all"]
            candidate_rate = row.get("candidate_full_evidence@20")
            candidate_cell = f"{candidate_rate:.4f}" if candidate_rate is not None else "—"
            latency = metrics["latency_ms_per_query"][split][method]
            lines.append(f"| {split} | {method} | {row['n']} | {row['recall@5']:.4f} | {row['mrr@5']:.4f} | {row['ndcg@5']:.4f} | {row['full_evidence@5']:.4f} | {candidate_cell} | {latency:.3f} |")
    lines.extend(["", f"Selected on dev only: `{metrics['selected_on_dev']}`.", "", "Candidate full evidence@20 is the rate whose TF-IDF candidate pool contains at least one complete OR evidence bundle (all AND chunks present). Latency is split-stage wall time/query, amortizes shared index/encoding work, and excludes model loading.", "", "Test multi-chunk rows: 7; reported descriptively, not used for selection.", ""])
    path.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()
