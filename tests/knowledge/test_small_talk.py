"""Greetings skip the search only when the answer instruction handles them, and real questions still get one."""
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest

from core.agents.knowledge.rag_service import RAGService
from core.database import search_settings


def ask(replies, instruction="Câu chào thì ghi [S0].", rewrite=False):
    prompts, replies = [], iter(replies)
    service = RAGService(retrieval_service=Mock(), llm=SimpleNamespace(
        model_name="qwen/x", generate=lambda prompt, **_: prompts.append(prompt) or next(replies)))
    service.retrieve_contexts = Mock(return_value=[])
    with patch.object(search_settings, "_saved", return_value={"instruction": instruction, "rewrite_question": rewrite}):
        return service.generate_answer("hello bạn", decompose=True), service.retrieve_contexts, prompts


@pytest.mark.parametrize("rewrite", [False, True])
def test_small_talk_is_answered_without_a_search(rewrite):
    result, search, prompts = ask(['{"questions": []}', "Chào bạn! [S0]"], rewrite=rewrite)
    assert result.answer == "Chào bạn!" and not result.insufficient_context
    search.assert_not_called()
    assert len(prompts) == 2


@pytest.mark.parametrize("reply", ["NEED_SEARCH", "NEED_SEARCH [S0]", "Nghỉ 12 ngày.", "Nghỉ 12 ngày [S1]."])
def test_a_real_question_let_through_by_mistake_is_searched(reply):
    _, search, _ = ask(['{"questions": []}', reply])
    assert search.call_args.args[0] == "hello bạn"


def test_an_instruction_without_s0_keeps_its_prompt_and_always_searches():
    _, search, prompts = ask(['{"questions": []}'], instruction="Chỉ dựa trên nguồn.")
    search.assert_called_once()
    assert "no search" not in prompts[0]
