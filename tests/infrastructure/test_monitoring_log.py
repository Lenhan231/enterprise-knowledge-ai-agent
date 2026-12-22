from unittest.mock import patch

from core.database import monitoring_log
from core.llm import usage_log
from core.retrieval import retrieval_log
from core.retrieval.retrieval import RetrievalRequest, RetrievalResponse


def test_nothing_is_saved_outside_the_deployed_backend(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://unused")
    monkeypatch.delenv("BACKEND_ONLY", raising=False)
    with patch.object(monitoring_log._writer, "submit") as submit:
        monitoring_log.save("1", "llm_call", {})
        monkeypatch.setenv("BACKEND_ONLY", "1")
        monitoring_log.save("1", "llm_call", {})
    submit.assert_called_once()


def test_a_database_error_never_reaches_the_answer(monkeypatch):
    monkeypatch.setenv("DATABASE_URL", "postgresql://unused")
    monkeypatch.setenv("BACKEND_ONLY", "1")
    monkeypatch.setattr(usage_log, "_restored", False)
    with patch.object(monitoring_log, "_execute", side_effect=RuntimeError("down")):
        monitoring_log._write("1", "llm_call", {})
        assert "totals" in usage_log.snapshot()
    assert usage_log._restored is False  # the next refresh tries again


def test_entries_from_before_a_restart_come_back_once_behind_the_new_ones(monkeypatch):
    for module in (usage_log, retrieval_log):
        monkeypatch.setattr(module, "_restored", False)
    monkeypatch.setattr(usage_log, "_totals", {})
    usage_log._calls.clear()
    retrieval_log._ENTRIES.clear()
    usage_log.record("m", {"input_tokens": 10, "output_tokens": 3}, 5)
    retrieval_log.record(RetrievalRequest(query="new"), ["admin"], RetrievalResponse(query="new", latency_ms=1, results=[]))
    old_call = {"at": "2026-12-01", "model": "m", "input_tokens": 1, "output_tokens": 1, "elapsed_ms": 1}
    saved = {"llm_call": [old_call], "retrieval": [{"id": "b", "query": "old 2"}, {"id": "a", "query": "old 1"}]}
    with patch.object(monitoring_log, "enabled", return_value=True), \
            patch.object(monitoring_log, "earlier", side_effect=lambda kind, limit: saved[kind]), \
            patch.object(monitoring_log, "keep_newest"), \
            patch.object(monitoring_log, "earlier_token_totals",
                         return_value=[{"model": "m", "calls": 7, "input_tokens": 100, "output_tokens": 50}]):
        for _ in range(2):  # reading twice must not add them twice
            usage, entries = usage_log.snapshot(), retrieval_log.entries()
    assert usage["totals"] == [{"model": "m", "calls": 8, "input_tokens": 110, "output_tokens": 53}]
    assert [call["at"] == "2026-12-01" for call in usage["calls"]] == [False, True]
    assert [entry["query"] for entry in entries] == ["new", "old 2", "old 1"]
