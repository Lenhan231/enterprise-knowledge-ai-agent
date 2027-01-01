"""Document mode remembers the conversation, so "what about SMS?" is searched with its subject."""

import asyncio
from unittest.mock import Mock, patch

import pytest

from core.agents.decision_support import context_compression
from core.agents.decision_support.orchestrator import AgentOrchestrator
from core.agents.knowledge.agent import KnowledgeAgent
from core.agents.knowledge.rag_service import CONVERSATION_CONTEXT, CURRENT_QUESTION, RAGResult, RAGService
from core.models.agents import AgentRequest, AgentResult, VerifiedIdentity

FOLLOW_UP = CURRENT_QUESTION + "còn sms thì sao" + CONVERSATION_CONTEXT + '[{"question": "Frontdesk có báo qua email không?"}]'


def ask(runtime, question, conversation="c", subject="alice", role="employee"):
    async def turn():
        result = await runtime.run_mode(AgentRequest(
            question=question, conversation_id=conversation,
            identity=VerifiedIdentity(subject=subject, permissions={"documents:read"}, document_roles={role})), "knowledge")
        await asyncio.gather(*context_compression._running)  # the summary is written after the reply
        return result

    return asyncio.run(turn())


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


class Echo:
    def __init__(self):
        self.seen = []

    def run(self, request):
        self.seen.append(request.metadata)
        return AgentResult(answer="A: " + request.question, agent="knowledge", evidence=[], metadata={"ok": True})


def test_older_turns_become_numbered_notes():
    agent = Echo()
    runtime = AgentOrchestrator(Mock(), agent, Mock())
    with patch.object(context_compression, "_shorten", side_effect=str.upper):
        results = [ask(runtime, question) for question in ("one", "two", "three", "four", "five")]
        ask(runtime, "other role", role="customer")
    assert agent.seen[4]["_conversation_summary"] == "1. one → A: ONE\n2. two → A: TWO"
    assert [turn["question"] for turn in agent.seen[4]["_conversation_context"]] == ["three", "four"]
    assert "context_compression" not in results[2].metadata
    assert results[4].metadata["context_compression"]["turns"] == 2
    assert "_conversation_summary" not in agent.seen[5], "another role never sees the notes"


def test_a_very_long_chat_loses_old_answers_before_old_questions():
    history = context_compression.History()
    history.notes = [[f"câu hỏi số {number}", "trả lời " * 20] for number in range(1, 21)]
    summary = history.summary
    assert len(summary) <= context_compression.MAX_CHARS
    assert summary.startswith("1. câu hỏi số 1\n") and "20. câu hỏi số 20 → trả lời" in summary
    history.notes = [["q" * 160, "a"]] * 24
    assert len(history.summary) <= context_compression.MAX_CHARS and "24. q" in history.summary


def test_a_note_is_still_written_without_a_model():
    answer = "Nhân viên được nghỉ 12 ngày. " * 10 + "Dựa trên [S1], [S2]"
    with patch("core.llm.key_store.server_keys", return_value=[]), patch("core.llm.key_store.web_keys", return_value=[]):
        note = context_compression._shorten(answer)
        assert context_compression._shorten("Bảy ngày. Dựa trên [S1]") == "Bảy ngày."
    assert note.startswith("Nhân viên được nghỉ 12 ngày.") and len(note) == 120
    with patch("core.llm.key_store.server_keys", return_value=["k"]), patch.object(context_compression, "_provider", Mock(
            generate=Mock(side_effect=RuntimeError("busy")))):
        assert context_compression._shorten(answer) == note


def test_the_summary_reaches_the_search_plan_as_untrusted_context():
    agent = KnowledgeAgent.__new__(KnowledgeAgent)
    agent.rag = Mock()
    agent.rag.generate_answer.return_value = RAGResult(answer="x [S1]")
    asyncio.run(agent.run(AgentRequest(
        question="còn cái đầu tiên?", metadata={"_conversation_context": [{"question": "b"}], "_conversation_summary": "Đã hỏi về A."},
        identity=VerifiedIdentity(subject="a", permissions={"documents:read"}, document_roles={"admin"}))))
    asked = agent.rag.generate_answer.call_args.args[0]
    assert asked.index(CONVERSATION_CONTEXT) < asked.index('"summary_of_earlier_turns": "Đã hỏi về A."')
