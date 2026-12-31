"""Hybrid search an administrator switches on: BM25 beside the embedding, joined by rank, then the usual steps."""
import asyncio
import json
import threading
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from core.agents.knowledge.agent import KnowledgeAgent
from core.agents.knowledge.rag_service import RAGService, _format_contexts
from core.database import search_settings
from core.database.document_chunks_repository import DocumentChunkRepository
from core.models.agents import AgentRequest, VerifiedIdentity
from core.retrieval.methods.hybrid import fused_pool
from core.retrieval.retrieval import RetrievalRequest, RetrievedChunk
from core.retrieval.retrieval_service import RetrievalService

SIMILARITY = {"a": 0.9, "b": 0.8, "c": 0.7, "d": 0.2}


def chunk(name):
    return RetrievedChunk(document_name=name + ".pdf", chunk_index=0, content=name,
                          metadata={"document_id": name}, retrieval_score=SIMILARITY[name])


class Repo:
    def __init__(self, dense="abc", bm25="cd"):
        self.lists, self.calls, self.lock = {"dense": dense, "bm25": bm25}, [], threading.Lock()

    def similarity_search(self, vector, limit, **options):
        with self.lock:
            self.calls.append((vector, limit, options))
        return [chunk(name) for name in self.lists[options["method"]]]


class Embedder:
    model_name = "m"

    def embed_query(self, text):
        return [0.5]


class Reranker:
    """Keeps the order it is given, so a test sees the first stage."""
    def rerank(self, query, chunks, top_k, maxp=False, **_):
        self.seen = [c.document_id for c in chunks]
        return [c.model_copy(update={"retrieval_score": -float(i)}) for i, c in enumerate(chunks)], {"reranker_model": "r"}


def retrieve(repo, reranker=None, top_k=4, **options):
    service = RetrievalService(repository=repo, embedding_service=Embedder(), reranker=reranker or Reranker())
    return service.retrieve(RetrievalRequest(query="nghỉ phép", top_k=top_k), **options)


def ids(response):
    return [row.document_id for row in response.results]


