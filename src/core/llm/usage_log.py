"""Token counts of recent LLM calls, for the monitoring page. The deployed backend also keeps them in the database."""

from __future__ import annotations

import logging
import uuid
from collections import OrderedDict, deque
from contextvars import ContextVar
from datetime import datetime, timezone
from threading import Lock

from core.database import monitoring_log

_calls: deque = deque(maxlen=200)
_totals: dict[str, dict[str, int]] = {}
_lock = Lock()
_restored = False
_restore_lock = Lock()
# The chat session being answered, so its calls are counted together.
session: ContextVar[tuple | None] = ContextVar("llm_session", default=None)
_sessions: OrderedDict = OrderedDict()
# Tokens the newest call of this request sent; None when the provider did not say.
last_input: ContextVar[int | None] = ContextVar("llm_last_input", default=None)


def session_tokens(key) -> int:
    with _lock:
        return _sessions.get(key, 0)


def _add_to_totals(row: dict) -> None:
    total = _totals.setdefault(row["model"], {"calls": 0, "input_tokens": 0, "output_tokens": 0})
    for name in total:
        total[name] += row[name]


def _restore() -> None:
    """Once per process, add the calls saved before the last restart."""
    global _restored
    with _restore_lock:
        if _restored or not monitoring_log.enabled():
            return
        try:
            calls, totals = monitoring_log.earlier("llm_call", _calls.maxlen), monitoring_log.earlier_token_totals()
        except Exception as error:  # the next refresh tries again
            logging.getLogger(__name__).warning("Could not read earlier LLM calls: %s", type(error).__name__)
            return
        with _lock:
            _calls.extend(calls[:_calls.maxlen - len(_calls)])
            for row in totals:
                _add_to_totals(row)
        _restored = True


def record(model: str, usage: dict | None, elapsed_ms: int) -> None:
    sent, received = ((usage or {}).get(name) or 0 for name in ("input_tokens", "output_tokens"))
    last_input.set(sent or None)
    call = {"at": datetime.now(timezone.utc).isoformat(), "model": model,
            "input_tokens": sent, "output_tokens": received, "elapsed_ms": elapsed_ms}
    monitoring_log.save(uuid.uuid4().hex, "llm_call", call)
    with _lock:
        _calls.appendleft(call)
        _add_to_totals({**call, "calls": 1})
        if key := session.get():
            _sessions[key] = _sessions.pop(key, 0) + sent + received
            while len(_sessions) > 500:  # shortcut: oldest sessions are forgotten, and all of them on restart
                _sessions.popitem(last=False)


def snapshot() -> dict:
    _restore()
    with _lock:
        return {"calls": list(_calls), "totals": [{"model": model, **total} for model, total in _totals.items()]}
