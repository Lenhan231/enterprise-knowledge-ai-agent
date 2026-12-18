from core.retrieval import retrieval_log
from core.retrieval.retrieval import RetrievalRequest, RetrievalResponse


def test_newest_search_first_and_bounded():
    retrieval_log._ENTRIES.clear()
    for index in range(60):
        request = RetrievalRequest(query=f"q{index}")
        retrieval_log.record(request, ["admin"], RetrievalResponse(query=request.query, latency_ms=12.4, results=[]))
    entries = retrieval_log.entries()
    assert len(entries) == 50
    assert (entries[0]["query"], entries[0]["latency_ms"], entries[0]["roles"]) == ("q59", 12, ["admin"])


def test_records_models_and_their_times():
    from core.latency import latency_events

    retrieval_log._ENTRIES.clear()
    token = latency_events.set([{"stage": "embedding", "elapsed_ms": 40.4, "status": "completed"}])
    try:
        retrieval_log.record(RetrievalRequest(query="q"), ["admin"], RetrievalResponse(
            query="q", latency_ms=90, results=[], retrieval_details={
                "embedding_model": "e", "reranker_model": "r", "reranker_applied": True,
                "reranker_latency_ms": 33.6}))
    finally:
        latency_events.reset(token)
    entry = retrieval_log.entries()[0]
    assert (entry["embedding_model"], entry["embedding_ms"], entry["reranker_model"], entry["reranker_ms"]) == ("e", 40, "r", 34)
