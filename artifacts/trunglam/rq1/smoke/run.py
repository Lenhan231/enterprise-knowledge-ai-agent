#!/usr/bin/env python3
"""Run the public synthetic smoke path or a hash-locked private RQ1 run."""

from __future__ import annotations

import argparse
import hashlib
import importlib
import json
import math
import re
import sys
import uuid
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any


HERE = Path(__file__).resolve().parent
CONFIG_PATH = HERE / "run_config.json"
METHODS = ("bm25", "tfidf", "dense", "hybrid_bm25_dense_rrf")
TOP_K = 5


def now_utc() -> str:
    return datetime.now(timezone.utc).isoformat()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def safe_package_file(root: Path, relative: str) -> Path:
    rel = PurePosixPath(relative)
    if rel.is_absolute() or ".." in rel.parts or not rel.parts:
        raise ValueError(f"unsafe path in private package manifest: {relative!r}")
    target = (root / Path(*rel.parts)).resolve()
    if target != root and root not in target.parents:
        raise ValueError(f"package path escapes its root: {relative!r}")
    if not target.is_file():
        raise ValueError(f"private package file is missing: {relative}")
    return target


def verify_private_package(package_root: Path, config: dict[str, Any]) -> dict[str, Any]:
    root = package_root.expanduser().resolve()
    manifest_path = root / "manifest.json"
    if not root.is_dir() or not manifest_path.is_file():
        raise FileNotFoundError("full mode needs a private package directory containing manifest.json")
    actual_manifest_sha = sha256_file(manifest_path)
    expected_manifest_sha = config["private_package"]["manifest_sha256"]
    if actual_manifest_sha != expected_manifest_sha:
        raise ValueError(
            "private package manifest SHA-256 mismatch: "
            f"expected {expected_manifest_sha}, got {actual_manifest_sha}"
        )

    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("package_id") != config["private_package"]["package_id"]:
        raise ValueError("private package ID does not match the pinned RQ1 snapshot")
    if manifest.get("package_status") != "frozen_run" or not isinstance(manifest.get("files"), list):
        raise ValueError("private package manifest must describe the frozen_run file set")
    seen: set[str] = set()
    for entry in manifest["files"]:
        relative = entry.get("path")
        expected = entry.get("sha256")
        if not isinstance(relative, str) or relative in seen:
            raise ValueError(f"duplicate or invalid private package path: {relative!r}")
        seen.add(relative)
        path = safe_package_file(root, relative)
        actual = sha256_file(path)
        if actual != expected:
            raise ValueError(f"private package file hash mismatch: {relative}")

    run_manifest_path = root / "frozen/run01/output/run_manifest.json"
    run_manifest = json.loads(run_manifest_path.read_text(encoding="utf-8"))
    if run_manifest.get("run_id") != config["private_package"]["source_run_id"]:
        raise ValueError("private package does not contain the expected frozen run01")
    if run_manifest.get("status") != "completed":
        raise ValueError("private package run01 is not marked completed")
    expected_inputs = run_manifest.get("input_sha256", {})
    required_inputs = set(config["input_paths"])
    if set(expected_inputs) != required_inputs:
        raise ValueError("run01 manifest input list differs from the runner's required inputs")
    for name, relative in config["input_paths"].items():
        path = safe_package_file(root, relative)
        if sha256_file(path) != expected_inputs[name]:
            raise ValueError(f"run01 input hash mismatch for {name}: {relative}")
    return {"root": root, "manifest_sha256": actual_manifest_sha, "run_manifest": run_manifest}


def make_run_id(mode: str) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return f"trunglam-rq1-{mode}-{stamp}-{uuid.uuid4().hex[:8]}"


def create_run_dir(output_root: Path, run_id: str) -> Path:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", run_id):
        raise ValueError("run ID may contain only letters, digits, dot, underscore, and hyphen")
    if run_id == "trunglam-rq1-internal-full-2026-12-05-run01":
        raise ValueError("the frozen run01 ID is reserved and cannot be overwritten")
    output_dir = output_root.expanduser().resolve() / run_id
    output_dir.mkdir(parents=True, exist_ok=False)
    return output_dir


