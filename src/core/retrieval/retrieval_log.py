"""The last retrievals of this process, for Agent Monitoring. Kept in memory only: a restart clears it."""

from collections import deque
from datetime import datetime, timezone

_ENTRIES = deque(maxlen=50)


def record(request, roles, response) -> None:
    details = response.retrieval_details or {}
    _ENTRIES.append({
        "at": datetime.now(timezone.utc).isoformat(),
        "query": request.query[:500],
        "roles": sorted(roles or []),
        "method": response.method,
        "latency_ms": round(response.latency_ms),
        "candidates": details.get("candidate_chunks"),
        "results": [{
            "source": chunk.source, "page": chunk.location.page_number,
            "chunk_index": chunk.location.chunk_index, "score": round(chunk.score, 4),
            "preview": chunk.text[:200],
        } for chunk in response.results],
    })


def entries() -> list[dict]:
    return list(reversed(_ENTRIES))
