"""The last retrievals of this process, for Agent Monitoring. Kept in memory only: a restart clears it."""

from collections import deque
from datetime import datetime, timezone

from core.latency import latency_events

_ENTRIES = deque(maxlen=50)


def record(request, roles, response) -> None:
    details = response.retrieval_details or {}
    # The retrieval service's stage timings are replayed into this request; the last one belongs to this search.
    embedding_ms = next((event["elapsed_ms"] for event in reversed(latency_events.get() or [])
                         if event.get("stage") == "embedding"), None)
    rerank_ms = details.get("reranker_latency_ms")
    _ENTRIES.append({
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
    })


def entries() -> list[dict]:
    return list(reversed(_ENTRIES))