def tokenize(text: str) -> list[str]:
    return re.findall(r"[\w]+", text.casefold(), flags=re.UNICODE)


def rank_scores(doc_ids: list[str], scores: dict[str, float]) -> list[str]:
    return sorted(doc_ids, key=lambda doc_id: (-scores[doc_id], doc_id))


def bm25_smoke(docs: list[dict[str, str]], query: str) -> tuple[list[str], dict[str, float], int]:
    token_rows = {doc["_id"]: tokenize(doc["text"]) for doc in docs}
    doc_ids = [doc["_id"] for doc in docs]
    avg_len = sum(map(len, token_rows.values())) / max(1, len(token_rows))
    frequencies = {doc_id: Counter(tokens) for doc_id, tokens in token_rows.items()}
    df = Counter(term for terms in token_rows.values() for term in set(terms))
    terms = set(tokenize(query))
    scores: dict[str, float] = {}
    for doc_id in doc_ids:
        tf = frequencies[doc_id]
        length = len(token_rows[doc_id])
        score = 0.0
        for term in terms:
            count = tf.get(term, 0)
            if count:
                idf = math.log(1.0 + (len(docs) - df[term] + 0.5) / (df[term] + 0.5))
                score += idf * (count * 2.2) / (count + 1.2 * (0.25 + 0.75 * length / max(avg_len, 1)))
        scores[doc_id] = score
    return rank_scores(doc_ids, scores), scores, sum(score > 0 for score in scores.values())


def features(text: str) -> Counter[str]:
    words = tokenize(text)
    terms = Counter(words)
    terms.update(f"{left} {right}" for left, right in zip(words, words[1:]))
    return terms


def tfidf_smoke(docs: list[dict[str, str]], query: str) -> tuple[list[str], dict[str, float]]:
    doc_ids = [doc["_id"] for doc in docs]
    doc_features = {doc["_id"]: features(doc["text"]) for doc in docs}
    df = Counter(term for row in doc_features.values() for term in row)
    n_docs = len(docs)
    idf = {term: math.log((1 + n_docs) / (1 + count)) + 1.0 for term, count in df.items()}

    def vector(row: Counter[str]) -> dict[str, float]:
        weighted = {term: (1.0 + math.log(count)) * idf[term] for term, count in row.items() if count and term in idf}
        norm = math.sqrt(sum(value * value for value in weighted.values()))
        return {term: value / norm for term, value in weighted.items()} if norm else {}

    vectors = {doc_id: vector(row) for doc_id, row in doc_features.items()}
    qvec = vector(features(query))
    scores = {doc_id: sum(value * vectors[doc_id].get(term, 0.0) for term, value in qvec.items()) for doc_id in doc_ids}
    return rank_scores(doc_ids, scores), scores


def dense_smoke(docs: list[dict[str, str]], query: str) -> tuple[list[str], dict[str, float]]:
    dimensions = 96

    def vector(text: str) -> list[float]:
        values = [0.0] * dimensions
        for token in tokenize(text):
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            index = int.from_bytes(digest[:4], "big") % dimensions
            values[index] += 1.0 if digest[4] & 1 else -1.0
        norm = math.sqrt(sum(value * value for value in values))
        return [value / norm for value in values] if norm else values

    qvec = vector(query)
    vectors = {doc["_id"]: vector(doc["text"]) for doc in docs}
    scores = {doc_id: sum(a * b for a, b in zip(values, qvec)) for doc_id, values in vectors.items()}
    doc_ids = [doc["_id"] for doc in docs]
    return rank_scores(doc_ids, scores), scores


