"""Let a stopped upload, or a page range that takes too long, leave the parser early instead of being finished.

The parser reads one document at a time, so the running one is a single value; its loops over regions, lines and
tables call `check`."""

import time

_stopped: set[str] = set()
_running: str | None = None
_deadline: float | None = None


class ParseCancelled(RuntimeError):
    pass


class ParseTooSlow(RuntimeError):
    pass


def stop(document_id: str) -> None:
    _stopped.add(document_id)


def start(document_id: str | None, max_seconds: float | None = None) -> None:
    global _running, _deadline
    _running = document_id
    _deadline = time.monotonic() + max_seconds if max_seconds else None
    check()


def finish() -> None:
    global _running, _deadline
    _running = _deadline = None


def too_slow() -> bool:
    return _deadline is not None and time.monotonic() > _deadline


def check() -> None:
    if _running is not None and _running in _stopped:
        raise ParseCancelled("The upload was stopped")
    if too_slow():
        raise ParseTooSlow("These pages take too long to read at once")
