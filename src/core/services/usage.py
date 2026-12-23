"""What this container uses, read from its own cgroup, so nothing needs access to the Docker socket."""
import json
import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread

CGROUP = Path("/sys/fs/cgroup")


def _fields(path: Path) -> dict[str, int]:
    return {name: int(value) for name, value in (line.split() for line in path.read_text().splitlines())}


def usage() -> dict:
    """Memory in bytes as `docker stats` counts it, CPU time since the start and seconds up; None when unreadable."""
    try:
        memory = int((CGROUP / "memory.current").read_text()) - _fields(CGROUP / "memory.stat")["inactive_file"]
        cpu_usec = _fields(CGROUP / "cpu.stat")["usage_usec"]
    except (OSError, ValueError, KeyError):  # not in a container, or an older cgroup layout
        memory = cpu_usec = None
    try:
        started = int(Path("/proc/1/stat").read_text().rsplit(")", 1)[1].split()[19]) / os.sysconf("SC_CLK_TCK")
        uptime = round(float(Path("/proc/uptime").read_text().split()[0]) - started)
    except (OSError, ValueError, IndexError):
        uptime = None
    return {"memory": memory, "cpu_usec": cpu_usec, "uptime": uptime}


class _Handler(BaseHTTPRequestHandler):
    def do_POST(self):
        body = json.dumps(usage()).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


def serve(port: int = 8000) -> ThreadingHTTPServer:
    """For a worker without an API: answer on the private network while the process lives."""
    server = ThreadingHTTPServer(("0.0.0.0", port), _Handler)
    Thread(target=server.serve_forever, daemon=True).start()
    return server