def rrf_smoke(bm25: list[str], bm25_scores: dict[str, float], dense: list[str], rrf_k: int) -> tuple[list[str], dict[str, float]]:
    scores: dict[str, float] = defaultdict(float)
    for rank, doc_id in enumerate((doc_id for doc_id in bm25 if bm25_scores[doc_id] > 0), 1):
        scores[doc_id] += 1.0 / (rrf_k + rank)
    for rank, doc_id in enumerate(dense, 1):
        scores[doc_id] += 1.0 / (rrf_k + rank)
    doc_ids = list(bm25_scores)
    return rank_scores(doc_ids, scores), dict(scores)


def query_metrics(ranked: list[str], evidence_sets: list[list[str]]) -> dict[str, float]:
    top = ranked[:TOP_K]
    relevant = set(chunk_id for bundle in evidence_sets for chunk_id in bundle)
    hits = [chunk_id for chunk_id in top if chunk_id in relevant]
    first_rank = next((index for index, chunk_id in enumerate(top, 1) if chunk_id in relevant), None)
    dcg = sum(1.0 / math.log2(rank + 1) for rank, chunk_id in enumerate(top, 1) if chunk_id in relevant)
    ideal = sum(1.0 / math.log2(rank + 1) for rank in range(1, min(len(relevant), TOP_K) + 1))
    return {
        "recall@5": len(hits) / len(relevant) if relevant else 0.0,
        "mrr@5": 1.0 / first_rank if first_rank else 0.0,
        "ndcg@5": dcg / ideal if ideal else 0.0,
        "full_evidence@5": float(any(set(bundle) <= set(top) for bundle in evidence_sets)),
    }


def smoke_data() -> tuple[list[dict[str, str]], list[dict[str, Any]]]:
    docs = [
        {"_id": "SYN-C01", "text": "[SYNTHETIC] Alpha role requires at least three years of experience."},
        {"_id": "SYN-C02", "text": "[SYNTHETIC] Alpha reports go to Cloud Group."},
        {"_id": "SYN-C03", "text": "[SYNTHETIC] The sample Alpha position asks for a three year experience minimum."},
        {"_id": "SYN-C04", "text": "[SYNTHETIC] Send sample reports from Alpha to Cloud Group."},
        {"_id": "SYN-C05", "text": "[SYNTHETIC] The sample office opens on Tuesday morning."},
        {"_id": "SYN-C06", "text": "[SYNTHETIC] A blue bicycle is parked beside the library."},
        {"_id": "SYN-C07", "text": "[SYNTHETIC] The training room has four green chairs."},
        {"_id": "SYN-C08", "text": "[SYNTHETIC] Example inventory is counted each Friday."},
    ]
    queries = [
        {
            "query_id": "SYN-Q-MULTI",
            "text": "What experience is required for the Alpha role and where do its reports go?",
            "sufficient_evidence_sets": [["SYN-C01", "SYN-C02"], ["SYN-C03", "SYN-C04"]],
        },
        {
            "query_id": "SYN-Q-SINGLE",
            "text": "Where should Alpha reports be sent?",
            "sufficient_evidence_sets": [["SYN-C02"], ["SYN-C04"]],
        },
    ]
    return docs, queries


