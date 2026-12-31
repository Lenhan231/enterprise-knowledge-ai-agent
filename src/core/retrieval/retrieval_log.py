"""The last retrievals, for Agent Monitoring. The deployed backend also keeps them in the database."""

import logging
import uuid
from collections import deque
from contextvars import ContextVar
from datetime import datetime, timezone
from threading import Lock

from core.database import monitoring_log
from core.latency import latency_events

_ENTRIES = deque(maxlen=50)
_restored = False
_restore_lock = Lock()
# The searches of the question being answered, so the model's reply is stored with them.
_question: ContextVar[list | None] = ContextVar("retrieval_log_question", default=None)

# What the user typed, when the search uses a rewritten question.
typed_question: ContextVar[str | None] = ContextVar("retrieval_log_typed_question", default=None)


# How each search ranked its passages; collected only for an administrator's trial question, never stored.
_traces: ContextVar[list | None] = ContextVar("retrieval_log_traces", default=None)
# What the answer model read and wrote, under the same rule.
_model_step: ContextVar[dict | None] = ContextVar("retrieval_log_model_step", default=None)


def start_question(trace: bool = False) -> None:
    _question.set([])
    _traces.set([] if trace else None)
    _model_step.set({} if trace else None)


def tracing() -> bool:
    return _traces.get() is not None


def traces() -> list[dict]:
    return _traces.get() or []


def trace_model(reply: str, contexts: list[dict]) -> None:
    if (step := _model_step.get()) is not None:
        step.update(reply=reply, passages=[{
            "source_id": context["source_id"], "document": context["document_name"],
            "content": context["content"]} for context in contexts])


def model_step() -> dict:
    return _model_step.get() or {}


def record_reply(**fields) -> None:
    """Add what the answer model did (model, elapsed_ms, reply, shown or error) to this question's searches."""
    for entry in _question.get() or []:
        entry["llm"] = {**(entry["llm"] or {}), **fields}  # replaced whole: another thread may be reading it
        monitoring_log.save(entry["id"], "retrieval", entry)


def record(request, roles, response) -> None:
    details = response.retrieval_details or {}
    if (trace := details.pop("trace", None)) and tracing():
        _traces.get().append({"query": request.query, **trace})
    # The retrieval service's stage timings are replayed into this request; the last one belongs to this search.
    embedding_ms = next((event["elapsed_ms"] for event in reversed(latency_events.get() or [])
                         if event.get("stage") == "embedding"), None)
    rerank_ms = details.get("reranker_latency_ms")
    entry = {
        "id": uuid.uuid4().hex,
        "at": datetime.now(timezone.utc).isoformat(),
        "query": request.query[:500],
        "typed": (typed_question.get() or "")[:500] or None,
        "roles": sorted(roles or []),
        "method": response.method,
        "latency_ms": round(response.latency_ms),
        "candidates": details.get("candidate_chunks"),
        **({"bm25_share": details["bm25_share"]} if details.get("bm25_share") else {}),  # hybrid search
        "embedding_model": details.get("embedding_model"),
        "embedding_ms": None if embedding_ms is None else round(embedding_ms),
        "reranker_model": details.get("reranker_model") if details.get("reranker_applied") else None,
        "reranker_ms": None if rerank_ms is None else round(rerank_ms),
        "results": [{
            "source": chunk.source, "page": chunk.location.page_number,
            "chunk_index": chunk.location.chunk_index, "score": round(chunk.score, 4),
            "preview": chunk.text[:4000],
        } for chunk in response.results],
        "llm": None,
    }
    _ENTRIES.append(entry)
    if (searches := _question.get()) is not None:
        searches.append(entry)
    monitoring_log.save(entry["id"], "retrieval", entry)


def _restore() -> None:
    """Once per process, put the entries saved before the last restart behind the new ones."""
    global _restored
    with _restore_lock:
        if _restored or not monitoring_log.enabled():
            return
        try:
            for entry in monitoring_log.earlier("retrieval", _ENTRIES.maxlen):
                if len(_ENTRIES) < _ENTRIES.maxlen:
                    _ENTRIES.appendleft(entry)
            _restored = True
            monitoring_log.keep_newest("retrieval", _ENTRIES.maxlen)
        except Exception as error:  # the next refresh tries again
            logging.getLogger(__name__).warning("Could not read earlier retrievals: %s", type(error).__name__)


def entries() -> list[dict]:
    _restore()
    return list(reversed(_ENTRIES))
