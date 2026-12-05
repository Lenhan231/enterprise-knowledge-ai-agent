#!/usr/bin/env python3
"""Validate package paths, SHA-256 entries, and supplemental draft JSONL."""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
from typing import Any


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def safe_file(root: Path, relative: str) -> Path:
    rel = PurePosixPath(relative)
    if rel.is_absolute() or ".." in rel.parts or not rel.parts:
        raise ValueError(f"unsafe manifest path: {relative!r}")
    target = (root / Path(*rel.parts)).resolve()
    if target != root and root not in target.parents:
        raise ValueError(f"manifest path escapes package root: {relative!r}")
    if not target.is_file():
        raise ValueError(f"manifest path is not a regular file: {relative!r}")
    return target


def check_candidate_rows(path: Path) -> int:
    required = {
        "candidate_id",
        "candidate_group_id",
        "source_page_id",
        "source_url",
        "question",
        "expected_answer",
        "atomic_claims",
        "sufficient_evidence_sets",
        "source_excerpts",
        "existing_query_overlap_check",
        "review_status",
    }
    count = 0
    for line_no, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        try:
            row: dict[str, Any] = json.loads(line)
        except json.JSONDecodeError as exc:
            raise ValueError(f"{path.name}:{line_no}: invalid JSON: {exc.msg}") from exc
        missing = required - row.keys()
        if missing:
            raise ValueError(f"{path.name}:{line_no}: missing fields {sorted(missing)}")
        if row["review_status"] != "candidate_pending_human_review":
            raise ValueError(f"{path.name}:{line_no}: unexpected review_status")
        bundles = row["sufficient_evidence_sets"]
        if not isinstance(bundles, list) or not bundles:
            raise ValueError(f"{path.name}:{line_no}: expected at least one evidence bundle")
        for bundle in bundles:
            if not isinstance(bundle, list) or len(bundle) < 2 or len(set(bundle)) != len(bundle):
                raise ValueError(f"{path.name}:{line_no}: each AND bundle needs 2+ unique chunk IDs")
        excerpt_ids = {
            item.get("chunk_id")
            for item in row["source_excerpts"]
            if isinstance(item, dict) and isinstance(item.get("chunk_id"), str)
        }
        bundle_ids = {chunk_id for bundle in bundles for chunk_id in bundle}
        if not bundle_ids <= excerpt_ids:
            raise ValueError(f"{path.name}:{line_no}: evidence bundle lacks source excerpts")
        count += 1
    return count


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path, help="package manifest JSON")
    parser.add_argument("package_root", type=Path, help="root for manifest-relative file paths")
    args = parser.parse_args()

    manifest = json.loads(args.manifest.read_text(encoding="utf-8"))
    if manifest.get("schema_version") != "1.0":
        raise ValueError("schema_version must be '1.0'")
    if not manifest.get("package_id") or not isinstance(manifest.get("files"), list):
        raise ValueError("manifest needs package_id and files[]")

    root = args.package_root.resolve()
    seen: set[str] = set()
    candidate_count = 0
    for entry in manifest["files"]:
        relative = entry.get("path")
        expected = entry.get("sha256")
        role = entry.get("role")
        if not isinstance(relative, str) or relative in seen:
            raise ValueError(f"missing or duplicate manifest path: {relative!r}")
        seen.add(relative)
        if not isinstance(expected, str) or len(expected) != 64:
            raise ValueError(f"invalid SHA-256 for {relative!r}")
        path = safe_file(root, relative)
        actual = sha256_file(path)
        if actual != expected:
            raise ValueError(f"SHA-256 mismatch for {relative}: {actual}")
        if role == "multievidence_draft_jsonl":
            candidate_count += check_candidate_rows(path)

    print(f"OK: {len(seen)} manifest files verified; {candidate_count} multi-evidence draft rows checked")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
