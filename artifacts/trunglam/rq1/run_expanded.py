#!/usr/bin/env python3
"""Run seven fixed RQ1 retrieval configurations without changing the run01 lock."""

from __future__ import annotations

import argparse
import csv
import gc
import hashlib
import json
import math
import os
import re
import sys
import traceback
import uuid
import zipfile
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
# Pre-registered before any score was seen: equal-weight BM25+dense RRF (same code path as
# hybrid_bm25_dense_rrf) top-30 candidates, reranked by the same pinned CrossEncoder.
HYBRID_RERANK_METHOD = "hybrid_bm25_dense_rrf30_mminilm_rerank_top5"
HYBRID_RERANK_CANDIDATE_K = 30
METHODS = BASELINE_METHODS + [ADDITIONAL_METHOD, RERANKER_METHOD, HYBRID_RERANK_METHOD]
SOURCE_HTML_ARCHIVE_SHA256 = "026ab6e9a282e6cae92d0489a156fbaf62b9065c9981ae98fd1989324b6e4cbf"
SOURCE_HTML_INDEX_SHA256 = "a2715315a85f582ee54e7321f7af83e7ef679103b7e1b7334f16f1dde66f4fbf"
SOURCE_TEXT_INDEX_SHA256 = "2d0847c031fadd4c00bf3992024535d23e4932545ef4733f61da9231b2d7d1ab"
V5_MANIFEST_SHA256 = "a5387bf32ceaac81bf30df89629c22a1c06d5b835049e125f3595ff52412f732"
MULTICHUNK = "multichunk_v6r5"
MULTICHUNK_MANIFEST_SHA256 = "8a01e7e557193eff2cd2fd8fb69a50e3325bbf1e0497089c337f6db658c10d32"
MULTICHUNK_FILES = {"queries.jsonl", "qrels.tsv", "evidence_bundles.jsonl"}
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


def _source_html_index_records(index_bytes: bytes) -> tuple[dict[str, str], set[str], set[str]]:
    if hashlib.sha256(index_bytes).hexdigest() != SOURCE_HTML_INDEX_SHA256:
        raise ValueError("source HTML provenance index SHA-256 mismatch")
    records = json.loads(index_bytes.decode("utf-8"))
    if not isinstance(records, list) or len(records) != 119:
        raise ValueError("source HTML index must describe exactly 119 frozen pages")
    expected_hashes: dict[str, str] = {}
    source_ids: set[str] = set()
    for record in records:
        if not isinstance(record, dict) or set(record) != {"source_id", "file", "source_url", "sha256"}:
            raise ValueError("source HTML index record has an unexpected schema")
        source_id, name, digest = record["source_id"], record["file"], record["sha256"]
        pure = PurePosixPath(name) if isinstance(name, str) else None
        if (not isinstance(source_id, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,100}", source_id)
                or pure is None or pure.is_absolute() or len(pure.parts) != 1 or pure.name != f"{source_id}.html"
                or not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)
                or name in expected_hashes or source_id in source_ids):
            raise ValueError("source HTML index contains an unsafe or duplicate entry")
        if not isinstance(record["source_url"], str) or not record["source_url"].startswith("https://"):
            raise ValueError("source HTML index contains an invalid source reference")
        expected_hashes[name] = digest
        source_ids.add(source_id)
    return expected_hashes, {"source_index.json", *expected_hashes}, source_ids


def verify_source_html_provenance(root: Path, archive_present: bool) -> set[str]:
    archive_path = root / "source_html.zip"
    tree_path = root / "source_html"
    if archive_present:
        if not archive_path.is_file() or tree_path.exists():
            raise ValueError("source HTML archive/tree representation is ambiguous")
        if sha256(archive_path) != SOURCE_HTML_ARCHIVE_SHA256:
            raise ValueError("source HTML archive differs from its pinned manifest entry")
        try:
            with zipfile.ZipFile(archive_path) as archive:
                names = archive.namelist()
                if len(names) != 120 or len(set(names)) != 120 or "source_index.json" not in names:
                    raise ValueError("source HTML archive inventory is malformed")
                expected_hashes, expected_names, source_ids = _source_html_index_records(archive.read("source_index.json"))
                if set(names) != expected_names:
                    raise ValueError("source HTML archive members differ from the pinned index")
                for name, expected in expected_hashes.items():
                    digest = hashlib.sha256()
                    with archive.open(name) as stream:
                        for block in iter(lambda: stream.read(1024 * 1024), b""):
                            digest.update(block)
                    if digest.hexdigest() != expected:
                        raise ValueError("source HTML archive member hash mismatch")
        except zipfile.BadZipFile as exc:
            raise ValueError("source HTML archive is malformed") from exc
        return source_ids
    if not tree_path.is_dir() or tree_path.is_symlink():
        raise ValueError("Kaggle-expanded source HTML directory is missing or unsafe")
    children = list(tree_path.iterdir())
    if any(not child.is_file() or child.is_symlink() for child in children):
        raise ValueError("expanded source HTML tree contains an unexpected directory or link")
    index_path = tree_path / "source_index.json"
    if not index_path.is_file():
        raise ValueError("expanded source HTML index is missing")
    expected_hashes, expected_names, source_ids = _source_html_index_records(index_path.read_bytes())
    if {child.name for child in children} != expected_names:
        raise ValueError("expanded source HTML inventory differs from the pinned index")
    for name, expected in expected_hashes.items():
        if sha256(tree_path / name) != expected:
            raise ValueError("expanded source HTML page hash mismatch")
    return source_ids


def verify_source_text_provenance(root: Path, listed: set[str], prefix: str = "") -> set[str]:
    index_name = prefix + "source_text_index.json"
    index_path = safe_file(root, index_name)
    if not index_path.is_file() or sha256(index_path) != SOURCE_TEXT_INDEX_SHA256:
        raise ValueError("source text provenance index differs from its pinned digest")
    records = json.loads(index_path.read_text(encoding="utf-8"))
    if not isinstance(records, list) or len(records) != 119:
        raise ValueError("source text index must describe exactly 119 frozen pages")
    source_ids: set[str] = set()
    expected_files = {index_name}
    for record in records:
        if not isinstance(record, dict) or set(record) != {"source_id", "file", "sha256"}:
            raise ValueError("source text index record has an unexpected schema")
        source_id, name, digest = record["source_id"], record["file"], record["sha256"]
        if (not isinstance(source_id, str) or not re.fullmatch(r"tl-source-[a-f0-9]{16}", source_id)
                or name != f"page-{source_id}.txt"
                or not isinstance(digest, str) or not re.fullmatch(r"[0-9a-f]{64}", digest)
                or source_id in source_ids):
            raise ValueError("source text index contains an unsafe or duplicate entry")
        path = safe_file(root, prefix + name)
        if sha256(path) != digest:
            raise ValueError("normalized source text page hash mismatch")
        source_ids.add(source_id)
        expected_files.add(prefix + name)
    source_files = {name for name in listed if name.startswith(prefix + "page-tl-") and name.endswith(".txt")}
    if source_files != expected_files - {index_name}:
        raise ValueError("normalized source text inventory differs from the pinned index")
    return source_ids


