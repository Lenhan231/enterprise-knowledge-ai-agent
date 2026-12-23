from types import SimpleNamespace
from unittest.mock import patch

from core.agents.knowledge.rag_service import RAGService
from core.database import search_settings
from core.llm import usage_log


def test_usage_totals_add_up_and_the_chosen_model_is_used():
    usage_log.record("m-test", {"input_tokens": 10, "output_tokens": 3}, 5)
    usage_log.record("m-test", None, 5)
    total = next(row for row in usage_log.snapshot()["totals"] if row["model"] == "m-test")
    assert (total["calls"], total["input_tokens"], total["output_tokens"]) == (2, 10, 3)

    default = SimpleNamespace(model_name="qwen/qwen3.8-27b")
    rag = RAGService(SimpleNamespace(), default)
    with patch.object(search_settings, "_saved", return_value={}):
        assert rag._answer_llm() is default
    with patch.object(search_settings, "_saved", return_value={"model": "openai/gpt-oss-20b"}), \
            patch("core.agents.knowledge.rag_service.GroqProvider") as provider:
        assert rag._answer_llm() is rag._answer_llm() is provider.return_value
        provider.assert_called_once_with(model="openai/gpt-oss-20b", temperature=0)
    with patch.object(search_settings, "_saved", return_value={"temperature": 0.7, "max_output_tokens": 300}), \
            patch("core.agents.knowledge.rag_service.GroqProvider") as provider:
        rag._answer_llm()
        provider.assert_called_once_with(model="qwen/qwen3.8-27b", temperature=0.7)
        assert search_settings.generation() == {"temperature": 0.7, "max_output_tokens": 300}
    for bad in ((2, 500), (0.5, 50), ("1", 500)):
        try:
            search_settings.save_generation(*bad)
        except ValueError:
            continue
        raise AssertionError(bad)
    try:
        search_settings.save_answer_model("something-else")
    except ValueError:
        return
    raise AssertionError("unknown model accepted")


def test_top_p_effort_and_input_limit_apply_only_when_set():
    from core.agents.knowledge import rag_service

    saved = {"model": "openai/gpt-oss-20b", "top_p": 0.5, "reasoning_effort": "high", "max_context_tokens": 2000}
    rag = RAGService(SimpleNamespace(), SimpleNamespace(model_name="qwen/qwen3.8-27b"))
    with patch.object(search_settings, "_saved", return_value=saved), \
            patch("core.agents.knowledge.rag_service.GroqProvider") as provider:
        chosen = rag._answer_llm()
        assert (chosen.top_p, chosen.reasoning_effort) == (0.5, "high")
        assert rag_service._context_limit() == 4800 - len(search_settings.DEFAULT_INSTRUCTION)
        with patch.object(search_settings, "instruction", return_value="x" * 4800):
            assert rag_service._context_limit() == 1200  # a long instruction never leaves the documents without room
        provider.assert_called_once_with(model="openai/gpt-oss-20b", temperature=0)
    with patch.object(search_settings, "_saved", return_value={}):
        assert rag_service._context_limit() == rag_service.MAX_CONTEXT_CHARS
    for bad in ({"top_p": 0}, {"reasoning_effort": "max"}, {"max_context_tokens": 100}):
        try:
            search_settings.save_generation(0, 1000, **bad)
        except ValueError:
            continue
        raise AssertionError(bad)
