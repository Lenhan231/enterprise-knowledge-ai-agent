"""Verify the private dataset release, inventory and source provenance."""

from __future__ import annotations

import csv
import hashlib
import json
import re
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any


SOURCE_HTML_ARCHIVE_SHA256 = "026ab6e9a282e6cae92d0489a156fbaf62b9065c9981ae98fd1989324b6e4cbf"
SOURCE_HTML_INDEX_SHA256 = "a2715315a85f582ee54e7321f7af83e7ef679103b7e1b7334f16f1dde66f4fbf"
SOURCE_TEXT_INDEX_SHA256 = "2d0847c031fadd4c00bf3992024535d23e4932545ef4733f61da9231b2d7d1ab"
V5_MANIFEST_SHA256 = "a5387bf32ceaac81bf30df89629c22a1c06d5b835049e125f3595ff52412f732"
MULTICHUNK = "multichunk_v6r5"
MULTICHUNK_MANIFEST_SHA256 = "8a01e7e557193eff2cd2fd8fb69a50e3325bbf1e0497089c337f6db658c10d32"
MULTICHUNK_FILES = {"queries.jsonl", "qrels.tsv", "evidence_bundles.jsonl"}
MERGED_PACKAGE_ID = "trunglam-rq1-kaggle-private-v7-merged"
PARENT_MANIFESTS = {"v5": V5_MANIFEST_SHA256, MULTICHUNK: MULTICHUNK_MANIFEST_SHA256}
PROVENANCE_PACKAGES = {"trunglam-rq1-kaggle-private-v4", "trunglam-rq1-kaggle-private-v5", MERGED_PACKAGE_ID}


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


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
        (MERGED_PACKAGE_ID, "frozen_input_only"),
    }:
        raise ValueError("unexpected private dataset package ID/status")
    required_pins = {
        "trunglam-rq1-kaggle-private-v2": ("ltrngnhn/trunglam-rq1-eval-20261205", 2),
        "trunglam-rq1-kaggle-private-v3": ("ltrngnhn/trunglam-rq1-eval-20261205", 3),
        "trunglam-rq1-kaggle-private-v4": ("ltrngnhn/trunglam-rq1-eval-20261205", 4),
        "trunglam-rq1-kaggle-private-v5": ("ltrngnhn/trunglam-rq1-eval-20261205", 5),
        MERGED_PACKAGE_ID: ("ltrngnhn/trunglam-rq1-eval-20261205", 7),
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
    if package_id in PROVENANCE_PACKAGES:
        prefix = "" if release_version == 4 else "source_text/"
        required_provenance = {prefix + "source_text_index.json"}
        if not required_provenance <= listed:
            raise ValueError("v4 manifest is missing normalized source text provenance index")
        source_text_ids = verify_source_text_provenance(root, listed, prefix)
        sums_file = "SHA256SUMS" if package_id == MERGED_PACKAGE_ID else "SHA256SUMS.txt"
        special = {"manifest.json", sums_file}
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
        for line in safe_file(root, sums_file).read_text(encoding="utf-8").splitlines():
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
    if package_id in PROVENANCE_PACKAGES:
        result["source_text_ids"] = source_text_ids
    if package_id == MERGED_PACKAGE_ID and (manifest.get("parent_manifest_sha256") != PARENT_MANIFESTS
                                            or release.get("parent_manifest_sha256") != PARENT_MANIFESTS):
        raise ValueError("merged package requires both frozen parent manifest hashes")
    return result
