#!/usr/bin/env python3
"""Safely version the one approved private Trung Lam Kaggle dataset."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path, PurePosixPath
from typing import Any


EXPECTED_OWNER = "ltrngnhn"
EXPECTED_SLUG = "trunglam-rq1-eval-20261205"
EXPECTED_REF = f"{EXPECTED_OWNER}/{EXPECTED_SLUG}"
ROOT = Path(__file__).resolve().parents[3]
DEFAULT_LOCK = ROOT / "artifacts/trunglam/dataset.lock.json"


class GuardError(RuntimeError):
    """A local or remote precondition for dataset versioning failed."""


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def read_json(path: Path) -> dict[str, Any]:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise GuardError(f"cannot read valid JSON: {path}") from exc
    if not isinstance(value, dict):
        raise GuardError(f"expected a JSON object: {path}")
    return value


def validate_lock(lock: dict[str, Any]) -> str:
    owner = lock.get("owner_slug")
    slug = lock.get("dataset_slug")
    ref = lock.get("dataset_ref")
    if owner != EXPECTED_OWNER:
        raise GuardError("lock owner is missing or is not the approved Kaggle owner")
    if not isinstance(slug, str) or not slug:
        raise GuardError("lock dataset_slug is missing")
    if slug != EXPECTED_SLUG or ref != EXPECTED_REF or ref != f"{owner}/{slug}":
        raise GuardError("lock owner/slug does not identify the approved dataset")
    if lock.get("visibility") != "private":
        raise GuardError("lock must mark the dataset private")
    version = lock.get("version")
    if not isinstance(version, int) or isinstance(version, bool) or version < 1:
        raise GuardError("lock version must be a positive integer")
    pinned_hash = lock.get("manifest_sha256")
    if not isinstance(pinned_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", pinned_hash):
        raise GuardError("lock manifest_sha256 is missing or malformed")
    return ref


def safe_child(root: Path, relative: str) -> Path:
    rel = PurePosixPath(relative)
    if rel.is_absolute() or len(rel.parts) != 1 or rel.name in ("", ".", ".."):
        raise GuardError("package manifest has a non-flat or unsafe file path")
    path = (root / rel.name).resolve()
    if path.parent != root.resolve() or not path.is_file():
        raise GuardError("package manifest lists a missing or unsafe file")
    return path


def verify_package(
    package_dir: Path,
    expected_ref: str,
    *,
    expected_version: int | None = None,
    expected_manifest_sha256: str | None = None,
) -> tuple[str, dict[str, Any]]:
    root = package_dir.expanduser().resolve()
    if not root.is_dir():
        raise GuardError(f"package directory is missing: {package_dir}")
    manifest_path = root / "manifest.json"
    if not manifest_path.is_file():
        raise GuardError("package is missing manifest.json")
    manifest_hash = sha256(manifest_path)
    if expected_manifest_sha256 and manifest_hash != expected_manifest_sha256:
        raise GuardError("pinned package manifest SHA-256 differs from dataset.lock.json")
    manifest = read_json(manifest_path)
    files = manifest.get("files")
    if not isinstance(files, list) or manifest.get("file_count") != len(files):
        raise GuardError("manifest file list/count is malformed")
    listed: dict[str, str] = {}
    for entry in files:
        if not isinstance(entry, dict):
            raise GuardError("manifest contains a malformed file entry")
        relative, expected_hash = entry.get("path"), entry.get("sha256")
        if not isinstance(relative, str) or relative in listed:
            raise GuardError("manifest contains a missing or duplicate path")
        if not isinstance(expected_hash, str) or not re.fullmatch(r"[0-9a-f]{64}", expected_hash):
            raise GuardError("manifest contains a malformed file hash")
        listed[relative] = expected_hash
        if sha256(safe_child(root, relative)) != expected_hash:
            raise GuardError("a manifest-listed file failed SHA-256 verification")

    special = {"dataset-metadata.json", "manifest.json", "SHA256SUMS.txt"}
    if set(listed) & special:
        raise GuardError("manifest must not list Kaggle control files")
    actual = {path.name for path in root.iterdir() if path.is_file()}
    if actual != set(listed) | special or any(path.is_dir() for path in root.iterdir()):
        raise GuardError("package contains missing or unmanifested files")

    checksums: dict[str, str] = {}
    for line in (root / "SHA256SUMS.txt").read_text(encoding="utf-8").splitlines():
        fields = line.strip().split(maxsplit=1)
        if len(fields) != 2:
            raise GuardError("SHA256SUMS.txt contains a malformed line")
        digest, filename = fields
        filename = filename.lstrip("*")
        if filename in checksums or not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise GuardError("SHA256SUMS.txt contains a duplicate or malformed entry")
        checksums[filename] = digest
    checksum_paths = set(listed) | {"manifest.json"}
    if set(checksums) != checksum_paths:
        raise GuardError("SHA256SUMS.txt does not cover exactly the package manifest files")
    for name, digest in checksums.items():
        if sha256(root / name) != digest:
            raise GuardError("a SHA256SUMS.txt entry failed verification")

    metadata = read_json(root / "dataset-metadata.json")
    if metadata.get("id") != expected_ref or metadata.get("isPrivate") is False:
        raise GuardError("dataset metadata has a wrong ref or requests public visibility")
    release = read_json(root / "release.json")
    if release.get("dataset_ref") != expected_ref:
        raise GuardError("release.json identifies a different Kaggle dataset")
    if release.get("package_id") != manifest.get("package_id"):
        raise GuardError("release and manifest package IDs differ")
    version = release.get("version")
    if not isinstance(version, int) or isinstance(version, bool) or version < 1:
        raise GuardError("release version is missing or malformed")
    if expected_version is not None and version != expected_version:
        raise GuardError("release version differs from the pinned version")
    if manifest.get("package_status") != "frozen_run_transfer":
        raise GuardError("package status is not an approved frozen run transfer")
    return manifest_hash, release


def verify_remote(lock: dict[str, Any], status: dict[str, Any], metadata: dict[str, Any]) -> None:
    version = lock["version"]
    if status.get("status") != "ready" or status.get("current_version_number") != version:
        raise GuardError("Kaggle current dataset version/status does not match the local pin")
    info = metadata.get("info", metadata)
    if (
        info.get("datasetSlug") != EXPECTED_SLUG
        or info.get("ownerUser") != EXPECTED_OWNER
        or info.get("isPrivate") is not True
    ):
        raise GuardError("Kaggle API did not verify the expected private owner/slug")


def verify_remote_payload(package_dir: Path, expected_manifest_sha256: str) -> None:
    root = package_dir.resolve()
    manifest_path = root / "manifest.json"
    sums_path = root / "SHA256SUMS.txt"
    if not manifest_path.is_file() or not sums_path.is_file():
        raise GuardError("downloaded Kaggle version is missing its manifest/checksum files")
    if sha256(manifest_path) != expected_manifest_sha256:
        raise GuardError("downloaded Kaggle manifest SHA-256 differs from the local pin")
    manifest = read_json(manifest_path)
    files = manifest.get("files")
    if not isinstance(files, list) or manifest.get("file_count") != len(files):
        raise GuardError("downloaded Kaggle manifest file list/count is malformed")
    listed: dict[str, str] = {}
    for entry in files:
        if not isinstance(entry, dict):
            raise GuardError("downloaded Kaggle manifest contains a malformed entry")
        relative, digest = entry.get("path"), entry.get("sha256")
        if not isinstance(relative, str) or relative in listed or not isinstance(digest, str):
            raise GuardError("downloaded Kaggle manifest has invalid entries")
        listed[relative] = digest
        if sha256(safe_child(root, relative)) != digest:
            raise GuardError("downloaded Kaggle file hash does not match its manifest")
    expected_paths = set(listed) | {"manifest.json", "SHA256SUMS.txt"}
    actual_paths = {path.name for path in root.iterdir() if path.is_file()}
    if actual_paths != expected_paths or any(path.is_dir() for path in root.iterdir()):
        raise GuardError("downloaded Kaggle version has missing or unmanifested files")
    checksums: dict[str, str] = {}
    for line in sums_path.read_text(encoding="utf-8").splitlines():
        fields = line.strip().split(maxsplit=1)
        if len(fields) != 2:
            raise GuardError("downloaded Kaggle checksum file is malformed")
        digest, filename = fields
        filename = filename.lstrip("*")
        if filename in checksums:
            raise GuardError("downloaded Kaggle checksum file has duplicate paths")
        checksums[filename] = digest
    if set(checksums) != set(listed) | {"manifest.json"}:
        raise GuardError("downloaded Kaggle checksum coverage differs from the manifest")
    for filename, digest in checksums.items():
        if sha256(root / filename) != digest:
            raise GuardError("downloaded Kaggle checksum verification failed")


def kaggle_json(args: list[str]) -> dict[str, Any]:
    try:
        result = subprocess.run(
            ["kaggle", *args], check=False, text=True, capture_output=True, timeout=60,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise GuardError("Kaggle CLI could not complete the read-only preflight") from exc
    if result.returncode:
        raise GuardError(f"Kaggle read-only preflight failed ({args[0]})")
    try:
        value = json.loads(result.stdout)
    except json.JSONDecodeError as exc:
        raise GuardError(f"Kaggle returned invalid JSON for {args[0]}") from exc
    if not isinstance(value, dict):
        raise GuardError(f"Kaggle returned an unexpected response for {args[0]}")
    return value


def fetch_remote(ref: str, expected_manifest_sha256: str) -> tuple[dict[str, Any], dict[str, Any]]:
    if not os.environ.get("KAGGLE_API_TOKEN"):
        raise GuardError("KAGGLE_API_TOKEN must be supplied through the local process environment")
    status = kaggle_json(["datasets", "status", ref, "--format", "json"])
    with tempfile.TemporaryDirectory(prefix="trunglam-kaggle-verify-") as temp:
        root = Path(temp)
        metadata_dir = root / "metadata"
        data_dir = root / "data"
        metadata_dir.mkdir()
        data_dir.mkdir()
        try:
            result = subprocess.run(
                ["kaggle", "datasets", "metadata", ref, "--path", str(metadata_dir)],
                check=False, text=True, capture_output=True, timeout=60,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise GuardError("Kaggle metadata preflight did not complete") from exc
        if result.returncode:
            raise GuardError("Kaggle metadata preflight failed")
        metadata = read_json(metadata_dir / "dataset-metadata.json")
        try:
            download = subprocess.run(
                ["kaggle", "datasets", "download", ref, "--path", str(data_dir), "--unzip", "--quiet"],
                check=False, text=True, capture_output=True, timeout=180,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            raise GuardError("Kaggle pinned-version download did not complete") from exc
        if download.returncode:
            raise GuardError("Kaggle pinned-version download failed")
        verify_remote_payload(data_dir, expected_manifest_sha256)
    current = kaggle_json(["datasets", "status", ref, "--format", "json"])
    if current != status:
        raise GuardError("Kaggle dataset status changed during pin verification")
    return current, metadata


def version_command(package_dir: Path, message: str) -> list[str]:
    return [
        "kaggle", "datasets", "version", "--path", str(package_dir.resolve()),
        "--message", message, "--dir-mode", "skip", "--keep-tabular",
    ]


def make_fixture(package_dir: Path, ref: str, version: int, content: str) -> str:
    package_dir.mkdir(parents=True)
    payload = package_dir / "fixture.txt"
    payload.write_text(content, encoding="utf-8")
    package_id = "synthetic-package"
    (package_dir / "release.json").write_text(json.dumps({
        "dataset_ref": ref, "version": version, "package_id": package_id,
    }), encoding="utf-8")
    files = [
        {"path": name, "sha256": sha256(package_dir / name)}
        for name in ("fixture.txt", "release.json")
    ]
    (package_dir / "manifest.json").write_text(json.dumps({
        "package_id": package_id, "package_status": "frozen_run_transfer",
        "file_count": len(files), "files": files,
    }), encoding="utf-8")
    (package_dir / "dataset-metadata.json").write_text(json.dumps({"id": ref}), encoding="utf-8")
    sums = [f"{sha256(package_dir / name)} {name}" for name in ("fixture.txt", "release.json", "manifest.json")]
    (package_dir / "SHA256SUMS.txt").write_text("\n".join(sums) + "\n", encoding="utf-8")
    return sha256(package_dir / "manifest.json")


def self_test() -> None:
    import tempfile

    ref = EXPECTED_REF
    with tempfile.TemporaryDirectory(prefix="trunglam-updater-selftest-") as temp:
        base = Path(temp)
        pinned = base / "pinned-v1"
        candidate = base / "candidate-v2"
        pinned_hash = make_fixture(pinned, ref, 1, "synthetic pinned data\n")
        make_fixture(candidate, ref, 2, "synthetic next version\n")
        lock = {
            "owner_slug": EXPECTED_OWNER, "dataset_slug": EXPECTED_SLUG,
            "dataset_ref": ref, "version": 1, "visibility": "private",
            "manifest_sha256": pinned_hash,
        }
        assert validate_lock(lock) == ref
        verify_package(pinned, ref, expected_version=1, expected_manifest_sha256=pinned_hash)
        remote_payload = base / "downloaded-v1"
        remote_payload.mkdir()
        for name in ("fixture.txt", "release.json", "manifest.json", "SHA256SUMS.txt"):
            (remote_payload / name).write_bytes((pinned / name).read_bytes())
        verify_remote_payload(remote_payload, pinned_hash)
        candidate_hash, release = verify_package(candidate, ref)
        assert release["version"] == 2 and len(candidate_hash) == 64
        verify_remote(lock, {"status": "ready", "current_version_number": 1}, {"info": {
            "datasetSlug": EXPECTED_SLUG, "ownerUser": EXPECTED_OWNER, "isPrivate": True,
        }})
        command = version_command(candidate, "synthetic dry run")
        assert command[1:3] == ["datasets", "version"] and "create" not in command

        invalid_locks = []
        missing_slug = dict(lock); missing_slug.pop("dataset_slug"); invalid_locks.append(missing_slug)
        wrong_owner = dict(lock, owner_slug="another-user"); invalid_locks.append(wrong_owner)
        wrong_slug = dict(lock, dataset_slug="other-dataset", dataset_ref="ltrngnhn/other-dataset"); invalid_locks.append(wrong_slug)
        bad_hash = dict(lock, manifest_sha256="malformed"); invalid_locks.append(bad_hash)
        for invalid in invalid_locks:
            try:
                validate_lock(invalid)
            except GuardError:
                pass
            else:
                raise AssertionError("invalid lock unexpectedly passed the guard")
        try:
            verify_package(pinned, ref, expected_version=1, expected_manifest_sha256="0" * 64)
        except GuardError:
            pass
        else:
            raise AssertionError("unverified pinned manifest hash unexpectedly passed the guard")
        try:
            verify_remote(lock, {"status": "ready", "current_version_number": 2}, {"info": {
                "datasetSlug": EXPECTED_SLUG, "ownerUser": EXPECTED_OWNER, "isPrivate": True,
            }})
        except GuardError:
            pass
        else:
            raise AssertionError("remote version drift unexpectedly passed the guard")
        try:
            verify_remote(lock, {"status": "ready", "current_version_number": 1}, {"info": {
                "datasetSlug": EXPECTED_SLUG, "ownerUser": EXPECTED_OWNER, "isPrivate": False,
            }})
        except GuardError:
            pass
        else:
            raise AssertionError("public remote dataset unexpectedly passed the guard")
    print("SELF_TEST_OK: synthetic v1 pin, private owner/ref, v2 version command, and failure guards")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lock", type=Path, default=DEFAULT_LOCK)
    parser.add_argument("--pinned-package", type=Path, help="local verified copy of the dataset.lock.json release")
    parser.add_argument("--candidate-package", type=Path, help="flat staged package for the next Kaggle version")
    parser.add_argument("--message", help="Kaggle version notes; never include private data")
    parser.add_argument("--verify-only", action="store_true", help="verify the current pin without proposing a new version")
    parser.add_argument("--dry-run", action="store_true", help="default behavior: validate and show, but do not publish")
    parser.add_argument("--publish", action="store_true", help="explicitly create a new version of the existing dataset")
    parser.add_argument("--self-test", action="store_true", help="run isolated synthetic guardrail checks; no Kaggle calls")
    args = parser.parse_args()

    try:
        if args.self_test:
            self_test()
            return 0
        if args.publish and args.dry_run:
            raise GuardError("choose either --publish or --dry-run")
        lock = read_json(args.lock)
        ref = validate_lock(lock)
        if not args.pinned_package:
            raise GuardError("--pinned-package is required; the lock hash must be checked against local bytes")
        verify_package(
            args.pinned_package, ref, expected_version=lock["version"],
            expected_manifest_sha256=lock["manifest_sha256"],
        )
        if args.verify_only:
            if args.publish or args.candidate_package or args.message:
                raise GuardError("--verify-only does not accept publish/candidate arguments")
            status, metadata = fetch_remote(ref, lock["manifest_sha256"])
            verify_remote(lock, status, metadata)
            print(f"PIN_OK ref={ref} version={lock['version']} visibility=private manifest_sha256={lock['manifest_sha256']}")
            return 0

        if not args.candidate_package or not args.message:
            raise GuardError("versioning requires --candidate-package and --message")
        candidate_hash, release = verify_package(args.candidate_package, ref)
        if release["version"] != lock["version"] + 1:
            raise GuardError("candidate release version must be exactly the next version after the local pin")
        status, metadata = fetch_remote(ref, lock["manifest_sha256"])
        verify_remote(lock, status, metadata)
        command = version_command(args.candidate_package, args.message)
        if not args.publish:
            print(f"DRY_RUN_OK ref={ref} current_version={lock['version']} candidate_version={release['version']}")
            print(f"pinned_manifest_sha256={lock['manifest_sha256']} candidate_manifest_sha256={candidate_hash}")
            print("No upload performed. Review candidate contents and rerun with --publish only when explicitly authorized.")
            return 0
        result = subprocess.run(command, check=False, text=True, capture_output=True)
        if result.returncode:
            raise GuardError("Kaggle datasets version failed; no create fallback is available")
        print(f"VERSION_REQUESTED ref={ref} next_version={release['version']} candidate_manifest_sha256={candidate_hash}")
        print("dataset.lock.json was not changed; update the pin only after remote version/hash verification.")
        return 0
    except GuardError as exc:
        print(f"BLOCKED: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
