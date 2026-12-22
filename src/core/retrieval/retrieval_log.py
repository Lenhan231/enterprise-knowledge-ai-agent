"""The last retrievals of this process, for Agent Monitoring. Kept in memory only: a restart clears it."""

from collections import deque
from contextvars import ContextVar
from datetime import datetime, timezone

from core.latency import latency_events

_ENTRIES = deque(maxlen=50)
# The searches of the question being answered, so the model's reply is stored with them.
_question: ContextVar[list | None] = ContextVar("retrieval_log_question", default=None)


def start_question() -> None:
    _question.set([])


def record_reply(**fields) -> None:
    """Add what the answer model did (model, elapsed_ms, reply, shown or error) to this question's searches."""
    for entry in _question.get() or []:
        entry["llm"] = {**(entry["llm"] or {}), **fields}  # replaced whole: another thread may be reading it


def record(request, roles, response) -> None:
    details = response.retrieval_details or {}
    # The retrieval service's stage timings are replayed into this request; the last one belongs to this search.
    embedding_ms = next((event["elapsed_ms"] for event in reversed(latency_events.get() or [])
                         if event.get("stage") == "embedding"), None)
    rerank_ms = details.get("reranker_latency_ms")
    entry = {
        "at": datetime.now(timezone.utc).isoformat(),
        "query": request.query[:500],
        "roles": sorted(roles or []),
        "method": response.method,
        "latency_ms": round(response.latency_ms),
        "candidates": details.get("candidate_chunks"),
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


def entries() -> list[dict]:
    return list(reversed(_ENTRIES))
