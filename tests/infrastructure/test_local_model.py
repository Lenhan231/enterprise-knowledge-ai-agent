"""Without any Groq key the local open-weight model answers; as soon as there is a key, Groq does."""
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest

from core.llm.groq_provider import GroqProvider


@pytest.fixture
def provider(monkeypatch):
    monkeypatch.setenv("LOCAL_LLM_URL", "http://llm:8080/v1")
    monkeypatch.setenv("LOCAL_LLM_MODEL", "small-open-model")
    with patch("core.llm.key_store.server_keys", return_value=[]), \
            patch("core.llm.key_store.web_keys", return_value=[]) as web, patch("core.llm.usage_log.record"):
        provider = GroqProvider()
        provider._local = MagicMock()
        provider._local.with_options.return_value.chat.completions.create.return_value = SimpleNamespace(
            choices=[SimpleNamespace(message=SimpleNamespace(content="from the local model"))], usage=None)
        yield provider, web


def test_the_local_model_answers_without_a_key_and_is_named(provider):
    provider, _ = provider
    assert provider.generate("question") == "from the local model"
    assert provider.last_model == "small-open-model"


def test_a_key_added_on_the_page_moves_the_next_answer_to_groq(provider):
    provider, web = provider
    provider.generate("question")
    web.return_value = ["gsk_new"]
    provider._create = MagicMock(return_value=SimpleNamespace(output_text="from Groq"))
    assert provider.generate("question") == "from Groq"
    assert provider.last_model == provider.model_name


def test_a_picture_is_refused_so_the_caller_falls_back_to_ocr(provider):
    with pytest.raises(ValueError, match="text only"):
        provider[0].generate([{"role": "user", "content": []}])


def test_a_server_without_a_key_still_fails_loudly(monkeypatch):
    monkeypatch.delenv("LOCAL_LLM_URL", raising=False)
    with patch("core.llm.key_store.server_keys", return_value=[]), patch("core.llm.key_store.web_keys", return_value=[]):
        with pytest.raises(ValueError, match="GROQ_API_KEY"):
            GroqProvider()


@pytest.mark.parametrize("description, roles", [({}, ["system", "user"]), ({"description": ""}, ["user"])])
def test_an_empty_schema_description_leaves_the_prompt_as_it_was(provider, description, roles):
    provider[0].generate("question", response_schema={**description, "type": "object"})
    sent = provider[0]._local.with_options.return_value.chat.completions.create.call_args.kwargs
    assert [message["role"] for message in sent["messages"]] == roles
    assert sent["response_format"]["json_schema"]["schema"] == {"type": "object"}
