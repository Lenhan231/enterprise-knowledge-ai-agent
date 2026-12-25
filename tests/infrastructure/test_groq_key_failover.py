import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

import httpx
from openai import RateLimitError

from core.llm.groq_provider import GroqProvider


def limited(retry_after="60"):
    response = httpx.Response(429, request=httpx.Request("POST", "https://example.invalid/responses"),
                              headers={"retry-after": retry_after})
    return RateLimitError("test quota", response=response, body={"message": "test quota"})


def client():
    result = Mock()
    result.with_options.return_value = result
    result.responses.create.return_value = SimpleNamespace(output_text="OK", usage=None)
    return result


class GroqKeyFailoverTest(unittest.TestCase):
    def test_key_one_429_uses_key_two_and_keeps_it_for_next_request(self):
        first, second = client(), client()
        first.responses.create.side_effect = limited("3600")
        with patch("core.llm.groq_provider.OpenAI", side_effect=[first, second]), \
             patch("core.llm.groq_provider.time.monotonic", return_value=100):
            provider = GroqProvider(api_keys=["fake-one", "fake-two"])
            try:
                self.assertEqual(provider.generate("audit", max_output_tokens=3072), "OK")
                self.assertEqual(provider.generate("next audit", max_output_tokens=3072), "OK")
                self.assertEqual(first.responses.create.call_count, 1)
                self.assertEqual(second.responses.create.call_count, 2)
                self.assertEqual(provider._active, 1)
                self.assertEqual(second.responses.create.call_args.kwargs["max_output_tokens"], 3072)
            finally:
                provider.close()

    def test_both_limited_then_calls_during_cooldown_make_no_http_attempt(self):
        first, second = client(), client()
        first_error, second_error = limited("3600"), limited("60")
        first.responses.create.side_effect = first_error
        second.responses.create.side_effect = second_error
        with patch("core.llm.groq_provider.OpenAI", side_effect=[first, second]), \
             patch("core.llm.groq_provider.time.monotonic", return_value=100):
            provider = GroqProvider(api_keys=["fake-one", "fake-two"])
            try:
                for _ in range(2):
                    with self.assertRaises(RateLimitError) as raised:
                        provider.generate("audit")
                    self.assertIs(raised.exception, second_error)
                first.responses.create.assert_called_once()
                second.responses.create.assert_called_once()
            finally:
                provider.close()

    def test_key_two_is_retried_after_its_cooldown_even_when_key_one_still_cooling(self):
        first, second = client(), client()
        first.responses.create.side_effect = limited("3600")
        second.responses.create.side_effect = [limited("60"), SimpleNamespace(output_text="Recovered", usage=None)]
        with patch("core.llm.groq_provider.OpenAI", side_effect=[first, second]), \
             patch("core.llm.groq_provider.time.monotonic", return_value=100) as clock:
            provider = GroqProvider(api_keys=["fake-one", "fake-two"])
            try:
                with self.assertRaises(RateLimitError):
                    provider.generate("audit")
                clock.return_value = 161
                self.assertEqual(provider.generate("audit again"), "Recovered")
                first.responses.create.assert_called_once()
                self.assertEqual(second.responses.create.call_count, 2)
            finally:
                provider.close()

    def _generate_with_clock(self, clients, seconds=60):
        from core.agents.runtime import deadline
        now = [100.0]
        with patch("core.llm.groq_provider.OpenAI", side_effect=clients), \
             patch("time.monotonic", side_effect=lambda: now[0]), \
             patch("core.llm.groq_provider.time.sleep", side_effect=lambda s: now.__setitem__(0, now[0] + s)) as sleep:
            provider = GroqProvider(api_keys=[f"fake-{i}" for i in range(len(clients))])
            token = deadline.set(now[0] + seconds)
            try:
                return provider.generate("q"), sleep
            finally:
                deadline.reset(token)
                provider.close()

    def test_waits_for_the_key_that_frees_first_when_all_are_limited(self):
        first, second = client(), client()
        first.responses.create.side_effect = limited("28")
        second.responses.create.side_effect = [limited("20"), SimpleNamespace(output_text="Recovered", usage=None)]
        answer, sleep = self._generate_with_clock([first, second])
        self.assertEqual(answer, "Recovered")
        sleep.assert_called_once_with(20.5)
        first.responses.create.assert_called_once()

    def test_does_not_wait_past_the_question_deadline_or_forever(self):
        only = client()
        only.responses.create.side_effect = limited("20")
        with self.assertRaises(RateLimitError):  # the search planner has 15 seconds
            self._generate_with_clock([only], seconds=15)
        only.responses.create.assert_called_once()
        always = client()
        always.responses.create.side_effect = limited("20")
        with self.assertRaises(RateLimitError):
            self._generate_with_clock([always], seconds=60)
        self.assertEqual(always.responses.create.call_count, 3)

    def test_empty_key_two_and_duplicate_keys_do_not_create_another_client(self):
        for keys in (["fake-one", ""], ["fake-one", "fake-one"]):
            with self.subTest(keys=keys), patch("core.llm.groq_provider.OpenAI", return_value=client()) as factory:
                provider = GroqProvider(api_keys=keys)
                try:
                    self.assertEqual(len(provider._clients), 1)
                    factory.assert_called_once()
                finally:
                    provider.close()


