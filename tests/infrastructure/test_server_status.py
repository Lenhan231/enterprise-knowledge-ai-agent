import json
import re
from pathlib import Path
from unittest.mock import patch

from core.services import server_status, usage
from core.services.client import post

ROOT = Path(__file__).resolve().parents[2]


def test_usage_matches_docker_stats_and_survives_without_a_cgroup(tmp_path):
    (tmp_path / "memory.current").write_text("1000\n")
    (tmp_path / "memory.stat").write_text("anon 800\ninactive_file 150\n")
    (tmp_path / "cpu.stat").write_text("usage_usec 42\nuser_usec 40\n")
    with patch.object(usage, "CGROUP", tmp_path):
        assert (usage.usage()["memory"], usage.usage()["cpu_usec"]) == (850, 42)
    with patch.object(usage, "CGROUP", tmp_path / "missing"):
        assert usage.usage()["memory"] is None


def test_a_worker_answers_and_a_dead_service_is_reported(monkeypatch):
    monkeypatch.setenv("INTERNAL_SERVICE_TOKEN", "t")
    monkeypatch.setenv("RETRIEVAL_SERVICE_AUTH", "internal")
    server = usage.serve(0)
    url = f"http://127.0.0.1:{server.server_address[1]}"
    assert set(post(url, "/usage", {}, timeout=3)) == {"memory", "cpu_usec", "uptime"}
    monkeypatch.setattr(server_status, "SERVICES", (("Up", "", url), ("Down", "", "http://127.0.0.1:9")))
    try:
        found = server_status.snapshot()
    finally:
        server.shutdown()
        server.server_close()
    assert [(item["name"], item["running"]) for item in found["services"]] == [
        ("Backend API", True), ("Up", True), ("Down", False)]
    assert 0 < found["memory"]["used"] < found["memory"]["total"]
    json.dumps(found)


def test_every_compose_service_is_listed():
    compose = (ROOT / "docker-compose.yml").read_text().split("\nservices:\n")[1].split("\nvolumes:")[0]
    names = set(re.findall(r"^  ([a-z-]+):$", compose, re.M)) - {"backend-api", "proxy"}
    assert {url.split("//")[1].split(":")[0] for _, _, url in server_status.SERVICES} == names


def test_the_chunking_image_has_the_usage_module():
    assert "src/core/services/usage.py" in (ROOT / "docker/Dockerfile.chunking").read_text()


def test_only_an_administrator_reads_the_server():
    from fastapi.testclient import TestClient

    from app.main import app
    assert TestClient(app).get("/api/admin/server").status_code == 401
