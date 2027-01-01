"""Let a stopped upload leave the parser early instead of finishing its page range (minutes of OCR).

The parser reads one document at a time, so the running one is a single value; its OCR loops call `check`."""

_stopped: set[str] = set()
_running: str | None = None


class ParseCancelled(RuntimeError):
    pass


def stop(document_id: str) -> None:
    _stopped.add(document_id)


def start(document_id: str | None) -> None:
    global _running
    _running = document_id
    check()


def finish() -> None:
    global _running
    _running = None


def check() -> None:
    if _running is not None and _running in _stopped:
        raise ParseCancelled("The upload was stopped")