class HybridSearchTest(unittest.TestCase):
    def order(self, share, **lists):
        return [c.document_id for c in fused_pool(Repo(**lists), [0.5], 100, share, query="q")]

    def test_order_is_reciprocal_rank_fusion_worked_out_by_hand(self):
        # 50/50. c: .5/63 + .5/61 = .01613; a: .5/61 = .00820; b and d: .5/62 = .00806, a tie that the chunk id breaks.
        self.assertEqual(self.order(50), ["c", "a", "b", "d"])
        # BM25 25%. c: .75/63 + .25/61 = .01600; a: .75/61 = .01230; b: .75/62 = .01210; d: .25/62 = .00403.
        self.assertEqual(self.order(25), ["c", "a", "b", "d"])
        # The weight alone decides these two: a leads the embedding list, d leads the BM25 list.
        self.assertEqual(self.order(25, dense="ab", bm25="dc"), ["a", "b", "d", "c"])
        self.assertEqual(self.order(75, dense="ab", bm25="dc"), ["d", "c", "a", "b"])

    def test_nothing_from_bm25_leaves_the_embedding_order(self):
        self.assertEqual(self.order(50, bm25=""), ["a", "b", "c"])
        self.assertEqual(self.order(50, dense="", bm25=""), [])

    def test_off_makes_the_one_search_of_today(self):
        for method, limit in (("dense_rerank", 100), ("dense", 4)):
            with self.subTest(method=method):
                repo = Repo()
                response = retrieve(repo, method=method, roles=["employee"])
                self.assertEqual(repo.calls, [([0.5], limit, {
                    "query": "nghỉ phép", "method": "dense", "company": None, "roles": ["employee"]})])
                self.assertEqual(ids(response), ["a", "b", "c"])
                self.assertNotIn("bm25_share", response.retrieval_details)

    def test_both_searches_get_the_same_question_and_access_filters(self):
        repo = Repo()
        scope = {"company": "Demo", "roles": ["employee"], "document_ids": ["a", "c"], "metadata_filter": {"k": "v"}}
        retrieve(repo, bm25_share=50, **scope)
        calls = {options.pop("method"): (vector, limit, options) for vector, limit, options in repo.calls}
        self.assertEqual(calls["bm25"][2].pop("similarity_scores"), True)
        self.assertEqual(calls["bm25"], calls["dense"])
        self.assertEqual(calls["dense"], ([0.5], 100, {"query": "nghỉ phép", **scope}))

    def test_reranker_reads_the_joined_list_cut_to_the_candidates(self):
        reranker = Reranker()
        response = retrieve(Repo(), reranker, top_k=2, bm25_share=50, candidates=3)
        self.assertEqual(reranker.seen, ["c", "a", "b"])
        self.assertEqual(ids(response), ["c", "a"])
        self.assertEqual(response.retrieval_details["bm25_share"], 50)

    def test_without_the_reranker_the_joined_list_is_cut_and_keeps_similarities(self):
        response = retrieve(Repo(), top_k=2, method="dense", bm25_share=50)
        self.assertEqual([(row.document_id, row.score) for row in response.results], [("c", 0.7), ("a", 0.9)])

    def test_prompt_and_trial_show_the_similarity_not_the_fusion_score(self):
        rag = RAGService(RetrievalService(repository=Repo(), embedding_service=Embedder()), SimpleNamespace())
        contexts = rag.retrieve_contexts("nghỉ phép", limit=4, retrieval_method="dense", bm25_share=50)
        self.assertIn("Độ tương đồng: 0.7000", _format_contexts(contexts))
        self.assertIn("Độ tương đồng: 0.2000", _format_contexts(contexts))  # found by BM25 only
        trace = retrieve(Repo(), bm25_share=30, trace=True).retrieval_details["trace"]
        self.assertEqual(trace["bm25_share"], 30)
        self.assertEqual({p["document_id"]: p["similarity"] for p in trace["passages"]}, SIMILARITY)

    def test_a_weight_that_cannot_be_used_is_refused(self):
        for options in ({"bm25_share": 0}, {"bm25_share": 100}, {"bm25_share": 50, "method": "translated_hybrid"}):
            with self.subTest(options), self.assertRaises(ValueError):
                retrieve(Repo(), **options)

    def test_bm25_sql_changes_only_its_score_and_keeps_the_access_filter(self):
        cursor = MagicMock()
        cursor.fetchall.return_value = []
        repository = DocumentChunkRepository.__new__(DocumentChunkRepository)
        repository.conn = MagicMock()
        repository.conn.cursor.return_value.__enter__.return_value = cursor
        statements = []
        for similar in (False, True):
            repository.similarity_search([0.1], 100, query="nghỉ phép", method="bm25", company="Demo",
                                         roles=["employee"], document_ids=["a"], similarity_scores=similar)
            sql, parameters = cursor.execute.call_args.args
            statements.append((" ".join(sql.split()), parameters))
        (plain, plain_values), (scored, scored_values) = statements
        self.assertIn("b.bm25_score AS retrieval_score", plain)
        self.assertIn("e.similarity_score AS retrieval_score", scored)
        self.assertEqual(plain.split("FROM document_chunks AS c")[1].replace("b.bm25_score AS", "e.similarity_score AS"),
                         scored.split("FROM document_chunks AS c")[1])
        self.assertIn("d.allowed_roles && %s::text[]", scored)
        self.assertEqual(scored_values[2:], plain_values)


