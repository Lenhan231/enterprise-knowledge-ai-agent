"""The server and its services, for the Configuration page. Counters only: the page turns two readings into a rate."""
import os
import shutil
import subprocess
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
NVIDIA_DRIVER = Path("/proc/driver/nvidia/gpus")


def _ask(service) -> dict:
    name, role, url = service
    try:
        return {"name": name, "role": role, "running": True, **post(url, "/usage", {}, timeout=3)}
    except (RuntimeError, OSError):
        return {"name": name, "role": role, "running": False, "memory": None, "cpu_usec": None, "uptime": None}


def gpu() -> dict | None:
    """The first NVIDIA card. Use and memory are None when the server has one but this container was not given it."""
    # shortcut: NVIDIA only and one card, read more when a server has something else
    try:
        line = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,utilization.gpu,memory.used,memory.total", "--format=csv,noheader,nounits"],
            capture_output=True, text=True, timeout=3, check=True).stdout.splitlines()[0]
        name, *numbers = (part.strip() for part in line.rsplit(",", 3))
        percent, used, total = (int(number) if number.isdigit() else None for number in numbers)
        return {"name": name, "percent": percent, "used": used and used * 2**20, "total": total and total * 2**20}
    except (OSError, subprocess.SubprocessError, IndexError, ValueError):
        pass
    for card in NVIDIA_DRIVER.glob("*/information"):
        model = next((line.split(":", 1)[1].strip() for line in card.read_text().splitlines() if line.startswith("Model")), "NVIDIA")
        return {"name": model, "percent": None, "used": None, "total": None}
    return None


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
        "gpu": gpu(),
        "services": [{"name": "Backend API", "role": "web and chat", "running": True, **usage()}, *others],
    }