def verify_package(root: Path, expected_ref: str, expected_version: int, expected_manifest_sha: str) -> dict[str, Any]:
    root = root.expanduser().resolve()
    manifest_path = root / "manifest.json"
    if not manifest_path.is_file():
        raise FileNotFoundError("expected private dataset manifest.json; no dataset fallback is allowed")
    actual_manifest_sha = sha256(manifest_path)
    if actual_manifest_sha != expected_manifest_sha:
        raise ValueError("private dataset manifest SHA-256 mismatch")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    package_id = manifest.get("package_id")
    package_status = manifest.get("package_status")
    if (package_id, package_status) not in {
        ("trunglam-rq1-kaggle-private-v1", "frozen_run_transfer"),
        ("trunglam-rq1-kaggle-private-v2", "frozen_input_only"),
        ("trunglam-rq1-kaggle-private-v3", "frozen_input_only"),
        ("trunglam-rq1-kaggle-private-v4", "frozen_input_only"),
        ("trunglam-rq1-kaggle-private-v5", "frozen_input_only"),
    }:
        raise ValueError("unexpected private dataset package ID/status")
    required_pins = {
        "trunglam-rq1-kaggle-private-v2": ("ltrngnhn/trunglam-rq1-eval-20261205", 2),
        "trunglam-rq1-kaggle-private-v3": ("ltrngnhn/trunglam-rq1-eval-20261205", 3),
        "trunglam-rq1-kaggle-private-v4": ("ltrngnhn/trunglam-rq1-eval-20261205", 4),
        "trunglam-rq1-kaggle-private-v5": ("ltrngnhn/trunglam-rq1-eval-20261205", 5),
    }
    with_multichunk = package_id == "trunglam-rq1-kaggle-private-v5" and expected_version > 5
    # The combined mount keeps the embedded v5 release metadata byte-identical.
    release_version = 5 if with_multichunk else expected_version
    if with_multichunk and actual_manifest_sha != V5_MANIFEST_SHA256:
        raise ValueError("combined mount requires the frozen v5 manifest SHA-256")
    if package_id in required_pins and (expected_ref, release_version) != required_pins[package_id]:
        raise ValueError("input-only package requires its exact owner/slug/version pin")
    release_path = root / "release.json"
    release = json.loads(release_path.read_text(encoding="utf-8"))
    if release.get("dataset_ref") != expected_ref or release.get("version") != release_version:
        raise ValueError("private dataset release owner/slug/version does not match the expected base release")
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
        if package_id == "trunglam-rq1-kaggle-private-v3" and rel == "source_html.zip" and not (root / rel).is_file():
            if expected != SOURCE_HTML_ARCHIVE_SHA256:
                raise ValueError("expanded source HTML package does not match the pinned archive digest")
            continue
        if sha256(safe_file(root, rel)) != expected:
            raise ValueError("private dataset file hash mismatch")
    if package_id == "trunglam-rq1-kaggle-private-v3":
        archive_present = (root / "source_html.zip").is_file()
        if "source_html.zip" not in listed:
            raise ValueError("v3 manifest does not list frozen source HTML provenance")
        source_html_ids = verify_source_html_provenance(root, archive_present)
        special = {"manifest.json", "SHA256SUMS.txt"}
        actual = {p.name for p in root.iterdir() if p.is_file()}
        dirs = {p.name for p in root.iterdir() if p.is_dir()}
        expected_root_files = listed | special | ({"dataset-metadata.json"} & actual)
        if not archive_present:
            expected_root_files.remove("source_html.zip")
            dirs_expected = {"source_html"}
        else:
            dirs_expected = set()
        if actual != expected_root_files or dirs != dirs_expected:
            raise ValueError("v3 private package inventory differs from the manifest and verified provenance")
        sums = {}
        for line in (root / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
            digest, name = line.strip().split(maxsplit=1)
            name = name.lstrip("*")
            if name in sums or not re.fullmatch(r"[0-9a-f]{64}", digest):
                raise ValueError("v3 checksum file contains a duplicate or malformed entry")
            sums[name] = digest
        if set(sums) != listed | {"manifest.json"}:
            raise ValueError("v3 checksum file does not cover the exact manifest inventory")
        for name, expected in sums.items():
            if name == "source_html.zip" and not archive_present:
                if expected != SOURCE_HTML_ARCHIVE_SHA256:
                    raise ValueError("expanded source HTML archive checksum differs from the pinned digest")
                continue
            if sha256(root / name) != expected:
                raise ValueError("v3 package checksum file verification failed")
        metadata_path = root / "dataset-metadata.json"
        if metadata_path.is_file():
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            if metadata.get("id") != expected_ref or metadata.get("isPrivate") is not True:
                raise ValueError("v3 Kaggle metadata does not identify the pinned private dataset")
    if package_id in {"trunglam-rq1-kaggle-private-v4", "trunglam-rq1-kaggle-private-v5"}:
        prefix = "source_text/" if package_id == "trunglam-rq1-kaggle-private-v5" else ""
        required_provenance = {prefix + "source_text_index.json"}
        if not required_provenance <= listed:
            raise ValueError("v4 manifest is missing normalized source text provenance index")
        source_text_ids = verify_source_text_provenance(root, listed, prefix)
        special = {"manifest.json", "SHA256SUMS.txt"}
        actual = {p.name for p in root.iterdir() if p.is_file()}
        dirs = {p.name for p in root.iterdir() if p.is_dir()}
        expected_root_files = {n for n in listed if "/" not in n} | special | ({"dataset-metadata.json"} & actual)
        if prefix:
            tree = root / "source_text"
            if tree.is_symlink() or not tree.is_dir() or any(child.is_symlink() or not child.is_file() for child in tree.iterdir()):
                raise ValueError("source text folder contains an unsafe entry")
            if {f"source_text/{child.name}" for child in tree.iterdir()} != {n for n in listed if n.startswith(prefix)}:
                raise ValueError("source text folder inventory differs from the manifest")
        expected_dirs = {"source_text"} if prefix else set()
        if with_multichunk:
            expected_dirs.add(MULTICHUNK)
        if actual != expected_root_files or dirs != expected_dirs:
            raise ValueError("private package inventory differs from the expected base and supplemental layout")
        sums = {}
        for line in (root / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
            digest, name = line.strip().split(maxsplit=1)
            name = name.lstrip("*")
            if name in sums or not re.fullmatch(r"[0-9a-f]{64}", digest):
                raise ValueError("v4 checksum file contains a duplicate or malformed entry")
            sums[name] = digest
        if set(sums) != listed | {"manifest.json"}:
            raise ValueError("v4 checksum file does not cover the exact manifest inventory")
        if any(sha256(root / name) != expected for name, expected in sums.items()):
            raise ValueError("v4 package checksum file verification failed")
        metadata_path = root / "dataset-metadata.json"
        if metadata_path.is_file():
            metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
            if metadata.get("id") != expected_ref or metadata.get("isPrivate") is not True:
                raise ValueError("v4 Kaggle metadata does not identify the pinned private dataset")
    result = {"root": root, "manifest": manifest, "release": release, "manifest_sha256": actual_manifest_sha,
              "listed_files": listed, "with_multichunk": with_multichunk}
    if package_id == "trunglam-rq1-kaggle-private-v3": result["source_html_ids"] = source_html_ids
    if package_id in {"trunglam-rq1-kaggle-private-v4", "trunglam-rq1-kaggle-private-v5"}: result["source_text_ids"] = source_text_ids
    return result


def load_multichunk(root: Path, v5: dict[str, Any]) -> dict[str, Any]:
    folder = root / MULTICHUNK
    if not folder.is_dir() or folder.is_symlink():
        raise ValueError("missing or unsafe v6r5 supplemental directory")
    entries = {path.name: path for path in folder.iterdir()}
    if (set(entries) != MULTICHUNK_FILES | {"manifest.json", "SHA256SUMS"}
            or any(path.is_symlink() or not path.is_file() for path in entries.values())):
        raise ValueError("unexpected v6r5 supplemental file inventory")
    manifest_hash = sha256(entries["manifest.json"])
    if manifest_hash != MULTICHUNK_MANIFEST_SHA256:
        raise ValueError("v6r5 manifest SHA-256 mismatch")
    manifest = json.loads(entries["manifest.json"].read_text(encoding="utf-8"))
    data_hashes = {row["path"]: row["sha256"] for row in manifest["files"] if row["path"] in MULTICHUNK_FILES}
    file_hashes = {name: sha256(entries[name]) for name in sorted(MULTICHUNK_FILES)}
    if file_hashes != data_hashes:
        raise ValueError("v6r5 file hashes differ from the pinned manifest")
    file_hashes["manifest.json"] = manifest_hash
    checksums = entries["SHA256SUMS"].read_text(encoding="utf-8").splitlines()
    if sorted(checksums) != sorted(f"{digest}  {name}" for name, digest in file_hashes.items()):
        raise ValueError("v6r5 SHA256SUMS differs from the supplemental file inventory")
    file_hashes["SHA256SUMS"] = sha256(entries["SHA256SUMS"])

    queries = read_jsonl(entries["queries.jsonl"])
    query_ids = {row["query_id"] for row in queries}
    qrel_rows = read_tsv(entries["qrels.tsv"])
    qrels: dict[str, set[str]] = {}
    for row in qrel_rows:
        qid, chunk_id = row["query_id"], row["corpus_id"]
        if int(row["score"]) <= 0 or chunk_id not in v5["corpus_by_id"] or chunk_id in qrels.get(qid, ()):
            raise ValueError("v6r5 qrels contain a duplicate, non-positive, or unknown chunk link")
        qrels.setdefault(qid, set()).add(chunk_id)
    bundle_rows = read_jsonl(entries["evidence_bundles.jsonl"])
    evidence = {}
    for row in bundle_rows:
        qid = row["query_id"]
        bundles = [set(bundle) for bundle in row["sufficient_evidence_sets"]]
        if qid in evidence or not bundles or any(not bundle for bundle in bundles) or set.union(*bundles) != qrels.get(qid):
            raise ValueError("v6r5 evidence bundles differ from the unique query IDs or shared-corpus qrels")
        evidence[qid] = bundles
    counts = manifest["counts"]
    if (len(query_ids) != len(queries) or len(queries) != counts["queries"]
            or len(qrel_rows) != counts["qrels"] or len(evidence) != counts["bundle_records"]
            or query_ids != qrels.keys() or query_ids != evidence.keys() or query_ids & v5["query_by_id"].keys()):
        raise ValueError("v6r5 query, qrel, and bundle populations do not match the pinned counts")
    evidence_sizes = {qid: min(map(len, bundles)) for qid, bundles in evidence.items()}
    size_counts = Counter(str(size) for size in evidence_sizes.values())
    if size_counts != counts["evidence_size_distribution"] or sum(map(len, evidence.values())) != counts["sufficient_evidence_sets"]:
        raise ValueError("v6r5 evidence size or sufficient set counts differ from the pinned manifest")
    return {"queries": queries, "qrels": qrels, "evidence": evidence, "evidence_sizes": evidence_sizes,
            "integrity": {"manifest_sha256": manifest_hash, "file_sha256": file_hashes,
                          "scored_questions": len(queries), "qrel_pairs": len(qrel_rows),
                          "evidence_bundles": len(evidence), "evidence_size_distribution": dict(size_counts)}}


def load_and_validate_v3(package: dict[str, Any], matrix: dict[str, Any]) -> dict[str, Any]:
    root: Path = package["root"]
    required = {"corpus.jsonl", "queries.jsonl", "qrels.tsv", "evidence_bundles.jsonl", "chunks_manifest.json", "release.json"}
    package_id = package["manifest"].get("package_id")
    if package_id in {"trunglam-rq1-kaggle-private-v4", "trunglam-rq1-kaggle-private-v5"}:
        prefix = "source_text/" if package["release"]["version"] == 5 else ""
        allowed = required | {prefix + "source_text_index.json"} | {
            name for name in package["listed_files"] if name.startswith(prefix + "page-tl-") and name.endswith(".txt")
        }
    else:
        allowed = required | {"source_html.zip"}
    if not required <= package["listed_files"] or package["listed_files"] - allowed:
        raise ValueError("v3 package must contain the six clean RQ1 files and may include only source_html.zip provenance")
    files = {name: safe_file(root, name) for name in required}
    manifest = package["manifest"]
    snapshot = manifest.get("source_snapshot", {})
    expected_snapshot = {
        "documents": 119, "chunks": 619, "questions": 346, "qrel_rows": 432,
        "corpus_sha256": matrix["snapshot"]["corpus_sha256"],
        "chunks_manifest_sha256": matrix["snapshot"]["chunks_manifest_sha256"],
        "qrels_sha256": matrix["snapshot"]["qrels_sha256"],
    }
    if any(snapshot.get(key) != value for key, value in expected_snapshot.items()):
        raise ValueError("v3 source snapshot differs from the frozen corpus/label benchmark")
    queries = read_jsonl(files["queries.jsonl"])
    docs = read_jsonl(files["corpus.jsonl"])
    qrel_rows = read_tsv(files["qrels.tsv"])
    bundle_rows = read_jsonl(files["evidence_bundles.jsonl"])
    chunks_manifest = json.loads(files["chunks_manifest.json"].read_text(encoding="utf-8"))
    query_by_id = {row.get("query_id"): row for row in queries}
    corpus_ids = [row.get("_id") for row in docs]
    corpus_id_set = set(corpus_ids)
    if len(queries) != 346 or len(query_by_id) != 346 or None in query_by_id:
        raise ValueError("v3 must contain exactly 346 unique scored query IDs")
    if any(set(row) != {"query_id", "text"} or not isinstance(row.get("text"), str) or not row["text"] for row in queries):
        raise ValueError("v3 queries must contain only query_id and nonempty text")
    corpus_page_ids = {r.get("metadata", {}).get("source_page_id") for r in docs}
    if len(docs) != 619 or len(corpus_id_set) != 619 or len(corpus_page_ids) != 119:
        raise ValueError("v3 corpus must contain the frozen 119-page/619-chunk snapshot")
    if package_id == "trunglam-rq1-kaggle-private-v3" and package.get("source_html_ids") != corpus_page_ids:
        raise ValueError("source HTML provenance IDs differ from frozen corpus page IDs")
    if package_id in {"trunglam-rq1-kaggle-private-v4", "trunglam-rq1-kaggle-private-v5"} and package.get("source_text_ids") != corpus_page_ids:
        raise ValueError("normalized source text provenance IDs differ from frozen corpus page IDs")
    if sha256(files["corpus.jsonl"]) != matrix["snapshot"]["corpus_sha256"]:
        raise ValueError("v3 corpus differs from the frozen corpus hash")
    if chunks_manifest.get("documents") != 119 or chunks_manifest.get("chunks") != 619 or chunks_manifest.get("corpus_sha256") != matrix["snapshot"]["corpus_sha256"]:
        raise ValueError("v3 chunks manifest dimensions or corpus hash mismatch")
    if sha256(files["chunks_manifest.json"]) != matrix["snapshot"]["chunks_manifest_sha256"]:
        raise ValueError("v3 chunks manifest differs from the frozen snapshot")
    chunking = {(r["metadata"].get("chunk_strategy"), r["metadata"].get("chunk_size_chars"), r["metadata"].get("chunk_overlap_chars")) for r in docs}
    if chunking != {("sentence", 600, 0)}:
        raise ValueError("v3 chunker differs from the frozen RQ1 snapshot")
    if sha256(files["qrels.tsv"]) != matrix["snapshot"]["qrels_sha256"]:
        raise ValueError("v3 qrels differ from the unchanged frozen labels")
    if snapshot.get("query_only_sha256") != sha256(files["queries.jsonl"]):
        raise ValueError("v3 query-only source snapshot hash mismatch")
    if snapshot.get("evidence_bundles_sha256") != sha256(files["evidence_bundles.jsonl"]):
        raise ValueError("v3 evidence source snapshot hash mismatch")
    if snapshot.get("qrels_sha256") != sha256(files["qrels.tsv"]):
        raise ValueError("v3 qrel source snapshot hash mismatch")
    qrels: dict[str, set[str]] = {}
    pairs: set[tuple[str, str]] = set()
    for row in qrel_rows:
        if set(row) != {"query_id", "corpus_id", "score"}:
            raise ValueError("v3 qrel rows have an unexpected schema")
        if int(row["score"]) <= 0: continue
        pair = (row["query_id"], row["corpus_id"])
        if pair in pairs: raise ValueError("v3 qrels contain duplicate label links")
        pairs.add(pair); qrels.setdefault(pair[0], set()).add(pair[1])
    bundles = {row.get("query_id"): row for row in bundle_rows}
    if len(pairs) != 432 or len(qrel_rows) != 432 or set(qrels) != set(query_by_id) or len(bundles) != 346:
        raise ValueError("v3 qrels/evidence/query counts do not match the frozen 346-question benchmark")
    evidence = {}
    for qid, row in bundles.items():
        if set(row) != {"query_id", "sufficient_evidence_sets"}:
            raise ValueError("v3 evidence bundles must contain only query_id and sufficient_evidence_sets")
        sets = [set(bundle) for bundle in row["sufficient_evidence_sets"]]
        if not sets or any(not bundle for bundle in sets): raise ValueError("v3 evidence bundle is empty")
        if len({len(bundle) for bundle in sets}) != 1:
            raise ValueError("v3 alternative evidence bundles for one query must have equal chunk counts")
        union = set.union(*sets)
        if union != qrels.get(qid, set()) or not union <= corpus_id_set:
            raise ValueError("v3 evidence bundles, unchanged qrels, and corpus chunk IDs differ")
        evidence[qid] = sets
    if set(bundles) != set(query_by_id): raise ValueError("v3 evidence bundle IDs differ from scored queries")
    return {
        "root": root, "manifest": manifest, "docs": docs, "queries": queries, "population": [],
        "qrel_rows": qrel_rows, "bundle_rows": bundle_rows, "chunk_manifest": chunks_manifest,
        "query_by_id": query_by_id, "population_by_id": {qid: {"query_id": qid} for qid in query_by_id},
        "corpus_by_id": {row["_id"]: row for row in docs}, "qrels": qrels, "evidence": evidence,
        "evidence_by_query": evidence, "split_queries": {"benchmark": queries},
        "file_hashes": {key: sha256(path) for key, path in files.items()},
        "validation_counts": {"pages": 119, "chunks": 619, "scored_questions": len(query_by_id),
                              "qrel_pairs": len(pairs), "evidence_bundles": len(bundles),
                              "answerability_rows_transferred": 0},
    }


def load_and_validate(package: dict[str, Any], matrix: dict[str, Any]) -> dict[str, Any]:
    if package["manifest"].get("package_id") in {"trunglam-rq1-kaggle-private-v3", "trunglam-rq1-kaggle-private-v4", "trunglam-rq1-kaggle-private-v5"}:
        return load_and_validate_v3(package, matrix)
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
    }
    is_v1 = package["manifest"].get("package_id") == "trunglam-rq1-kaggle-private-v1"
    if is_v1:
        paths.update({
            "baseline_dev": "run01_dev_predictions.jsonl", "baseline_test": "run01_test_predictions.jsonl",
            "baseline_metrics": "run01_metrics.json", "baseline_selection": "run01_dev_selection.json",
            "baseline_config": "run01_run_config.json", "baseline_manifest": "run01_run_manifest.json",
        })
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
        **({
            "baseline_dev": read_jsonl(files["baseline_dev"]), "baseline_test": read_jsonl(files["baseline_test"]),
            "baseline_metrics": json.loads(files["baseline_metrics"].read_text(encoding="utf-8")),
            "baseline_selection": json.loads(files["baseline_selection"].read_text(encoding="utf-8")),
            "baseline_config": json.loads(files["baseline_config"].read_text(encoding="utf-8")),
            "baseline_manifest": json.loads(files["baseline_manifest"].read_text(encoding="utf-8")),
        } if is_v1 else {}),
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
    if is_v1:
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

    if data["split_manifest"].get("source_gt", {}).get("sha256") != matrix["snapshot"]["source_gt_sha256"]:
        raise ValueError("split manifest references a different GT snapshot")
    if data["split_manifest"].get("source_corpus", {}).get("sha256") != matrix["snapshot"]["corpus_sha256"]:
        raise ValueError("split manifest references a different corpus snapshot")

    if not is_v1 and (len(population_by_id) != 346 or len(set(population_by_id)) != 346 or excluded & set(population_by_id)):
        raise ValueError("v2 benchmark must contain exactly the 346 scored IDs and exclude all overlay holds")
    data.update({
        "query_by_id": query_by_id,
        "population_by_id": population_by_id,
        "corpus_by_id": {row["_id"]: row for row in docs},
        "qrels": qrels,
        "evidence": evidence,
        "evidence_by_query": evidence,
        "split_queries": ({
            "dev": [query_by_id[row["query_id"]] for row in population if row["split"] == "dev"],
            "test": [query_by_id[row["query_id"]] for row in population if row["split"] == "test"],
        } if is_v1 else {
            "benchmark": [{"query_id": row["query_id"], "text": query_by_id[row["query_id"]]["text"],
                           "group_id": row["group_id"]} for row in population]
        }),
        "multi_by_split": multi_by_split,
        "validation_counts": {"pages": 119, "chunks": 619, "scored_questions": len(population_by_id), "dev": 274, "test": 72,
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
                       cross_encoder: Any, include_scores: bool = False):
    return rerank_candidates(tfidf_rankings, docs, queries, evidence_by_query, cross_encoder,
                             RERANKER_CANDIDATE_K, include_scores)


def rerank_hybrid_top30(hybrid_rankings: dict[str, list[str]], docs: list[dict[str, Any]],
                        queries: list[dict[str, Any]], evidence_by_query: dict[str, list[set[str]]],
                        cross_encoder: Any, include_scores: bool = False):
    """Rerank the BM25+dense RRF top-30 (hybrid_bm25_dense_rrf ranking) with the pinned CrossEncoder."""
    return rerank_candidates(hybrid_rankings, docs, queries, evidence_by_query, cross_encoder,
                             HYBRID_RERANK_CANDIDATE_K, include_scores)


def rerank_candidates(base_rankings: dict[str, list[str]], docs: list[dict[str, Any]],
                      queries: list[dict[str, Any]], evidence_by_query: dict[str, list[set[str]]],
                      cross_encoder: Any, candidate_k: int, include_scores: bool = False):
    """Rerank the first candidate_k IDs of base_rankings; exact score ties preserve base order."""
    started = perf_counter()
    docs_by_id = {row["_id"]: row for row in docs}
    candidate_pools: dict[str, list[str]] = {}
    pairs: list[tuple[str, str]] = []
    pair_slices: dict[str, tuple[int, int]] = {}
    candidate_sufficiency: dict[str, float] = {}
    for query in queries:
        qid = query["query_id"]
        candidate_ids = base_rankings[qid][:candidate_k]
        if not candidate_ids or any(chunk_id not in docs_by_id for chunk_id in candidate_ids):
            raise ValueError("reranker candidate list is empty or contains an unknown chunk ID")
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
    reranker_scores: dict[str, dict[str, float]] = {}
    for qid, (start, end) in pair_slices.items():
        candidate_ids = candidate_pools[qid]
        candidate_scores = raw_scores[start:end]
        reranker_scores[qid] = {chunk_id: float(score) for chunk_id, score in zip(candidate_ids, candidate_scores)}
        reranked = [candidate_ids[index] for index in sorted(
            range(len(candidate_ids)), key=lambda index: (-float(candidate_scores[index]), index))
        ]
        candidate_set = set(candidate_ids)
        rankings[qid] = reranked + [chunk_id for chunk_id in base_rankings[qid] if chunk_id not in candidate_set]
    rerank_seconds = perf_counter() - started
    if include_scores:
        return rankings, candidate_pools, candidate_sufficiency, rerank_seconds, reranker_scores
    return rankings, candidate_pools, candidate_sufficiency, rerank_seconds


def summarize_split(rankings: dict[str, dict[str, list[str]]], data: dict[str, Any], split: str,
                    candidate_pools: dict[str, list[str]], candidate_sufficiency: dict[str, float],
                    include_strata: bool = True,
                    hybrid_candidate_pools: dict[str, list[str]] | None = None,
                    hybrid_candidate_sufficiency: dict[str, float] | None = None) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    if hybrid_candidate_pools is None or hybrid_candidate_sufficiency is None:
        raise ValueError("hybrid reranker candidate pools are required for the seven-method summary")
    rows = data["split_queries"][split]
    groups = {"all": rows}
    if include_strata:
        groups.update({
            "single_chunk": [row for row in rows if not any(len(bundle) > 1 for bundle in data["evidence"][row["query_id"]])],
            "multi_chunk": [row for row in rows if any(len(bundle) > 1 for bundle in data["evidence"][row["query_id"]])],
        })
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
            if method == HYBRID_RERANK_METHOD:
                summaries[method][group_name][f"candidate_full_evidence@{HYBRID_RERANK_CANDIDATE_K}"] = (
                    mean(hybrid_candidate_sufficiency[row["query_id"]] for row in group_rows) if group_rows else None
                )
        for row in rows:
            qid = row["query_id"]
            multi = any(len(bundle) > 1 for bundle in data["evidence"][qid])
            prediction = {
                "run_id": "",  # filled after the run ID is allocated
                "split": split,
                "method": method,
                "query_id": qid,
                "group_id": row.get("group_id"),
                "evidence_pattern": "multi_chunk" if multi else "single_chunk",
                "sufficient_evidence_sets": [sorted(bundle) for bundle in data["evidence"][qid]],
                "top5_chunk_ids": rankings[method][qid][:TOP_K],
                "metrics": engine.query_metrics(rankings[method][qid], data["qrels"][qid], data["evidence"][qid]),
            }
            if method == RERANKER_METHOD:
                prediction["candidate_top20_chunk_ids"] = candidate_pools[qid]
                prediction["candidate_full_evidence@20"] = candidate_sufficiency[qid]
            if method == HYBRID_RERANK_METHOD:
                prediction[f"candidate_top{HYBRID_RERANK_CANDIDATE_K}_chunk_ids"] = hybrid_candidate_pools[qid]
                prediction[f"candidate_full_evidence@{HYBRID_RERANK_CANDIDATE_K}"] = hybrid_candidate_sufficiency[qid]
            predictions.append(prediction)
    return summaries, predictions


def shared_tie_metrics(ranked: list[str], scores: dict[str, float], relevant: set[str], evidence_sets: list[set[str]]) -> dict[str, float]:
    """Use deterministic top-5 membership with shared average ranks for exact score ties."""
    top = ranked[:TOP_K]
    base = engine.query_metrics(ranked, relevant, evidence_sets)
    positions: dict[str, float] = {}
    for chunk_id in top:
        score = scores.get(chunk_id, 0.0)
        tied = [other for other in top if scores.get(other, 0.0) == score]
        positions[chunk_id] = (sum(top.index(other) + 1 for other in tied) / len(tied))
    reciprocal = [1.0 / positions[chunk_id] for chunk_id in top if chunk_id in relevant]
    dcg = sum((1.0 / math.log2(positions[chunk_id] + 1.0)) for chunk_id in top if chunk_id in relevant)
    ideal = sum(1.0 / math.log2(rank + 1) for rank in range(1, min(len(relevant), TOP_K) + 1))
    base["mrr@5"] = max(reciprocal, default=0.0)
    base["ndcg@5"] = dcg / ideal if ideal else 0.0
    return base


def score_multichunk(data: dict[str, Any], rankings: dict[str, Any], scores: dict[str, Any]) -> dict[str, Any]:
    import numpy as np

    metric_names = ["full_evidence@5", "recall@5", "mrr@5", "ndcg@5"] + [f"hit@{k}" for k in range(1, TOP_K + 1)]
    query_ids = [row["query_id"] for row in data["queries"]]
    sizes = np.array([data["evidence_sizes"][qid] for qid in query_ids])
    group_indices = {"all": np.arange(len(query_ids))}
    group_indices.update({str(size): np.flatnonzero(sizes == size) for size in (2, 3, 5)})
    bootstrap_seed, resamples = 42, 2000
    random = np.random.default_rng(bootstrap_seed)
    samples = {group: random.choice(indices, size=(resamples, len(indices)), replace=True)
               for group, indices in group_indices.items()}

    rows = []
    for method in METHODS:
        values = []
        for qid in query_ids:
            ranked = rankings[method][qid]
            relevant = data["qrels"][qid]
            metrics = shared_tie_metrics(ranked, scores[method][qid], relevant, data["evidence"][qid])
            for k in range(1, TOP_K + 1):
                metrics[f"hit@{k}"] = float(any(chunk in relevant for chunk in ranked[:k]))
            values.append([metrics[name] for name in metric_names])
        values = np.array(values)
        groups = {}
        for group, indices in group_indices.items():
            group_values = values[indices]
            lower, upper = np.percentile(values[samples[group]].mean(axis=1), [2.5, 97.5], axis=0)
            groups[group] = {"n": len(indices), "full_evidence_questions": int(group_values[:, 0].sum()),
                             **dict(zip(metric_names, group_values.mean(axis=0).tolist())),
                             "ci95": {name: [float(lo), float(hi)] for name, lo, hi in zip(metric_names, lower, upper)}}
        overall = groups.pop("all")
        rows.append({"method": method, **overall, "by_evidence_size": groups})

    # max preserves the fixed method order on ties.
    selected = max(rows, key=lambda row: row["full_evidence_questions"])["method"]
    for row in rows:
        row["rank"] = 1 + sum(other["full_evidence_questions"] > row["full_evidence_questions"] for other in rows)
    return {"integrity": data["integrity"], "benchmark_n": len(query_ids), "results": rows,
            "selected_method": selected, "selection_metric": "macro full_evidence@5",
            "method_selection_tie_break": "fixed predeclared method order",
            "evidence_size_rule": "number of chunks in the smallest sufficient set",
            "full_evidence_rule": "top 5 contains every chunk in at least one sufficient set",
            "bootstrap": {"method": "query-level percentile", "confidence_level": 0.95,
                          "resamples": resamples, "seed": bootstrap_seed}}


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
        HYBRID_RERANK_METHOD: per_query_ms(bm25 + dense + stage_seconds["hybrid_fusion"]
                                           + stage_seconds["hybrid_cross_encoder_rerank"]),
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
    parser.add_argument("--smoke", action="store_true", help="import the full engine and exercise seven-method plumbing on synthetic rows")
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
        hybrid_docs = [{"_id": f"SYN-H{index:02d}", "text": f"synthetic hybrid passage {index:02d}"}
                       for index in range(40)]
        hybrid_ids = [row["_id"] for row in hybrid_docs]
        hybrid_bm25 = {"SYN-Q-01": hybrid_ids[::-1]}
        hybrid_dense = {"SYN-Q-01": hybrid_ids[::2] + hybrid_ids[1::2]}
        hybrid_rrf, _ = smoke_engine.rrf_rank(hybrid_bm25, {"SYN-Q-01": 10}, hybrid_dense, ["SYN-Q-01"])
        hybrid_pool_expected = hybrid_rrf["SYN-Q-01"][:HYBRID_RERANK_CANDIDATE_K]
        # SYN-H02 (synthetic score 2.0) is inside the RRF top-30; SYN-H17 (score 1.0) is ranked
        # outside it and must not be promoted, and all other candidates tie at 0.0 in RRF order.
        if "SYN-H02" not in hybrid_pool_expected or "SYN-H17" in hybrid_pool_expected:
            raise ValueError("synthetic hybrid RRF fixture no longer exercises in/out-of-pool candidates")
        hybrid_reranked, hybrid_pools, hybrid_candidate_ok, _, hybrid_scores = rerank_hybrid_top30(
            hybrid_rrf, hybrid_docs, queries, {"SYN-Q-01": [{"SYN-H02", "SYN-H17"}, {"SYN-H02", "SYN-H00"}]},
            SyntheticCrossEncoder(), include_scores=True,
        )
        _, _, hybrid_candidate_missing, _ = rerank_hybrid_top30(
            hybrid_rrf, hybrid_docs, queries, {"SYN-Q-01": [{"SYN-H02", "SYN-H17"}]}, SyntheticCrossEncoder(),
        )
        hybrid_top = hybrid_reranked["SYN-Q-01"]
        if (hybrid_pools["SYN-Q-01"] != hybrid_pool_expected or len(hybrid_pools["SYN-Q-01"]) != HYBRID_RERANK_CANDIDATE_K
                or hybrid_candidate_ok["SYN-Q-01"] != 1.0 or hybrid_candidate_missing["SYN-Q-01"] != 0.0
                or hybrid_top[0] != "SYN-H02"
                or hybrid_top[1:HYBRID_RERANK_CANDIDATE_K] != [c for c in hybrid_pool_expected if c != "SYN-H02"]
                or hybrid_top[HYBRID_RERANK_CANDIDATE_K:] != hybrid_rrf["SYN-Q-01"][HYBRID_RERANK_CANDIDATE_K:]
                or set(hybrid_scores["SYN-Q-01"]) != set(hybrid_pool_expected)):
            raise ValueError("synthetic hybrid RRF top-30 reranker smoke failed")
        hybrid_smoke_pools = {"SYN-Q-01": pools["SYN-Q-01"][:]}
        hybrid_smoke_ok = {"SYN-Q-01": 0.0}
        synthetic_data = {
            "split_queries": {"dev": [{"query_id": "SYN-Q-01", "group_id": "SYN-G-01",
                                         "evidence_pattern": "multi_chunk",
                                         "sufficient_evidence_sets": [sorted(evidence["SYN-Q-01"])],
                                         "qrel_chunk_ids": sorted(evidence["SYN-Q-01"][0])}], "test": []},
            "evidence": evidence,
            "qrels": {"SYN-Q-01": evidence["SYN-Q-01"][0]},
        }
        synthetic_summaries, synthetic_predictions = summarize_split(
            {method: reranked for method in METHODS}, synthetic_data, "dev", pools, candidate_ok,
            hybrid_candidate_pools=hybrid_smoke_pools, hybrid_candidate_sufficiency=hybrid_smoke_ok,
        )
        candidate_metric = synthetic_summaries[RERANKER_METHOD]["all"]["candidate_full_evidence@20"]
        if candidate_metric != 1.0:
            raise ValueError("synthetic candidate sufficiency metric smoke failed")
        hybrid_prediction = next(row for row in synthetic_predictions if row["method"] == HYBRID_RERANK_METHOD)
        if (synthetic_summaries[HYBRID_RERANK_METHOD]["all"]["candidate_full_evidence@30"] != 0.0
                or hybrid_prediction["candidate_full_evidence@30"] != 0.0
                or "candidate_top30_chunk_ids" not in hybrid_prediction
                or any("candidate_full_evidence@30" in synthetic_summaries[m]["all"] for m in METHODS[:-1])):
            raise ValueError("synthetic hybrid candidate sufficiency summary smoke failed")
        synthetic_latency = method_latency_ms_per_query({
            "bm25": 1.0, "tfidf": 2.0, "dense": 3.0, "hybrid_fusion": 0.1,
            "three_way_fusion": 0.2, "cross_encoder_rerank": 0.5, "hybrid_cross_encoder_rerank": 0.7,
        }, 1)
        if synthetic_latency[RERANKER_METHOD] != 2500.0 or synthetic_latency[HYBRID_RERANK_METHOD] != 4800.0:
            raise ValueError("synthetic reranker latency aggregation smoke failed")
        tie_metrics = shared_tie_metrics(["SYN-C01", "SYN-C02", "SYN-C03"],
                                         {"SYN-C01": 1.0, "SYN-C02": 1.0, "SYN-C03": 0.5},
                                         {"SYN-C02"}, [{"SYN-C02"}])
        if not math.isclose(tie_metrics["mrr@5"], 2.0 / 3.0):
            raise ValueError("synthetic exact-score shared-rank smoke failed")
        fake_counts = [3, 3, 2, 1, 1, 0, 0]
        fake_rows = [{"method": method, "benchmark_n": 7, "full_evidence_questions": count,
                      "full_evidence@5_display": f"{count} / 7 ({100.0 * count / 7:.2f}%)",
                      "full_evidence@5": count / 7, "recall@5": 0.6, "mrr@5": 0.4,
                      "ndcg@5": 0.45 + index / 100, "latency_ms_per_query": 1.0}
                     for index, (method, count) in enumerate(zip(METHODS, fake_counts))]
        fake_rows[1]["ndcg@5"] += 0.01
        fake_ranks = [1 + sum(other["full_evidence_questions"] > row["full_evidence_questions"] for other in fake_rows)
                      for row in fake_rows]
        fake_ids, hold_ids = {f"SYN-Q-{i:03d}" for i in range(7)}, {"SYN-HOLD-1", "SYN-HOLD-2", "SYN-HOLD-3", "SYN-HOLD-4"}
        for row, rank in zip(fake_rows, fake_ranks): row["rank"] = rank
        fake_report = render_v2_report(fake_rows, METHODS[0], "SYNTHETIC-RUN")
        if len(fake_rows) != len(METHODS) or fake_ranks[0] != fake_ranks[1] or fake_ranks[1] == fake_ranks[2] or fake_ranks[-1] != fake_ranks[-2] or fake_ids & hold_ids or len([line for line in fake_report if line.startswith("| ")]) != len(METHODS) + 1 or "3 / 7 (42.86%)" not in fake_report[10]:
            raise ValueError("synthetic seven-row shared-rank/exclusion report smoke failed")
        print(json.dumps({"status": "smoke_ok", "methods": METHODS,
                          "synthetic_candidate_k": len(pools["SYN-Q-01"]), "synthetic_top_k": TOP_K,
                          "synthetic_candidate_full_evidence@20": candidate_metric,
                          "synthetic_hybrid_candidate_k": len(hybrid_pools["SYN-Q-01"]),
                          "synthetic_hybrid_candidate_full_evidence@30": hybrid_candidate_ok["SYN-Q-01"],
                          "synthetic_primary_report_rows": len(fake_rows), "synthetic_full_evidence_k": fake_rows[0]["full_evidence_questions"], "synthetic_denominator": fake_rows[0]["benchmark_n"], "synthetic_shared_tie_rank": fake_ranks[0],
                          "synthetic_overlay_holds_scored": len(fake_ids & hold_ids),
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
    multichunk = load_multichunk(package["root"], data) if package["with_multichunk"] else None
    is_v2_benchmark = package["manifest"].get("package_id") in {"trunglam-rq1-kaggle-private-v2", "trunglam-rq1-kaggle-private-v3", "trunglam-rq1-kaggle-private-v4", "trunglam-rq1-kaggle-private-v5"}
    preflight = {**data["validation_counts"], "manifest_sha256": package["manifest_sha256"]}
    if multichunk:
        preflight[MULTICHUNK] = multichunk["integrity"]
    print("PREFLIGHT_OK " + json.dumps(preflight), flush=True)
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
        "profile": (("rq1-clean-single-benchmark-v3" if package["manifest"].get("package_id") == "trunglam-rq1-kaggle-private-v3" else "rq1-single-verified-population-benchmark-v2") if is_v2_benchmark else matrix["run_profile"]),
        "source_run_id": matrix["source_run_id"],
        "dataset_ref": args.expected_dataset_ref,
        "dataset_version": args.expected_dataset_version,
        "dataset_manifest_sha256": package["manifest_sha256"],
        "source_snapshot": package["manifest"].get("source_snapshot", {}),
        "methods": METHODS,
        "predeclared_method_configs": matrix["control_methods"] + matrix["additional_methods"],
        "method_matrix_sha256": sha256(MATRIX_PATH),
        "chunker": matrix["shared"]["chunker"],
        "top_k": TOP_K,
        "selection": ({"benchmark": "all verified scored IDs", "primary": "full_evidence@5",
                       "method_tie_break": "fixed predeclared method order"} if is_v2_benchmark else matrix["shared"]["selection"]),
        "test_status": (None if is_v2_benchmark else "seen_test_diagnostic"),
        "test_was_used_for_selection": False,
        "protocol": ("single benchmark over all verified scored IDs; historical split metadata used only for integrity provenance" if is_v2_benchmark else "legacy dev/test"),
    }
    if multichunk:
        config[MULTICHUNK] = multichunk["integrity"]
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

    def load_reranker() -> tuple[Any, float]:
        emit_stage("load_reranker_revision", RERANKER_REVISION)
        reranker_load_started = perf_counter()
        loaded = CrossEncoder(RERANKER_MODEL, revision=RERANKER_REVISION, max_length=RERANKER_MAX_LENGTH,
                              device="cpu", local_files_only=False)
        load_seconds = perf_counter() - reranker_load_started
        emit_stage("reranker_loaded", RERANKER_REVISION)
        probe_reranker(loaded)
        return loaded, load_seconds

    # Sequential model residency for the single-benchmark path: the encoder is only needed for
    # dense encoding, so it is freed before the CrossEncoder is loaded. The legacy dev/test path
    # re-encodes test queries later and therefore keeps both models resident as before.
    reranker = None
    reranker_model_load_seconds = 0.0
    if not is_v2_benchmark:
        reranker, reranker_model_load_seconds = load_reranker()

    all_rankings: dict[str, dict[str, dict[str, list[str]]]] = {}
    all_scores: dict[str, dict[str, dict[str, dict[str, float]]]] = {}
    candidate_pools_by_split: dict[str, dict[str, list[str]]] = {}
    candidate_sufficiency_by_split: dict[str, dict[str, float]] = {}
    hybrid_candidate_pools_by_split: dict[str, dict[str, list[str]]] = {}
    hybrid_candidate_sufficiency_by_split: dict[str, dict[str, float]] = {}
    timings_by_split: dict[str, dict[str, float]] = {}
    dense_doc_vectors = None
    warnings: list[dict[str, Any]] = []
    method_config = json.loads(MATRIX_PATH.read_text(encoding="utf-8"))

    splits = ("benchmark",) if is_v2_benchmark else ("dev",)
    multichunk_results = None
    if multichunk:
        splits += (MULTICHUNK,)
    for split in splits:
        is_multichunk = split == MULTICHUNK
        queries = multichunk["queries"] if is_multichunk else data["split_queries"][split]
        evidence = multichunk["evidence"] if is_multichunk else data["evidence_by_query"]
        stage_timings: dict[str, float] = {}
        if not is_v2_benchmark: emit_stage("bm25_dev")
        stage_started = perf_counter()
        bm25, bm25_scores, bm25_positive = engine.bm25_rank(data["docs"], queries)
        stage_timings["bm25"] = perf_counter() - stage_started
        if not is_v2_benchmark: emit_stage("tfidf_dev")
        stage_started = perf_counter()
        tfidf, tfidf_scores, tfidf_positive, _ = engine.tfidf_rank(data["docs"], queries)
        stage_timings["tfidf"] = perf_counter() - stage_started
        if not is_v2_benchmark: emit_stage("dense_encode_dev")
        stage_started = perf_counter()
        if is_multichunk:
            dense, dense_scores = multichunk_dense
        else:
            dense, dense_scores, dense_doc_vectors, dense_config = engine.encode_dense(model, data["docs"], queries)
            stage_timings["dense"] = perf_counter() - stage_started
            if multichunk:
                # Preserve v5 encoder batches and reuse its corpus embeddings.
                multichunk_dense = engine.encode_dense_queries(model, data["docs"], dense_doc_vectors, multichunk["queries"])
        if not is_v2_benchmark: emit_stage("rrf_dev")
        stage_started = perf_counter()
        hybrid, hybrid_scores = engine.rrf_rank(bm25, bm25_positive, dense, [row["query_id"] for row in queries])
        stage_timings["hybrid_fusion"] = perf_counter() - stage_started
        stage_started = perf_counter()
        three_way, three_way_scores = three_way_rrf(bm25, bm25_positive, tfidf, tfidf_positive, dense, [row["query_id"] for row in queries])
        stage_timings["three_way_fusion"] = perf_counter() - stage_started
        if reranker is None:
            # Dense rankings and document vectors are already in memory; drop the encoder first.
            model = None
            gc.collect()
            reranker, reranker_model_load_seconds = load_reranker()
        if not is_v2_benchmark: emit_stage("tfidf_rerank_dev", RERANKER_REVISION)
        rerank_result = rerank_tfidf_top20(
            tfidf, data["docs"], queries, evidence, reranker, include_scores=is_v2_benchmark,
        )
        if is_v2_benchmark:
            reranked, candidate_pools, candidate_sufficiency, stage_timings["cross_encoder_rerank"], reranker_scores = rerank_result
        else:
            reranked, candidate_pools, candidate_sufficiency, stage_timings["cross_encoder_rerank"] = rerank_result
        (hybrid_reranked, hybrid_candidate_pools, hybrid_candidate_sufficiency,
         stage_timings["hybrid_cross_encoder_rerank"], hybrid_reranker_scores) = rerank_hybrid_top30(
            hybrid, data["docs"], queries, evidence, reranker, include_scores=True,
        )
        all_rankings[split] = {
            "bm25": bm25, "tfidf": tfidf, "dense": dense,
            "hybrid_bm25_dense_rrf": hybrid, ADDITIONAL_METHOD: three_way, RERANKER_METHOD: reranked,
            HYBRID_RERANK_METHOD: hybrid_reranked,
        }
        all_scores[split] = {
            "bm25": bm25_scores, "tfidf": tfidf_scores, "dense": dense_scores,
            "hybrid_bm25_dense_rrf": hybrid_scores, ADDITIONAL_METHOD: three_way_scores,
            HYBRID_RERANK_METHOD: hybrid_reranker_scores,
        }
        if is_v2_benchmark:
            all_scores[split][RERANKER_METHOD] = reranker_scores
        if is_multichunk:
            multichunk_results = score_multichunk(multichunk, all_rankings[split], all_scores[split])
            continue
        candidate_pools_by_split[split] = candidate_pools
        candidate_sufficiency_by_split[split] = candidate_sufficiency
        hybrid_candidate_pools_by_split[split] = hybrid_candidate_pools
        hybrid_candidate_sufficiency_by_split[split] = hybrid_candidate_sufficiency
        timings_by_split[split] = stage_timings
        for method, positive_counts in (("bm25", bm25_positive), ("tfidf", tfidf_positive)):
            for qid, count in positive_counts.items():
                if count < TOP_K:
                    warnings.append({"split": split, "method": method, "query_id": qid,
                                     "warning": "fewer_than_5_positive_score_matches; zero-score fallback remains chunk-ID ordered",
                                     "positive_score_matches": count})
    metric_bucket = "benchmark" if is_v2_benchmark else "dev"
    dev_metrics, dev_predictions = summarize_split(
        all_rankings[metric_bucket], data, metric_bucket, candidate_pools_by_split[metric_bucket],
        candidate_sufficiency_by_split[metric_bucket], include_strata=not is_v2_benchmark,
        hybrid_candidate_pools=hybrid_candidate_pools_by_split[metric_bucket],
        hybrid_candidate_sufficiency=hybrid_candidate_sufficiency_by_split[metric_bucket],
    )
    if is_v2_benchmark:
        run_v2_benchmark_report(args, package, data, matrix, output_dir, run_id, started,
                                dev_metrics, dev_predictions, all_rankings["benchmark"],
                                all_scores["benchmark"], all_scores["benchmark"][RERANKER_METHOD], timings_by_split["benchmark"],
                                warnings, reranker_model_load_seconds, method_config, engine, multichunk_results)
        return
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
    (hybrid_reranked, hybrid_candidate_pools, hybrid_candidate_sufficiency,
     stage_timings["hybrid_cross_encoder_rerank"], hybrid_reranker_scores) = rerank_hybrid_top30(
        hybrid, data["docs"], queries, data["evidence_by_query"], reranker, include_scores=True,
    )
    all_rankings["test"] = {"bm25": bm25, "tfidf": tfidf, "dense": dense,
                             "hybrid_bm25_dense_rrf": hybrid, ADDITIONAL_METHOD: three_way,
                             RERANKER_METHOD: reranked, HYBRID_RERANK_METHOD: hybrid_reranked}
    all_scores["test"] = {"bm25": bm25_scores, "tfidf": tfidf_scores, "dense": dense_scores,
                           "hybrid_bm25_dense_rrf": hybrid_scores, ADDITIONAL_METHOD: three_way_scores,
                           HYBRID_RERANK_METHOD: hybrid_reranker_scores}
    candidate_pools_by_split["test"] = candidate_pools
    candidate_sufficiency_by_split["test"] = candidate_sufficiency
    hybrid_candidate_pools_by_split["test"] = hybrid_candidate_pools
    hybrid_candidate_sufficiency_by_split["test"] = hybrid_candidate_sufficiency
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
        hybrid_candidate_pools=hybrid_candidate_pools_by_split["test"],
        hybrid_candidate_sufficiency=hybrid_candidate_sufficiency_by_split["test"],
    )
    predictions = dev_predictions + test_predictions
    for row in predictions:
        row["run_id"] = run_id
    (output_dir / "predictions.jsonl").write_text(
        "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in predictions), encoding="utf-8")
    write_json(output_dir / "warnings.json", warnings)

    comparison = None
    if "baseline_metrics" in data:
        baseline_metrics = data["baseline_metrics"]["splits"]
        comparison = {split: {method: {
            metric: round(results[method]["all"][metric] - baseline_metrics[split][method]["all"][metric], 12)
            for metric in ("recall@5", "mrr@5", "ndcg@5", "full_evidence@5")
        } for method in BASELINE_METHODS} for split, results in (("dev", dev_metrics), ("test", test_metrics))}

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
        "latency_definition": "Per-method split-stage wall time divided by query count; shared index/encode work is amortized; model loading excluded. TF-IDF reranker includes the TF-IDF stage plus candidate assembly and CrossEncoder scoring; the hybrid reranker includes BM25, dense, RRF fusion, candidate assembly and CrossEncoder scoring.",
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
            HYBRID_RERANK_METHOD: {"candidate_retriever": "hybrid_bm25_dense_rrf (equal-weight RRF, positive BM25 plus full dense)",
                                   "rrf_k": RRF_K, "candidate_k": HYBRID_RERANK_CANDIDATE_K,
                                   "model": RERANKER_MODEL, "revision": RERANKER_REVISION,
                                   "max_pair_tokens": RERANKER_MAX_LENGTH, "device": "cpu",
                                   "batch_size": RERANKER_BATCH_SIZE, "tie_break": "preserve RRF candidate order",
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


def render_v2_report(rows: list[dict[str, Any]], selected: str, run_id: str, protocol_text: str | None = None) -> list[str]:
    benchmark_n = rows[0].get("benchmark_n") if rows else 0
    if len(rows) != len(METHODS) or not isinstance(benchmark_n, int) or benchmark_n < 1 or any(row.get("benchmark_n") != benchmark_n for row in rows):
        raise ValueError("primary report must contain one row per fixed method with one verified benchmark denominator")
    lines = ["# Trung Lâm RQ1 retrieval benchmark", "", f"Run ID: `{run_id}`", "",
             protocol_text or f"All {benchmark_n} verified scored question IDs were evaluated together as one benchmark. Historical split fields are retained only as provenance and were not used for selection, scheduling, stratification, or reporting. No independent test claim is made.", "",
             f"Selected method by full-evidence@5: `{selected}`. Methods with the same integer full-evidence pass count share a rank; fixed method order breaks a selection tie.", "",
             f"| Method | Benchmark n | Full-evidence@5 (k / {benchmark_n}, %) | Recall@5 | MRR@5 | nDCG@5 | Latency ms/query | Rank |",
             "|---|---:|---:|---:|---:|---:|---:|---:|"]
    for row in rows:
        lines.append(f"| {row['method']} | {benchmark_n} | {row['full_evidence@5_display']} | {row['recall@5']:.4f} | {row['mrr@5']:.4f} | {row['ndcg@5']:.4f} | {row['latency_ms_per_query']:.3f} | {row['rank']} |")
    if len([line for line in lines if line.startswith("| ")]) != len(METHODS) + 1:
        raise ValueError("primary markdown report must contain a header plus one row per fixed method")
    return lines


def run_v2_benchmark_report(args: Any, package: dict[str, Any], data: dict[str, Any], matrix: dict[str, Any],
                           output_dir: Path, run_id: str, started: str, raw_metrics: dict[str, Any],
                           predictions: list[dict[str, Any]], rankings: dict[str, dict[str, list[str]]],
                           score_maps: dict[str, dict[str, dict[str, float]]], reranker_scores: dict[str, dict[str, float]],
                           stage_seconds: dict[str, float], warnings: list[dict[str, Any]],
                           model_load_seconds: float, method_config: dict[str, Any], engine: Any,
                           multichunk_results: dict[str, Any] | None = None) -> None:
    queries = data["split_queries"]["benchmark"]
    benchmark_n = len({row["query_id"] for row in queries})
    if not queries or benchmark_n != len(queries):
        raise ValueError("v2 report requires a nonempty unique verified benchmark population")
    rows = []
    for method in METHODS:
        values = []
        for query in queries:
            qid = query["query_id"]
            scores = reranker_scores[qid] if method == RERANKER_METHOD else score_maps[method][qid]
            values.append(shared_tie_metrics(rankings[method][qid], scores, data["qrels"][qid], data["evidence"][qid]))
        full_evidence_questions = sum(
            1 for prediction in predictions
            if prediction["method"] == method and prediction["metrics"]["full_evidence@5"] == 1.0
        )
        rows.append({
            "method": method, "benchmark_n": len(values),
            "full_evidence_questions": full_evidence_questions,
            "full_evidence@5_display": f"{full_evidence_questions} / {benchmark_n} ({100.0 * full_evidence_questions / benchmark_n:.2f}%)",
            "full_evidence@5": full_evidence_questions / benchmark_n,
            "recall@5": mean(item["recall@5"] for item in values),
            "mrr@5": mean(item["mrr@5"] for item in values),
            "ndcg@5": mean(item["ndcg@5"] for item in values),
            "latency_ms_per_query": method_latency_ms_per_query(stage_seconds, len(queries))[method],
        })
    if len(rows) != len(METHODS) or any(row["benchmark_n"] != benchmark_n for row in rows):
        raise ValueError("primary report must have exactly one row per fixed method and the verified denominator")
    order = {method: index for index, method in enumerate(METHODS)}
    selected = sorted(rows, key=lambda row: (-row["full_evidence_questions"], order[row["method"]]))[0]["method"]
    rank_by_method = {row["method"]: 1 + sum(other["full_evidence_questions"] > row["full_evidence_questions"] for other in rows) for row in rows}
    for row in rows: row["rank"] = rank_by_method[row["method"]]
    for row in predictions:
        row.pop("split", None)
        if package["manifest"].get("package_id") == "trunglam-rq1-kaggle-private-v3":
            row.pop("group_id", None)
            row.pop("evidence_pattern", None)
        row["metrics"] = shared_tie_metrics(
            rankings[row["method"]][row["query_id"]],
            reranker_scores[row["query_id"]] if row["method"] == RERANKER_METHOD else score_maps[row["method"]][row["query_id"]],
            data["qrels"][row["query_id"]], data["evidence"][row["query_id"]],
        )
    for row in predictions: row["run_id"] = run_id
    (output_dir / "predictions.jsonl").write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in predictions), encoding="utf-8")
    write_json(output_dir / "warnings.json", warnings)
    metrics = {
        "run_id": run_id, "status": "completed", "started_at_utc": started, "completed_at_utc": now(),
        "benchmark_n": benchmark_n, "methods": METHODS, "method_ranks_shared_on_equal_full_evidence_question_count": True,
        "selected_method": selected, "selection_metric": "macro full_evidence@5 on all verified scored IDs",
        "method_selection_tie_break": "fixed predeclared method order", "primary_results": rows,
        "configuration": {
            "predeclared_method_matrix_sha256": sha256(MATRIX_PATH),
            "fixed_configurations": method_config["control_methods"] + method_config["additional_methods"],
            "top_k": TOP_K,
            "exact_score_tie_policy": "deterministic chunk-ID/candidate-order top-5 membership; MRR and nDCG use average shared rank for exact equal scores",
            "latency_definition": "per-method total benchmark stage wall time divided by the verified scored-question count; model loading excluded",
        },
        "integrity": {"dataset_ref": args.expected_dataset_ref, "dataset_version": args.expected_dataset_version,
                      "dataset_manifest_sha256": package["manifest_sha256"], "file_sha256": data["file_hashes"],
                      "scored_ids": benchmark_n, "corpus_chunks_indexed": len(data["docs"]), "qrel_pairs": len(data["qrel_rows"])},
        "warnings": {"lexical_zero_score_warnings": len(warnings), "runtime_errors": 0},
        "reranker_model_load_seconds_excluded": round(model_load_seconds, 3),
        "candidate_pool_full_evidence": {
            RERANKER_METHOD: {"candidate_k": RERANKER_CANDIDATE_K,
                              "rate": raw_metrics[RERANKER_METHOD]["all"]["candidate_full_evidence@20"]},
            HYBRID_RERANK_METHOD: {"candidate_k": HYBRID_RERANK_CANDIDATE_K,
                                   "rate": raw_metrics[HYBRID_RERANK_METHOD]["all"][f"candidate_full_evidence@{HYBRID_RERANK_CANDIDATE_K}"]},
            "definition": "macro rate of questions whose pre-rerank candidate pool contains at least one complete OR evidence bundle (all AND chunks present)",
        },
    }
    if multichunk_results is not None:
        metrics[MULTICHUNK] = multichunk_results
    write_json(output_dir / "metrics.json", metrics)
    report_protocol = ("The clean v3/v4 input contains one scored question set and no split or hold fields; all verified scored IDs were evaluated together. No independent test claim is made."
                       if package["manifest"].get("package_id") in {"trunglam-rq1-kaggle-private-v3", "trunglam-rq1-kaggle-private-v4", "trunglam-rq1-kaggle-private-v5"}
                       else f"All {benchmark_n} verified scored question IDs were evaluated together as one benchmark. Historical split fields are retained only as provenance and were not used for selection, scheduling, stratification, or reporting. No independent test claim is made.")
    lines = render_v2_report(rows, selected, run_id, report_protocol)
    (output_dir / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    names = ["run_config.json", "run_started.json", "predictions.jsonl", "warnings.json", "metrics.json", "report.md"]
    manifest = {"run_id": run_id, "status": "completed", "started_at_utc": started,
                "completed_at_utc": metrics["completed_at_utc"], "dataset_ref": args.expected_dataset_ref,
                "dataset_version": args.expected_dataset_version, "dataset_manifest_sha256": package["manifest_sha256"],
                "method_matrix_sha256": sha256(MATRIX_PATH), "input_sha256": data["file_hashes"],
                "output_sha256": {name: sha256(output_dir / name) for name in names},
                "counts": data["validation_counts"], "selected_method": selected,
                "protocol": "single benchmark over all verified scored IDs", "model_loaded_local_or_downloaded_by_name_revision": True}
    if multichunk_results is not None:
        manifest[MULTICHUNK] = multichunk_results["integrity"]
    write_json(output_dir / "run_manifest.json", manifest)
    emit_stage("write_metrics")
    print("RUN_COMPLETED " + json.dumps({"run_id": run_id, "status": "completed",
          "selected_method": selected, "run_manifest_sha256": sha256(output_dir / "run_manifest.json")}), flush=True)


def write_report(path: Path, metrics: dict[str, Any]) -> None:
    lines = [
        "# Trung Lâm RQ1 expanded retrieval run",
        "",
        f"Run ID: `{metrics['run_id']}`",
        "",
        "Test72 is a previously viewed test set and is reported as a seen-test diagnostic. It was not used to select a configuration.",
        "",
        "| Split | Method | n | Recall@5 | MRR@5 | nDCG@5 | Full-evidence@5 | Candidate full evidence (@20 TF-IDF / @30 RRF) | Latency ms/query |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for split in ("dev", "test"):
        for method in METHODS:
            row = metrics["splits"][split][method]["all"]
            candidate_rate = row.get("candidate_full_evidence@20", row.get(f"candidate_full_evidence@{HYBRID_RERANK_CANDIDATE_K}"))
            candidate_cell = f"{candidate_rate:.4f}" if candidate_rate is not None else "—"
            latency = metrics["latency_ms_per_query"][split][method]
            lines.append(f"| {split} | {method} | {row['n']} | {row['recall@5']:.4f} | {row['mrr@5']:.4f} | {row['ndcg@5']:.4f} | {row['full_evidence@5']:.4f} | {candidate_cell} | {latency:.3f} |")
    lines.extend(["", f"Selected on dev only: `{metrics['selected_on_dev']}`.", "", "Candidate full evidence is the rate whose TF-IDF top-20 (or BM25+dense RRF top-30) candidate pool contains at least one complete OR evidence bundle (all AND chunks present). Latency is split-stage wall time/query, amortizes shared index/encoding work, and excludes model loading.", "", "Test multi-chunk rows: 7; reported descriptively, not used for selection.", ""])
    path.write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()
