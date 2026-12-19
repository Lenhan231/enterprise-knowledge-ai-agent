import asyncio
from types import SimpleNamespace
from unittest.mock import patch

from fastapi.testclient import TestClient

from core.agents.knowledge.agent import KnowledgeAgent
from core.database import search_settings
from core.models.agents import AgentRequest, VerifiedIdentity


def test_saved_depth_applies_and_a_question_cannot_override_it():
    seen = []

    def generate_answer(question, **options):
        seen.append(options)
        return SimpleNamespace(source_ids=[], contexts=[], insufficient_context=True, verification=None,
                               answer="none", withheld_draft=None, prompt_sha256=None)

    agent = KnowledgeAgent.__new__(KnowledgeAgent)
    agent.rag = SimpleNamespace(generate_answer=generate_answer)
    identity = VerifiedIdentity(subject="u", permissions=frozenset({"documents:read"}),
                                document_roles=frozenset({"employee"}))
    saved = {**search_settings.defaults(), "rerank_top": 3, "embedding_top": 10}
    with patch.object(search_settings, "load", return_value=saved):
        asyncio.run(agent.run(AgentRequest(question="q", identity=identity,
                                           metadata={"answer_top": 9, "rerank_top": 50})))
    assert (seen[0]["limit"], seen[0]["candidates"]) == (3, 10)


def test_limits_and_benchmark_defaults():
    values = search_settings.defaults()
    assert search_settings.validate(values) == values
    for bad in ({"chunk_size": 4096}, {"chunk_overlap": 500}, {"rerank_top": -1}, {"embedding_top": "30"}):
        try:
            search_settings.validate({**values, **bad})
        except ValueError:
            continue
        raise AssertionError(bad)
    with patch.object(search_settings, "load", return_value=values):
        assert search_settings.chunk_options() == {}


def test_settings_endpoint_requires_sign_in():
    from app.main import app

    assert TestClient(app).get("/api/admin/search-settings").status_code == 401


def test_admin_instruction_replaces_the_default_and_keeps_sources_after_it():
    from core.prompts.Knowledge import DEFAULT_INSTRUCTION, answer_prompt

    with patch.object(search_settings, "_saved", return_value={}):
        assert search_settings.instruction() == DEFAULT_INSTRUCTION
    with patch.object(search_settings, "_saved", return_value={"instruction": "Chỉ {ngắn gọn} [S1]."}):
        prompt = answer_prompt(search_settings.instruction(), "NGUON", "HOI")
    assert prompt.index("{ngắn gọn}") < prompt.index("NGUON") < prompt.index("HOI")
    with patch.object(search_settings, "_merge") as merge:
        assert search_settings.save_instruction("   ") == DEFAULT_INSTRUCTION
        merge.assert_called_with({"instruction": ""})
    try:
        search_settings.save_instruction("x" * 4001)
    except ValueError:
        return
    raise AssertionError("too long")


def test_rerank_top_zero_searches_without_the_reranker():
    seen = []

    def generate_answer(question, **options):
        seen.append(options)
        return SimpleNamespace(source_ids=[], contexts=[], insufficient_context=True, verification=None,
                               answer="none", withheld_draft=None, prompt_sha256=None)

    agent = KnowledgeAgent.__new__(KnowledgeAgent)
    agent.rag = SimpleNamespace(generate_answer=generate_answer)
    identity = VerifiedIdentity(subject="u", permissions=frozenset({"documents:read"}),
                                document_roles=frozenset({"employee"}))
    saved = search_settings.validate({**search_settings.defaults(), "rerank_top": 0, "direct_top": 8})
    with patch.object(search_settings, "load", return_value=saved):
        asyncio.run(agent.run(AgentRequest(question="q", identity=identity)))
    assert (seen[0]["retrieval_method"], seen[0]["limit"]) == ("dense", 8)


def test_s0_shows_an_unsourced_answer_only_when_the_instruction_allows_it():
    from core.agents.knowledge.rag_service import RAGService

    contexts = [{"source_id": "S1", "document_name": "p.pdf", "chunk_index": 0, "content": "x",
                 "metadata": {"document_id": "D"}}]
    llm = SimpleNamespace(generate=lambda prompt, **_: "Tôi là chatbot [S0].")
    rag = RAGService(SimpleNamespace(), llm)
    with patch.object(search_settings, "_saved", return_value={"instruction": "Câu chào thì ghi [S0]."}):
        allowed = rag.generate_from_contexts("bạn là ai", contexts)
    assert (allowed.answer, allowed.contexts, allowed.source_ids) == ("Tôi là chatbot.", [], [])
    with patch.object(search_settings, "_saved", return_value={}):
        refused = rag.generate_from_contexts("bạn là ai", contexts)
    assert refused.withheld_draft == "Tôi là chatbot [S0]."


def test_a_session_over_its_token_limit_is_not_answered_again():
    from core.llm import usage_log

    calls = []

    def generate_answer(question, **options):
        calls.append(question)
        usage_log.record("m-session", {"input_tokens": 900, "output_tokens": 200}, 1)
        return SimpleNamespace(source_ids=[], contexts=[], insufficient_context=True, verification=None,
                               answer="none", withheld_draft=None, prompt_sha256=None)

    agent = KnowledgeAgent.__new__(KnowledgeAgent)
    agent.rag = SimpleNamespace(generate_answer=generate_answer)
    identity = VerifiedIdentity(subject="u-limit", permissions=frozenset({"documents:read"}),
                                document_roles=frozenset({"employee"}))
    ask = lambda chat: asyncio.run(agent.run(AgentRequest(question="q", identity=identity, conversation_id=chat)))
    with patch.object(search_settings, "session_token_limit", return_value=1000):
        ask("a")
        refused = ask("a")
        ask("b")
    assert len(calls) == 2 and refused.metadata["session_limit_reached"]


def test_only_known_ocr_engines_are_saved_and_read():
    with patch.object(search_settings, "_merge") as merge:
        search_settings.save_ocr_engine("tesseract")
        merge.assert_called_once_with({"ocr_engine": "tesseract"})
        try:
            search_settings.save_ocr_engine("paddle")
        except ValueError:
            pass
        else:
            raise AssertionError("unknown engine accepted")
    with patch.object(search_settings, "_saved", return_value={"ocr_engine": "paddle"}):
        assert search_settings.ocr_engine() == ""
