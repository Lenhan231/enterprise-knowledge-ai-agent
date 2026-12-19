"""Token counts of recent LLM calls, kept in this process's memory for the monitoring page."""

from __future__ import annotations

from collections import OrderedDict, deque
from contextvars import ContextVar
from datetime import datetime, timezone
from threading import Lock

_calls: deque = deque(maxlen=200)
_totals: dict[str, dict[str, int]] = {}
_lock = Lock()
# The chat session being answered, so its calls are counted together.
session: ContextVar[tuple | None] = ContextVar("llm_session", default=None)
_sessions: OrderedDict = OrderedDict()


def session_tokens(key) -> int:
    with _lock:
        return _sessions.get(key, 0)


def record(model: str, usage: dict | None, elapsed_ms: int) -> None:
    sent, received = ((usage or {}).get(name) or 0 for name in ("input_tokens", "output_tokens"))
    with _lock:
        _calls.appendleft({"at": datetime.now(timezone.utc).isoformat(), "model": model,
                           "input_tokens": sent, "output_tokens": received, "elapsed_ms": elapsed_ms})
        total = _totals.setdefault(model, {"calls": 0, "input_tokens": 0, "output_tokens": 0})
        total["calls"] += 1
        total["input_tokens"] += sent
        total["output_tokens"] += received
        if key := session.get():
            _sessions[key] = _sessions.pop(key, 0) + sent + received
            while len(_sessions) > 500:  # shortcut: oldest sessions are forgotten, as is everything on restart
                _sessions.popitem(last=False)


def snapshot() -> dict:
    with _lock:
        return {"calls": list(_calls), "totals": [{"model": model, **total} for model, total in _totals.items()]}