class SQLGroqKeyFailoverTest(unittest.IsolatedAsyncioTestCase):
    async def test_sql_uses_third_groq_key_and_preserves_model(self):
        from core.agents.sql.agent import SQLAnalyticsAgent
        clients = [client() for _ in range(3)]
        for item in clients[:2]:
            item.responses.create.side_effect = limited()
        with patch('core.llm.groq_provider.OpenAI', side_effect=clients):
            provider = GroqProvider(model='same-test-model', api_keys=['fake-one', 'fake-two', 'fake-three'])
        try:
            result = await SQLAnalyticsAgent(Mock(), llm=provider)._generate_sql('same prompt')
            self.assertEqual('OK', result)
            for item in clients:
                item.responses.create.assert_called_once()
                self.assertEqual('same-test-model', item.responses.create.call_args.kwargs['model'])
                self.assertEqual('same prompt', item.responses.create.call_args.kwargs['input'])
        finally:
            provider.close()

    async def test_all_three_groq_keys_limited_does_not_try_cloudflare(self):
        from core.agents.sql.agent import SQLAnalyticsAgent
        from core.llm.Cloudflare_provider import CloudflareProvider
        clients = [client() for _ in range(3)]
        for item in clients:
            item.responses.create.side_effect = limited()
        with patch('core.llm.groq_provider.OpenAI', side_effect=clients):
            provider = GroqProvider(api_keys=['fake-one', 'fake-two', 'fake-three'])
        try:
            with patch.dict('os.environ', {'CLOUDFLARE_ACCOUNT_ID': 'test', 'CLOUDFLARE_API_TOKEN': 'test'}), \
                 patch.object(CloudflareProvider, '__init__', side_effect=AssertionError('No cross-provider fallback')) as cloudflare:
                with self.assertRaises(RateLimitError):
                    await SQLAnalyticsAgent(Mock(), llm=provider)._generate_sql('same prompt')
                cloudflare.assert_not_called()
                for item in clients:
                    item.responses.create.assert_called_once()
        finally:
            provider.close()


def server_error(status):
    from openai import InternalServerError
    response = httpx.Response(status, request=httpx.Request("POST", "https://example.invalid/responses"))
    return InternalServerError("over capacity", response=response, body={"message": "over capacity"})


class GroqOverCapacityRetryTest(unittest.TestCase):
    def test_503_is_retried_once_then_succeeds_and_other_5xx_is_not(self):
        only = client()
        only.responses.create.side_effect = [server_error(503), SimpleNamespace(output_text="OK", usage=None)]
        with patch("core.llm.groq_provider.OpenAI", return_value=only), \
             patch("core.llm.groq_provider.time.sleep") as sleep:
            provider = GroqProvider(api_keys=["fake"])
            try:
                self.assertEqual(provider.generate("q"), "OK")
                self.assertEqual(only.responses.create.call_count, 2)
                sleep.assert_called_once()
                only.responses.create.side_effect = [server_error(503), server_error(503)]
                with self.assertRaises(Exception):
                    provider.generate("q")
                only.responses.create.side_effect = [server_error(500)]
                only.responses.create.reset_mock()
                with self.assertRaises(Exception):
                    provider.generate("q")
                self.assertEqual(only.responses.create.call_count, 1)
            finally:
                provider.close()
