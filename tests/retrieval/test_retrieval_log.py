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
