"""Knowledge messages distinguish access denial, no matches and insufficient evidence."""

import os
from pathlib import Path
import sys
import unittest
from core.agents.knowledge.claim_verification import VERIFICATION_UNAVAILABLE_ANSWER
from unittest.mock import AsyncMock, Mock, patch

import jwt
from fastapi import FastAPI
from fastapi.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))
from app.agents import router
from app.security import ACCESS_DENIED_MESSAGE
from core.agents.knowledge.agent import KnowledgeAgent
from core.models.agents import AgentRequest, VerifiedIdentity
from core.prompts.Knowledge import INSUFFICIENT_ANSWER, NO_MATCHING_DOCUMENTS_ANSWER
from core.agents.knowledge.rag_service import RAGService


class KnowledgeOutcomeTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.rag = RAGService.__new__(RAGService)
        self.rag.llm = Mock()
        self.contexts = [{"source_id": "S1", "document_name": "policy.pdf", "chunk_index": 0,
                          "content": "Authorized policy text", "metadata": {"document_id": "DOC-1"}}]

    def test_no_matches_returns_message_without_calling_llm(self):
        result = self.rag.generate_from_contexts("policy?", [])
        self.assertEqual(result.answer, NO_MATCHING_DOCUMENTS_ANSWER)
        self.assertTrue(result.insufficient_context)
        self.assertEqual(result.source_ids, [])
        self.rag.llm.generate.assert_not_called()

    def test_existing_evidence_can_be_insufficient(self):
        self.rag.llm.generate.return_value = INSUFFICIENT_ANSWER
        result = self.rag.generate_from_contexts("policy?", self.contexts)
        self.assertEqual(result.answer, INSUFFICIENT_ANSWER)
        self.assertEqual(result.contexts, self.contexts)
        self.assertTrue(result.insufficient_context)
        self.assertIn(INSUFFICIENT_ANSWER, self.rag.llm.generate.call_args.args[0])

    def test_trailing_stock_insufficient_sentence_is_dropped_from_cited_answer(self):
        self.rag.llm.generate.return_value = "Docs cover only leave handover [S1].\n\n" + INSUFFICIENT_ANSWER
        result = self.rag.generate_from_contexts("policy?", self.contexts)
        self.assertEqual(result.answer, "Docs cover only leave handover [S1].")
        self.assertFalse(result.insufficient_context)

    def test_supported_answer_still_requires_valid_citations(self):
        self.rag.llm.generate.return_value = "Policy text [S1]"
        result = self.rag.generate_from_contexts("policy?", self.contexts)
        self.assertFalse(result.insufficient_context)
        self.assertEqual(result.source_ids, ["S1"])
        # A reference mark copied from the document is not a source: ignored beside a real one, never enough alone.
        self.rag.llm.generate.return_value = "E5-small [M5] [S1]"
        result = self.rag.generate_from_contexts("policy?", self.contexts)
        self.assertEqual((result.answer, result.source_ids), ("E5-small [M5] [S1]", ["S1"]))
        for answer, reason in (("Unsupported answer", "uncited_answer"), ("E5-small [M5]", "uncited_answer"),
                               ("Unknown source [S99]", "unknown_citation")):
            with self.subTest(answer=answer):
                self.rag.llm.generate.return_value = answer
                withheld = self.rag.generate_from_contexts("policy?", self.contexts)
                self.assertEqual(withheld.answer, VERIFICATION_UNAVAILABLE_ANSWER)  # fail closed, no 503
                self.assertEqual((withheld.verification.status, withheld.verification.reason), ("unavailable", reason))
                self.assertEqual(withheld.source_ids, [])

    def test_only_the_model_of_a_setup_without_a_key_is_asked_which_passage_it_used(self):
        generate = self.rag.llm.generate
        for has_keys, replies, answer, calls in (
            (False, ["Mỗi tuần.", '{"source": "S1"}'], "Mỗi tuần. [S1]", 2),
            (False, ["Mỗi tuần.", '{"source": "none"}'], VERIFICATION_UNAVAILABLE_ANSWER, 2),
            (False, ["Mỗi tuần.", RuntimeError("stopped")], VERIFICATION_UNAVAILABLE_ANSWER, 2),
            (False, ["Mỗi tuần [S1]."], "Mỗi tuần [S1].", 1),
            (False, [INSUFFICIENT_ANSWER], INSUFFICIENT_ANSWER, 1),
            (True, ["Mỗi tuần."], VERIFICATION_UNAVAILABLE_ANSWER, 1),
        ):
            with self.subTest(has_keys=has_keys, replies=replies):
                generate.reset_mock()
                self.rag.llm.has_keys, generate.side_effect = has_keys, replies
                self.assertEqual(self.rag.generate_from_contexts("policy?", self.contexts).answer, answer)
                self.assertEqual(generate.call_count, calls)
                first = generate.call_args_list[0].args[0]
                self.assertTrue(generate.call_args.args[0].startswith(first))  # so the passages need no second reading
                if calls == 2:
                    schema = generate.call_args.kwargs["response_schema"]
                    self.assertEqual(schema["properties"]["source"]["enum"], ["S1", "none"])

    async def test_knowledge_propagates_both_empty_outcomes(self):
        self.enterContext(patch.dict(os.environ, {"KNOWLEDGE_MULTIQUERY_ENABLED": "1"}))
        identity = VerifiedIdentity(subject="viewer", permissions={"documents:read"}, document_roles={"employee"})
        for contexts in ([], self.contexts):
            with self.subTest(has_context=bool(contexts)):
                self.rag.llm.generate.return_value = INSUFFICIENT_ANSWER
                outcome = self.rag.generate_from_contexts("policy?", contexts)
                service = Mock()
                service.generate_answer.return_value = outcome
                result = await KnowledgeAgent(service).run(AgentRequest(question="policy?", identity=identity))
                self.assertEqual(result.answer, outcome.answer)
                self.assertTrue(result.metadata["insufficient_context"])
                self.assertEqual(result.evidence, [])
                service.generate_answer.assert_called_once_with(
                    "policy?", decompose=True, verify_claims=False, roles=["employee"], retrieval_method="dense_rerank",
                )

    async def test_search_details_are_kept_even_when_nothing_is_cited(self):
        identity = VerifiedIdentity(subject="viewer", permissions={"documents:read"}, document_roles={"employee"})
        contexts = [{**self.contexts[0], "retrieval_details": {
            "lexical_queries": {"vn": "hủy PO", "en": "cancel PO"}, "reranker_candidate_count": 30,
            "reranker_model": "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1", "context_radius": 1}}]
        self.rag.llm.generate.return_value = INSUFFICIENT_ANSWER
        service = Mock()
        service.generate_answer.return_value = self.rag.generate_from_contexts("huy PO?", contexts)
        result = await KnowledgeAgent(service).run(AgentRequest(question="huy PO?", identity=identity))
        self.assertEqual(result.evidence, [])
        self.assertEqual(result.metadata["search"], {
            "lexical_queries": {"vn": "hủy PO", "en": "cancel PO"}, "candidate_count": 30,
            "passages_to_model": 1, "reranker_model": "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1",
            "context_radius": 1})
        # every passage the model saw is listed for the UI, marked unused when nothing cites it
        self.assertEqual([(row["source_id"], row["used"]) for row in result.metadata["retrieved"]],
                         [(contexts[0]["source_id"], False)])
        self.assertEqual(result.metadata["retrieved"][0]["score"], contexts[0].get("similarity_score"))

    async def test_multiquery_switch_defaults_off_and_requires_explicit_one(self):
        identity = VerifiedIdentity(subject="viewer", permissions={"documents:read"}, document_roles={"employee"})
        for value in (None, "0", "1", "invalid"):
            with self.subTest(value=value), patch.dict(os.environ):
                os.environ.pop("KNOWLEDGE_MULTIQUERY_ENABLED", None)
                if value is not None:
                    os.environ["KNOWLEDGE_MULTIQUERY_ENABLED"] = value
                service = Mock()
                service.generate_answer.return_value = self.rag.generate_from_contexts("policy?", [])
                await KnowledgeAgent(service).run(AgentRequest(question="policy?", identity=identity))
                self.assertEqual(service.generate_answer.call_args.kwargs["decompose"], value == "1")
                self.assertEqual(service.generate_answer.call_args.kwargs["roles"], ["employee"])