class HybridSettingTest(unittest.TestCase):
    def ask(self, metadata=None, **changes):
        seen = {}

        def generate_answer(question, **options):
            seen.update(options)
            contexts = [{"source_id": "S1", "document_name": "a", "chunk_index": 0, "content": "x", "metadata": {},
                         "similarity_score": 0.7, "retrieval_details": {"bm25_share": options.get("bm25_share")}}]
            return SimpleNamespace(source_ids=[], contexts=contexts, insufficient_context=True, verification=None,
                                   answer="none", withheld_draft=None, prompt_sha256=None)

        agent = KnowledgeAgent.__new__(KnowledgeAgent)
        agent.rag = SimpleNamespace(generate_answer=generate_answer)
        identity = VerifiedIdentity(subject="u", permissions=frozenset({"documents:read"}),
                                    document_roles=frozenset({"employee"}))
        with patch.object(search_settings, "load", return_value={**search_settings.defaults(), **changes}):
            result = asyncio.run(agent.run(AgentRequest(question="q", identity=identity, metadata=metadata or {})))
        return seen, result.metadata["search"]

    def test_the_saved_switch_and_weight_reach_the_search_and_are_recorded(self):
        seen, recorded = self.ask(hybrid=True, bm25_share=30)
        self.assertEqual((seen["retrieval_method"], seen["bm25_share"]), ("dense_rerank", 30))
        self.assertEqual((recorded["hybrid"], recorded["bm25_share"]), (True, 30))
        seen, _ = self.ask(hybrid=True, bm25_share=30, rerank_top=0, direct_top=8)
        self.assertEqual((seen["retrieval_method"], seen["limit"], seen["bm25_share"]), ("dense", 8, 30))
        seen, _ = self.ask(metadata={"retrieval_method": "bm25"}, hybrid=True)
        self.assertNotIn("bm25_share", seen)

    def test_off_sends_and_records_nothing_new(self):
        seen, recorded = self.ask(hybrid=False, bm25_share=30)
        self.assertNotIn("bm25_share", seen)
        self.assertEqual(set(recorded), {"lexical_queries", "candidate_count", "passages_to_model", "reranker_model",
                                         "context_radius"})

    def test_every_search_of_a_split_question_is_hybrid(self):
        repo = Repo()
        llm = SimpleNamespace(model_name="m", generate=lambda prompt, **_: json.dumps({"questions": ["một", "hai"]})
                              if '"questions"' in prompt else "Không đủ dữ liệu.")
        rag = RAGService(RetrievalService(repository=repo, embedding_service=Embedder(), reranker=Reranker()), llm)
        with patch.object(search_settings, "_saved", return_value={}):
            rag.generate_answer("một và hai?", decompose=True, bm25_share=50)
        self.assertEqual(sorted((o["query"], o["method"]) for _, _, o in repo.calls),
                         [("hai", "bm25"), ("hai", "dense"), ("một", "bm25"), ("một", "dense")])

    def test_settings_saved_before_the_switch_existed_still_load(self):
        old = {"chunk_size": 512, "chunk_overlap": 256, "embedding_top": 10, "rerank_top": 3, "direct_top": 5}
        with patch.object(search_settings, "_saved", return_value=old):
            self.assertEqual(search_settings.load(), {**old, "hybrid": False, "bm25_share": 50})

    def test_only_a_real_switch_and_a_weight_from_10_to_90_are_accepted(self):
        values = search_settings.defaults()
        for good in ({"hybrid": True, "bm25_share": 10}, {"bm25_share": 90}):
            self.assertEqual(search_settings.validate({**values, **good}), {**values, **good})
        for bad in ({"hybrid": 1}, {"hybrid": "true"}, {"hybrid": None}, {"bm25_share": 9}, {"bm25_share": 91},
                    {"bm25_share": 50.0}, {"bm25_share": True}):
            with self.subTest(bad), self.assertRaises(ValueError):
                search_settings.validate({**values, **bad})

    def test_the_settings_api_saves_both_and_keeps_them_for_a_page_that_does_not_know_them(self):
        from fastapi.testclient import TestClient
        from app import main

        saved = {}
        main.app.dependency_overrides[main._require_admin] = lambda: {"username": "admin", "role": "admin"}
        self.addCleanup(main.app.dependency_overrides.clear)
        with patch.object(search_settings, "_saved", return_value=saved), \
                patch.object(search_settings, "_merge", side_effect=saved.update):
            client = TestClient(main.app)
            values = client.get("/api/admin/search-settings").json()["values"]
            self.assertEqual((values["hybrid"], values["bm25_share"]), (False, 50))
            put = client.put("/api/admin/search-settings", json={**values, "hybrid": True, "bm25_share": 25})
            self.assertEqual(put.status_code, 200, put.text)
            old_page = {name: value for name, value in values.items() if name not in ("hybrid", "bm25_share")}
            self.assertEqual(client.put("/api/admin/search-settings", json={**old_page, "rerank_top": 3}).status_code, 200)
            self.assertEqual((saved["hybrid"], saved["bm25_share"], saved["rerank_top"]), (True, 25, 3))
            self.assertEqual(client.put("/api/admin/search-settings", json={**values, "bm25_share": 95}).status_code, 422)
