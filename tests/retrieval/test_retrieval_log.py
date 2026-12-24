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


def _ask(question, reply, permissions=("documents:read",), metadata=None):
    """One question through the real agent and answer step, with a fake search and model."""
    import asyncio
    from types import SimpleNamespace
    from unittest.mock import patch

    from core.agents.knowledge.agent import KnowledgeAgent
    from core.agents.knowledge.rag_service import RAGService
    from core.database import search_settings
    from core.models.agents import AgentRequest, VerifiedIdentity
    from core.retrieval.retrieval import RankedChunk, SourceLocation, make_chunk_id

    def retrieve(request, roles=None):
        response = RetrievalResponse(query=request.query, latency_ms=1, method="dense", results=[RankedChunk(
            rank=1, chunk_id=make_chunk_id("d", 0), document_id="d", text="Hoàn tiền trong 7 ngày.", score=.9, source="d.md",
            location=SourceLocation(chunk_index=0), metadata={"document_id": "d"}, retrieval_method="dense")],
            retrieval_details={"trace": {"vector": [], "passages": [1]}})
        retrieval_log.record(request, roles, response)
        return response

    def generate(prompt, **_):
        if isinstance(reply, Exception):
            raise reply
        return reply

    rag = RAGService(SimpleNamespace(retrieve=retrieve), SimpleNamespace(generate=generate, model_name="m"))
    identity = VerifiedIdentity(subject="u", permissions=frozenset(permissions),
                                document_roles=frozenset({"employee"}))
    with patch.object(search_settings, "_saved", return_value={}), patch.object(rag, "_answer_llm", return_value=rag.llm):
        return asyncio.run(KnowledgeAgent(rag).run(AgentRequest(question=question, identity=identity, metadata=metadata or {})))


def test_reply_is_stored_with_its_own_search():
    import pytest

    retrieval_log._ENTRIES.clear()
    first = _ask("q1", "Bảy ngày [S1].")
    withheld = _ask("q2", "Bảy ngày.")  # no citation: the user must not see it, the monitor does
    with pytest.raises(RuntimeError):
        _ask("q3", RuntimeError("secret detail"))
    retrieval_log.record(RetrievalRequest(query="report"), ["admin"], RetrievalResponse(query="report", latency_ms=1, results=[]))
    report, failed, second, one = retrieval_log.entries()
    assert (one["query"], one["llm"]["model"], one["llm"]["reply"], one["llm"]["shown"]) == (
        "q1", "m", "Bảy ngày [S1].", first.answer)
    assert second["llm"]["reply"] == "Bảy ngày." and second["llm"]["shown"] == withheld.answer != "Bảy ngày."
    assert failed["llm"] == {"error": "RuntimeError"}
    assert report["llm"] is None


def test_only_an_administrator_gets_the_trace_and_it_is_never_stored():
    retrieval_log._ENTRIES.clear()
    asked = _ask("q", "Hoàn tiền [S1].", ("documents:read", "agents:diagnostics"), {"trace": True})
    assert asked.metadata["trace"] == [{"query": "q", "vector": [], "passages": [1]}]
    assert asked.metadata["model_step"] == {"reply": "Hoàn tiền [S1].", "passages": [
        {"source_id": "S1", "document": "d.md", "content": "Hoàn tiền trong 7 ngày."}]}
    hidden = _ask("q", "Hoàn tiền [S1].", metadata={"trace": True}).metadata
    assert "trace" not in hidden and "model_step" not in hidden
    assert "trace" not in _ask("q", "Hoàn tiền [S1].", ("documents:read", "agents:diagnostics")).metadata
    assert all("trace" not in entry for entry in retrieval_log.entries())
