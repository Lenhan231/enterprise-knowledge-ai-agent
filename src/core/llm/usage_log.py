"""Token counts of recent LLM calls, kept in this process's memory for the monitoring page."""

from __future__ import annotations

from collections import deque
from datetime import datetime, timezone
from threading import Lock

_calls: deque = deque(maxlen=200)
_totals: dict[str, dict[str, int]] = {}
_lock = Lock()


def record(model: str, usage: dict | None, elapsed_ms: int) -> None:
    sent, received = ((usage or {}).get(name) or 0 for name in ("input_tokens", "output_tokens"))
    with _lock:
        _calls.appendleft({"at": datetime.now(timezone.utc).isoformat(), "model": model,
                           "input_tokens": sent, "output_tokens": received, "elapsed_ms": elapsed_ms})
        total = _totals.setdefault(model, {"calls": 0, "input_tokens": 0, "output_tokens": 0})
        total["calls"] += 1
        total["input_tokens"] += sent
        total["output_tokens"] += received


def snapshot() -> dict:
    with _lock:
        return {"calls": list(_calls), "totals": [{"model": model, **total} for model, total in _totals.items()]}