class KnowledgeAccessMessageTest(unittest.TestCase):
    def setUp(self):
        self.secret = "test-only-knowledge-message-secret-32-chars"
        self.enterContext(patch.dict(os.environ, {"AUTH_SECRET_KEY": self.secret}))
        application = FastAPI()
        application.include_router(router)
        self.client = self.enterContext(TestClient(application))

    def headers(self, role):
        token = jwt.encode({"sub": "test-user", "role": role}, self.secret, algorithm="HS256")
        return {"Authorization": "Bearer " + token}

    def test_missing_feature_permission_is_403_without_running_knowledge(self):
        with patch("app.agents._get_runtime", new_callable=AsyncMock) as runtime:
            response = self.client.post("/api/agents/chat", headers=self.headers("document_uploader"),
                                        json={"question": "policy?", "agent_mode": "knowledge"})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["detail"], ACCESS_DENIED_MESSAGE)
        runtime.assert_not_called()

    def test_runtime_permission_denial_uses_the_same_message(self):
        runtime = Mock()
        runtime.run_mode = AsyncMock(side_effect=PermissionError("private diagnostic"))
        with patch("app.agents._get_runtime", new_callable=AsyncMock, return_value=runtime), \
             patch("app.agents._record_agent_run"):
            response = self.client.post("/api/agents/chat", headers=self.headers("employee"),
                                        json={"question": "policy?", "agent_mode": "knowledge"})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["detail"], ACCESS_DENIED_MESSAGE)
        self.assertNotIn("private diagnostic", response.text)

    def test_missing_session_still_returns_401(self):
        response = self.client.post("/api/agents/chat", json={"question": "policy?", "agent_mode": "knowledge"})
        self.assertEqual(response.status_code, 401)
