"""`docker compose up` without a .env, and the promise that a server never gets its public demo accounts."""
from pathlib import Path

import pytest
import yaml

from app.local_storage import LocalStorage

ROOT = Path(__file__).resolve().parents[2]
COMPOSE = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")


def test_no_setting_is_required_and_the_env_file_may_be_missing():
    assert ":?" not in COMPOSE
    assert all(entry["required"] is False for entry in yaml.safe_load(COMPOSE)["services"]["backend-api"]["env_file"])


def test_a_server_with_its_own_database_never_gets_the_demo_accounts():
    paths = [entry["path"] for entry in yaml.safe_load(COMPOSE)["services"]["backend-api"]["env_file"]]
    assert paths == [".env", "docker/${DATABASE_URL:+not-}local.env"]
    assert (ROOT / "docker/local.env").is_file() and not (ROOT / "docker/not-local.env").exists()
    assert "local-demo\n" not in COMPOSE


def test_every_mounted_project_file_exists_and_ports_stay_on_this_computer():
    for service in yaml.safe_load(COMPOSE)["services"].values():
        for volume in service.get("volumes", []):
            source = volume.split(":")[0]
            if source.startswith("./") and "artifacts/local" not in source:
                assert (ROOT / source).exists(), source
        assert all(port.startswith("127.0.0.1:") for port in service.get("ports", []))


def test_local_storage_keeps_files_inside_its_folder(tmp_path):
    bucket = LocalStorage(str(tmp_path)).storage.from_("documents")
    bucket.upload("one/file.pdf", b"first", {"upsert": "false"})
    assert bucket.download("one/file.pdf") == b"first"
    with pytest.raises(FileExistsError):
        bucket.upload("one/file.pdf", b"second", {"upsert": "false"})
    with pytest.raises(ValueError):
        bucket.download("../../secret")
    bucket.remove(["one/file.pdf", "missing.pdf"])
    assert not (tmp_path / "documents/one/file.pdf").exists()
