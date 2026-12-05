#!/usr/bin/env python3
"""Build a minimal, versioned private RQ1 Kaggle transfer package."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import shutil
from pathlib import Path, PurePosixPath
from typing import Any


SOURCE_MANIFEST_SHA256 = "96e15565faa289b80c5e121ba9d95860810d22902ebfd76465ff9b3ed0ce604a"
SOURCE_PACKAGE_ID = "trunglam-internal-2026-12-05"
DATASET_REF = "ltrngnhn/trunglam-rq1-eval-20261205"
TRANSFER_PACKAGE_ID = "trunglam-rq1-kaggle-private-v1"

COPY_FILES = {
    "frozen/run01/input/corpus.jsonl": "frozen/run01/input/corpus.jsonl",
    "frozen/run01/input/run-only/evidence_bundles.jsonl": "frozen/run01/input/run-only/evidence_bundles.jsonl",
    "frozen/run01/input/run-only/qrels.tsv": "frozen/run01/input/run-only/qrels.tsv",
    "frozen/run01/input/run-only/run_exclusion_overlay.tsv": "frozen/run01/input/run-only/run_exclusion_overlay.tsv",
    "frozen/run01/input/run-only/run_population.tsv": "frozen/run01/input/run-only/run_population.tsv",
    "frozen/run01/input/provenance/chunks-manifest.json": "frozen/run01/input/provenance/chunks-manifest.json",
    "frozen/run01/input/provenance/split-manifest.json": "frozen/run01/input/provenance/split-manifest.json",
    "frozen/run01/output/dev_predictions.jsonl": "frozen/run01/output/dev_predictions.jsonl",
    "frozen/run01/output/dev_selection.json": "frozen/run01/output/dev_selection.json",
    "frozen/run01/output/metrics.json": "frozen/run01/output/metrics.json",
    "frozen/run01/output/run_config.json": "frozen/run01/output/run_config.json",
    "frozen/run01/output/run_manifest.json": "frozen/run01/output/run_manifest.json",
    "frozen/run01/output/test_predictions.jsonl": "frozen/run01/output/test_predictions.jsonl",
}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def safe_source(root: Path, rel: str) -> Path:
    pure = PurePosixPath(rel)
    if pure.is_absolute() or ".." in pure.parts:
        raise ValueError(f"unsafe package path: {rel}")
    path = (root / Path(*pure.parts)).resolve()
    if root.resolve() not in path.parents or not path.is_file():
        raise FileNotFoundError(f"missing or unsafe package file: {rel}")
    return path


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def read_tsv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as stream:
        return list(csv.DictReader(stream, delimiter="\t"))


def write_json(path: Path, value: Any) -> None:
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def verify_source(source: Path) -> dict[str, Any]:
    manifest_path = source / "manifest.json"
    if sha256(manifest_path) != SOURCE_MANIFEST_SHA256:
        raise ValueError("source RQ1 package manifest SHA-256 mismatch")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("package_id") != SOURCE_PACKAGE_ID or manifest.get("package_status") != "frozen_run":
        raise ValueError("source package identity/status mismatch")
    entries = {entry["path"]: entry["sha256"] for entry in manifest["files"]}
    if len(entries) != len(manifest["files"]):
        raise ValueError("duplicate source manifest paths")
    for rel, expected in entries.items():
        if sha256(safe_source(source, rel)) != expected:
            raise ValueError(f"source file hash mismatch: {rel}")
    return {"manifest": manifest, "manifest_sha256": SOURCE_MANIFEST_SHA256, "file_hashes": entries}


def build(source: Path, destination: Path) -> dict[str, Any]:
    source = source.expanduser().resolve()
    destination = destination.expanduser().resolve()
    verified = verify_source(source)
    if destination.exists() and any(destination.iterdir()):
        raise FileExistsError("destination must be new or empty; refusing to overwrite a staged package")
    destination.mkdir(parents=True, exist_ok=True)

    copied: dict[str, str] = {}
    for src_rel, dst_rel in COPY_FILES.items():
        src = safe_source(source, src_rel)
        dst = destination / dst_rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dst)
        copied[dst_rel] = sha256(dst)

    input_root = source / "frozen/run01/input"
    gt = json.loads((input_root / "gt-neutral-style.json").read_text(encoding="utf-8"))
    gt_by_id = {row["_id"]: row for row in gt["queries"]}
    population = read_tsv(input_root / "run-only/run_population.tsv")
    query_rows = []
    for row in population:
        source_row = gt_by_id.get(row["query_id"])
        if source_row is None:
            raise ValueError("run population contains an ID missing from the locked source GT")
        query_rows.append({
            "query_id": row["query_id"],
            "text": source_row["text"],
            "group_id": row["group_id"],
            "split": row["split"],
        })
    query_rows.sort(key=lambda row: (row["split"], row["query_id"]))
    if len(query_rows) != 346 or sum(row["split"] == "dev" for row in query_rows) != 274 or sum(row["split"] == "test" for row in query_rows) != 72:
        raise ValueError("derived RQ1 query-only population does not match 274/72")
    queries_path = destination / "frozen/run01/input/run-only/queries.jsonl"
    queries_path.parent.mkdir(parents=True, exist_ok=True)
    queries_path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in query_rows), encoding="utf-8")
    copied["frozen/run01/input/run-only/queries.jsonl"] = sha256(queries_path)

    source_run_manifest = json.loads((source / "frozen/run01/output/run_manifest.json").read_text(encoding="utf-8"))
    run_config = json.loads((source / "frozen/run01/output/run_config.json").read_text(encoding="utf-8"))
    corpus_sha = verified["file_hashes"]["frozen/run01/input/corpus.jsonl"]
    gt_sha = verified["file_hashes"]["frozen/run01/input/gt-neutral-style.json"]
    query_sha = copied["frozen/run01/input/run-only/queries.jsonl"]
    population_sha = verified["file_hashes"]["frozen/run01/input/run-only/run_population.tsv"]
    qrels_sha = verified["file_hashes"]["frozen/run01/input/run-only/qrels.tsv"]
    evidence_sha = verified["file_hashes"]["frozen/run01/input/run-only/evidence_bundles.jsonl"]
    overlay_sha = verified["file_hashes"]["frozen/run01/input/run-only/run_exclusion_overlay.tsv"]
    run_manifest_sha = verified["file_hashes"]["frozen/run01/output/run_manifest.json"]

    release = {
        "dataset_ref": DATASET_REF,
        "version": 1,
        "package_id": TRANSFER_PACKAGE_ID,
        "scope": "private RQ1 retrieval evaluation only",
    }
    write_json(destination / "release.json", release)
    copied["release.json"] = sha256(destination / "release.json")

    (destination / "README.md").write_text(
        "# Trung Lâm RQ1 private transfer package\n\n"
        "This package contains only the fixed RQ1 retrieval snapshot, run01 comparison outputs, and query-only rows for the 346 scored cases. "
        "It excludes the full source-page index, answer text, answerability/rejected rows, archived pilots, notebooks, failed logs, and RQ2/RQ3 materials.\n\n"
        "The corpus bytes, 274/72 run population, qrels, evidence bundles, exclusion overlay, and run01 comparison outputs are copied unchanged. "
        "Query text is derived from the source GT for the run population; reference answers and answerability cases are not included.\n\n"
        "Access is restricted to the authorized private Kaggle RQ1 run. Do not redistribute or make public.\n",
        encoding="utf-8",
    )
    copied["README.md"] = sha256(destination / "README.md")
    (destination / "DATA_CARD.md").write_text(
        "# Private RQ1 transfer data card\n\n"
        "- Package: `trunglam-rq1-kaggle-private-v1`; scope: retrieval evaluation only.\n"
        "- Source snapshot: 119 HTML-derived pages, 619 sentence chunks; corpus SHA-256 `" + corpus_sha + "`.\n"
        "- Chunking: sentence-aware, maximum 600 characters, zero overlap.\n"
        "- Query set: 346 query-only rows, 274 dev / 72 test. Test72 was scored in run01 and remains a seen-test diagnostic.\n"
        "- Labels: 432 qrel pairs and 346 AND/OR sufficient-evidence bundles. Test labels are evaluation-only; there is no train split.\n"
        "- The original full GT is not copied. No reference answers, answerability cases, rejected rows, archive material, notebooks, or credentials are included.\n"
        "- Source-owner authority for this private RQ1 Kaggle use was confirmed by the project owner on 2026-12-05. This is not a public data license.\n"
        "- Public corporate contact information present in the source corpus is retained byte-for-byte because the exact 619-chunk corpus is a locked RQ1 input; no text values are copied into this card or the runner logs.\n",
        encoding="utf-8",
    )
    copied["DATA_CARD.md"] = sha256(destination / "DATA_CARD.md")

    source_snapshot = {
        "source_package_id": SOURCE_PACKAGE_ID,
        "source_manifest_sha256": verified["manifest_sha256"],
        "source_run_id": source_run_manifest["run_id"],
        "source_run_manifest_sha256": run_manifest_sha,
        "source_gt_sha256_not_transferred": gt_sha,
        "source_documents_sha256_not_transferred": verified["file_hashes"]["frozen/run01/input/documents.jsonl"],
        "corpus_sha256": corpus_sha,
        "query_only_sha256": query_sha,
        "run_population_sha256": population_sha,
        "qrels_sha256": qrels_sha,
        "evidence_bundles_sha256": evidence_sha,
        "run_exclusion_overlay_sha256": overlay_sha,
        "split_counts": {"dev": 274, "test": 72},
        "test_status": "seen_test_diagnostic",
    }
    entries = [
        {"path": rel, "sha256": digest}
        for rel, digest in sorted(copied.items())
    ]
    manifest = {
        "schema_version": "1.0",
        "package_id": TRANSFER_PACKAGE_ID,
        "package_status": "frozen_run_transfer",
        "hash_algorithm": "sha256",
        "file_count": len(entries),
        "files": entries,
        "source_snapshot": source_snapshot,
    }
    write_json(destination / "manifest.json", manifest)
    copied["manifest.json"] = sha256(destination / "manifest.json")
    checksum_text = "".join(f"{copied[path]}  {path}\n" for path in sorted(copied))
    (destination / "SHA256SUMS.txt").write_text(checksum_text, encoding="utf-8")

    metadata = {
        "title": "Trung Lam RQ1 Private Evaluation",
        "subtitle": "Authorized private retrieval evaluation snapshot",
        "id": DATASET_REF,
        "licenses": [{"name": "other"}],
        "description": "Authorized private RQ1 retrieval evaluation only. Contains no training split and is not licensed for public redistribution.",
    }
    write_json(destination / "dataset-metadata.json", metadata)
    return {
        "package_id": TRANSFER_PACKAGE_ID,
        "dataset_ref": DATASET_REF,
        "payload_files": len(entries),
        "manifest_sha256": copied["manifest.json"],
        "corpus_sha256": corpus_sha,
        "query_only_sha256": query_sha,
        "split_counts": {"dev": 274, "test": 72},
        "output_files": sorted(copied),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-rq1-package", type=Path, required=True)
    parser.add_argument("--destination", type=Path, required=True)
    args = parser.parse_args()
    result = build(args.source_rq1_package, args.destination)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