def run_smoke(output_dir: Path, run_id: str, config: dict[str, Any]) -> None:
    docs, queries = smoke_data()
    synthetic_payload = {"corpus": docs, "queries": queries}
    input_bytes = json.dumps(synthetic_payload, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")
    input_sha = sha256_bytes(input_bytes)
    predictions: list[dict[str, Any]] = []
    aggregate: dict[str, list[dict[str, float]]] = {method: [] for method in METHODS}

    for query in queries:
        bm25_ranked, bm25_scores, _ = bm25_smoke(docs, query["text"])
        tfidf_ranked, tfidf_scores = tfidf_smoke(docs, query["text"])
        dense_ranked, dense_scores = dense_smoke(docs, query["text"])
        hybrid_ranked, hybrid_scores = rrf_smoke(bm25_ranked, bm25_scores, dense_ranked, config["retrievers"]["hybrid_bm25_dense_rrf"]["k"])
        ranks = {
            "bm25": (bm25_ranked, bm25_scores),
            "tfidf": (tfidf_ranked, tfidf_scores),
            "dense": (dense_ranked, dense_scores),
            "hybrid_bm25_dense_rrf": (hybrid_ranked, hybrid_scores),
        }
        for method in METHODS:
            ranked, scores = ranks[method]
            metrics = query_metrics(ranked, query["sufficient_evidence_sets"])
            aggregate[method].append(metrics)
            predictions.append({
                "run_id": run_id,
                "mode": "smoke",
                "synthetic_only": True,
                "query_id": query["query_id"],
                "query_text": query["text"],
                "evidence_pattern": "multi_chunk" if any(len(bundle) > 1 for bundle in query["sufficient_evidence_sets"]) else "single_chunk",
                "sufficient_evidence_sets": query["sufficient_evidence_sets"],
                "method": method,
                "top5": [{"rank": index, "chunk_id": chunk_id, "score": scores[chunk_id]} for index, chunk_id in enumerate(ranked[:TOP_K], 1)],
                "metrics": metrics,
            })

    summary = {
        method: {metric: sum(row[metric] for row in values) / len(values) for metric in values[0]}
        for method, values in aggregate.items()
    }
    config_out = {"mode": "smoke", "synthetic_only": True, "config": config,
                  "dense_backend": "deterministic hashed token vectors; synthetic smoke only"}
    write_json(output_dir / "run_config.json", config_out)
    (output_dir / "predictions.jsonl").write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in predictions), encoding="utf-8"
    )
    metrics = {
        "run_id": run_id,
        "mode": "smoke",
        "synthetic_only": True,
        "results_are_benchmark_metrics": False,
        "query_count": len(queries),
        "corpus_chunk_count": len(docs),
        "top_k": TOP_K,
        "methods": summary,
        "input_sha256": input_sha,
    }
    write_json(output_dir / "metrics.json", metrics)
    output_hashes = {name: sha256_file(output_dir / name) for name in ("run_config.json", "predictions.jsonl", "metrics.json")}
    write_json(output_dir / "run_manifest.json", {
        "run_id": run_id,
        "status": "completed",
        "mode": "smoke",
        "synthetic_only": True,
        "input_sha256": input_sha,
        "output_sha256": output_hashes,
    })
    print(json.dumps({"status": "SMOKE_COMPLETED", "run_id": run_id, "output_dir": str(output_dir),
                      "queries": len(queries), "methods": len(METHODS), "input_sha256": input_sha,
                      "full_evidence_at_5": {name: value["full_evidence@5"] for name, value in summary.items()}},
                     ensure_ascii=False))


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=("smoke", "full"), default="smoke")
    parser.add_argument("--package", type=Path, help="path to the private internal package (full mode only)")
    parser.add_argument("--run-id", help="optional unique run ID; defaults to a timestamped ID")
    parser.add_argument("--output-root", type=Path, default=HERE.parent / "runs")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    run_id = args.run_id or make_run_id(args.mode)
    output_dir: Path | None = None
    try:
        config = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        if args.mode == "full":
            if args.package is None:
                raise ValueError("full mode requires --package PATH to the approved internal package")
            package_info = verify_private_package(args.package, config)
            output_dir = create_run_dir(args.output_root, run_id)
            full_config = {**config, "private_package": {**config["private_package"], "manifest_sha256": package_info["manifest_sha256"]}}
            sys.path.insert(0, str(HERE.parent / "runner"))
            engine = importlib.import_module("full_engine")
            engine.run_full(package_info["root"], run_id, output_dir, full_config, package_info["run_manifest"]["input_sha256"])
        else:
            output_dir = create_run_dir(args.output_root, run_id)
            run_smoke(output_dir, run_id, config)
        return 0
    except Exception as exc:
        failure = {"status": "failed", "run_id": run_id, "mode": args.mode,
                   "failed_at_utc": now_utc(), "error_type": type(exc).__name__, "error": str(exc)}
        if output_dir is not None:
            write_json(output_dir / "failure.json", failure)
        print(json.dumps(failure, ensure_ascii=False), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
