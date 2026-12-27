"""Document mode remembers the conversation, so "what about SMS?" is searched with its subject."""

import asyncio
from unittest.mock import Mock, patch

import pytest

from core.agents.decision_support.orchestrator import AgentOrchestrator
from core.agents.knowledge.agent import KnowledgeAgent
from core.agents.knowledge.rag_service import CONVERSATION_CONTEXT, CURRENT_QUESTION, RAGResult, RAGService
from core.models.agents import AgentRequest, AgentResult, VerifiedIdentity

FOLLOW_UP = CURRENT_QUESTION + "còn sms thì sao" + CONVERSATION_CONTEXT + '[{"question": "Frontdesk có báo qua email không?"}]'


def ask(runtime, question, conversation="c", subject="alice", role="employee"):
    asyncio.run(runtime.run_mode(AgentRequest(
        question=question, conversation_id=conversation,
        identity=VerifiedIdentity(subject=subject, permissions={"documents:read"}, document_roles={role})), "knowledge"))


def test_earlier_turns_reach_the_agent_only_within_the_same_conversation_user_and_role():
    seen = []

    class Agent:
        def run(self, request):
            seen.append(request.metadata.get("_conversation_context"))
            missing = request.question == "unknown"
            return AgentResult(answer="A: " + request.question, agent="knowledge", evidence=[],
                               metadata={"ok": not missing, "insufficient_context": missing})

    runtime = AgentOrchestrator(Mock(), Agent(), Mock())
    ask(runtime, "unknown")
    ask(runtime, "one")
    assert seen == [None, [{"question": "unknown"}]]  # a refusal is no answer to refer to
    ask(runtime, "two")
    assert seen[-1][-1] == {"question": "one", "answer": "A: one"}
    ask(runtime, "three")
    ask(runtime, "four")
    assert [turn["question"] for turn in seen[-1]] == ["two", "three"]
    ask(runtime, "other chat", conversation="d")
    ask(runtime, "other user", subject="bob")
    ask(runtime, "other role", role="customer")
    assert seen[-3:] == [None, None, None]


@pytest.mark.parametrize("rewrite", [True, False])
@pytest.mark.parametrize("plan, searched", [
    ('{"questions": ["Frontdesk có báo qua SMS không?"]}', "Frontdesk có báo qua SMS không?"),
    ("not JSON", "còn sms thì sao"),
])
def test_a_follow_up_is_searched_without_the_earlier_turns(rewrite, plan, searched):
    rag = RAGService.__new__(RAGService)
    rag.llm = Mock()
    rag.llm.generate.side_effect = [plan, "Có [S1]."]
    rag.retrieve_contexts = Mock(return_value=[{
        "source_id": "S1", "document_name": "d", "chunk_index": 1, "content": "x", "metadata": {"document_id": "d"}}])
    with patch("core.database.search_settings.rewrite_question", return_value=rewrite):
        rag.generate_answer(FOLLOW_UP, decompose=True)
    assert rag.retrieve_contexts.call_args.args == (searched,)
    answer_prompt = rag.llm.generate.call_args.args[0]
    assert searched in answer_prompt and CONVERSATION_CONTEXT not in answer_prompt


def test_a_refused_follow_up_is_remembered_spelled_out():
    seen = []

    class Agent:
        def run(self, request):
            seen.append(request.metadata.get("_conversation_context"))
            return AgentResult(answer="không đủ dữ liệu", agent="knowledge", evidence=[], metadata={
                "ok": False, "insufficient_context": True, "searched_question": "Phụ cấp lưu trú của Cần Thơ là bao nhiêu?"})

    runtime = AgentOrchestrator(Mock(), Agent(), Mock())
    ask(runtime, "thế còn Cần Thơ?")
    ask(runtime, "đi biển đảo thì sao?")
    assert seen[-1] == [{"question": "Phụ cấp lưu trú của Cần Thơ là bao nhiêu?"}]


def test_the_latest_turn_is_labelled():
    rag = Mock()
    rag.generate_answer.return_value = RAGResult(answer="x")
    with patch("core.database.search_settings._saved", return_value={}):
        asyncio.run(KnowledgeAgent(rag).run(AgentRequest(
            question="đi biển đảo thì sao?",
            identity=VerifiedIdentity(subject="a", permissions={"documents:read"}, document_roles={"employee"}),
            metadata={"_conversation_context": [{"question": "Ninh Bình?"}, {"question": "Cần Thơ?"}]})))
    assert rag.generate_answer.call_args.args[0].endswith(
        '{"latest_turn": {"question": "Cần Thơ?"}, "older_turn": {"question": "Ninh Bình?"}}')
