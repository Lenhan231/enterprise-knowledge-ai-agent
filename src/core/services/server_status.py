"""The server and its services, for the Configuration page. Counters only: the page turns two readings into a rate."""
import os
import shutil
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from core.services.client import post
from core.services.usage import usage

# name, what it does, and where the compose file runs it
SERVICES = (
    ("Document processing", "OCR and parsing", "http://document-processing:8000"),
    ("Embeddings", "question and chunk vectors", "http://embeddings:8000"),
    ("Reranker", "orders the passages found", "http://reranker:8000"),
    ("Retrieval API", "search", "http://retrieval-api:8000"),
    ("Fast PDF", "quick preview", "http://fast-pdf:8000"),
    ("Chunking", "background worker", "http://chunking:8000"),
)


def _ask(service) -> dict:
    name, role, url = service
    try:
        return {"name": name, "role": role, "running": True, **post(url, "/usage", {}, timeout=3)}
    except (RuntimeError, OSError):
        return {"name": name, "role": role, "running": False, "memory": None, "cpu_usec": None, "uptime": None}


def snapshot() -> dict:
    # Inside a container these files still describe the whole server.
    memory = {line.split(":")[0]: int(line.split()[1]) * 1024 for line in Path("/proc/meminfo").read_text().splitlines()}
    ticks = [int(value) for value in Path("/proc/stat").read_text().splitlines()[0].split()[1:9]]
    disk = shutil.disk_usage("/")
    # Without the compose services (a developer's machine) there is only this process.
    services = SERVICES if os.getenv("RETRIEVAL_SERVICE_AUTH") == "internal" else ()
    with ThreadPoolExecutor(max_workers=len(SERVICES)) as pool:
        others = list(pool.map(_ask, services))
    return {
        "at": time.monotonic(), "cores": os.cpu_count(),
        "memory": {"total": memory["MemTotal"], "used": memory["MemTotal"] - memory["MemAvailable"]},
        "cpu": {"total": sum(ticks), "idle": ticks[3] + ticks[4]},
        "disk": {"total": disk.used + disk.free, "used": disk.used},
        "services": [{"name": "Backend API", "role": "web and chat", "running": True, **usage()}, *others],
    }
