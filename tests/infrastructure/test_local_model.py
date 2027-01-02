"""Without any Groq key the local open-weight model answers; as soon as there is a key, Groq does."""
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import httpx
import openai
import pytest

from core.agents.runtime import time_scale
from core.llm import groq_provider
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


def _used_up():
    request = httpx.Request("POST", "https://api.groq.com")
    return openai.RateLimitError("daily limit", response=httpx.Response(429, headers={"retry-after": "3600"}, request=request), body=None)


@pytest.mark.parametrize("failure", [_used_up(), openai.APIConnectionError(request=httpx.Request("POST", "https://api.groq.com"))])
def test_the_open_weight_model_takes_over_while_groq_cannot_answer(provider, monkeypatch, failure):
    provider, web = provider
    monkeypatch.setattr(groq_provider, "_out_until", {})
    web.return_value = ["gsk_one", "gsk_two"]
    provider._create = MagicMock(side_effect=failure)
    assert not groq_provider.on_backup()
    with pytest.raises(type(failure)):  # this request has no time for a slow model, but the next one knows
        provider.generate("question")
    assert groq_provider.on_backup() and not provider.used_local

    asked, token = provider._create.call_count, time_scale.set(8.0)
    try:
        assert provider.generate("question") == "from the local model"
        assert provider.used_local and provider.last_model == "small-open-model"
        assert provider._create.call_count == asked  # Groq is left alone for a while
        groq_provider._out_until[provider.model_name] = 0
        provider._cooldowns = [0.0, 0.0]
        provider._create = MagicMock(return_value=SimpleNamespace(output_text="from Groq"))
        assert provider.generate("question") == "from Groq" and not provider.used_local
    finally:
        time_scale.reset(token)


def test_a_server_without_the_open_weight_model_is_never_on_backup(monkeypatch):
    monkeypatch.delenv("LOCAL_LLM_URL", raising=False)
    monkeypatch.setattr(groq_provider, "_out_until", {"qwen/qwen3.8-27b": float("inf")})
    assert not groq_provider.on_backup()


@pytest.mark.parametrize("mode, groq_out, answers", [
    ("off", True, "error"), ("backup", False, "from Groq"), ("backup", True, "from the local model"), ("always", False, "from the local model"),
])
def test_the_administrator_chooses_when_the_open_weight_model_answers(provider, monkeypatch, mode, groq_out, answers):
    provider, web = provider
    web.return_value = ["gsk_one"]
    monkeypatch.setattr(groq_provider, "_out_until", {})
    monkeypatch.setattr(groq_provider.search_settings, "local_model", lambda: mode)
    provider._create = MagicMock(side_effect=_used_up() if groq_out else None, return_value=SimpleNamespace(output_text="from Groq"))
    token = time_scale.set(8.0)
    try:
        if answers == "error":
            with pytest.raises(openai.RateLimitError):
                provider.generate("question")
            assert not groq_provider.on_backup() and not provider.small
        else:
            assert provider.generate("question") == answers
            assert provider.small == groq_provider.on_backup() == (answers == "from the local model")
    finally:
        time_scale.reset(token)
    if mode == "always":  # dashboards and reports have no time for it, so Groq keeps writing those
        assert not provider.small and provider.generate("question") == "from Groq"
