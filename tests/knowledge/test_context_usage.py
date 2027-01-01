import unittest
from unittest.mock import patch

from core.agents.knowledge.rag_service import RAGService
from core.database import search_settings
from core.llm import usage_log
from tests.knowledge.test_rag import FakeRetrieval, context


class CountingLLM:
    model_name = "test-model"

    def __init__(self, sent):
        self.sent = sent

    def generate(self, prompt, **_):
        usage_log.record("test-model", {"input_tokens": self.sent, "output_tokens": 5}, 1)
        return "Report concerns [S1]."


class ContextUsageTest(unittest.TestCase):
    def answer(self, sent):
        row = {**context(), "source_id": "S1"}
        with patch.object(search_settings, "generation", return_value={"max_context_tokens": 8000}), \
                patch.object(search_settings, "instruction", return_value="x" * 240):
            return RAGService(FakeRetrieval([]), CountingLLM(sent)).generate_from_contexts("policy?", [row])

    def test_reports_the_provider_count_against_the_saved_limit(self):
        self.assertEqual(self.answer(2000).context_usage, {"input_tokens": 2000, "limit_tokens": 8000})

    def test_no_count_when_the_provider_gives_none(self):
        usage_log.last_input.set(999)  # an earlier call must not be shown as this answer's
        self.assertIsNone(self.answer(None).context_usage)
