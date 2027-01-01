import asyncio
import json
import os
import time

from core.database import search_settings
from core.llm import usage_log
from core.retrieval import retrieval_log
from core.agents.base import BaseAgent
from core.models.agents import (
    AgentRequest,
    AgentResult,
    Evidence,
)
from core.agents.knowledge.rag_service import CONVERSATION_CONTEXT, CURRENT_QUESTION, RAGService
from core.agents.decision_support.execution import authorize
from core.agents.runtime import deadline, remaining, run_sync


class KnowledgeAgent(BaseAgent):
    def __init__(
        self,
        rag_service: RAGService | None = None,
    ):
        self.rag = rag_service or RAGService()

    async def retrieve(self, request: AgentRequest) -> list[Evidence]:
        """Raw, role-scoped evidence for reports; no answer-model filtering."""
        identity = request.identity
        if identity is None or "documents:read" not in identity.permissions or not identity.document_roles:
            raise PermissionError("Verified document scope is required")
        options = {}
        if request.metadata.get('_policy_source_titles'):
            from core.database.document_repository import DocumentRepository
            def policy_ids():
                repository = DocumentRepository()
                try:
                    return repository.accessible_document_ids_by_title(request.metadata['_policy_source_titles'], sorted(identity.document_roles))
                finally:
                    repository.close()
            identifiers = await run_sync(policy_ids, _timeout=10)
            if not identifiers:
                return []
            options['document_ids'] = identifiers
        contexts = await run_sync(
            self.rag.retrieve_contexts, request.question, limit=15 if options else 5,
            roles=sorted(identity.document_roles),
            retrieval_method=request.metadata.get("retrieval_method", "dense_rerank"),
            **options,
        )
        return [Evidence(source_type="document", source=item["document_name"],
                         content=item["content"], metadata={**item["metadata"],
                         "chunk_id": item.get("chunk_id"), "chunk_index": item["chunk_index"]})
                for item in contexts if not options or item.get('metadata', {}).get('document_id') in options['document_ids']]

    async def retrieve_metric_definition(self, request: AgentRequest, metric_name: str) -> list[dict]:
        """Retrieve role-scoped metric guidance without turning retrieved text into approval."""
        authorize(request, 'knowledge')
        query = ('business metric definition, formula, grain, source tables, required filters and time semantics: '
                 + metric_name)
        return await run_sync(
            self.rag.retrieve_contexts, query, limit=5,
            roles=sorted(request.identity.document_roles),
            retrieval_method=request.metadata.get("retrieval_method", "dense_rerank"),
            _timeout=15,
        )

    async def run(
        self,
        request: AgentRequest,
    ) -> AgentResult:
        authorize(request, 'knowledge')
        session = (request.identity.subject, request.conversation_id) if request.conversation_id else None
        cap = await run_sync(search_settings.session_token_limit, _timeout=10)
        if session and cap and usage_log.session_tokens(session) >= cap:
            return AgentResult(
                answer=f"Phiên chat này đã dùng hết giới hạn {cap:,} token. Bấm \"New chat\" để bắt đầu phiên mới.",
                agent="knowledge", evidence=[], metadata={"ok": True, "session_limit_reached": True},
            )
        usage_log.session.set(session)
        multiquery = os.getenv("KNOWLEDGE_MULTIQUERY_ENABLED", "0") == "1"
        timeout = await run_sync(search_settings.answer_seconds, 90.0 if multiquery else 60.0, _timeout=10)
        token = deadline.set(time.monotonic() + remaining(timeout))
        question = request.question
        conversation_context = request.metadata.get('_conversation_context')
        if isinstance(conversation_context, list) and conversation_context:
            # Labelled: from a plain list the model often took the document of the older turn.
            turns = dict(zip(("latest_turn", "older_turn", "oldest_turn"), reversed(conversation_context)))
            if summary := request.metadata.get("_conversation_summary"):
                turns["summary_of_earlier_turns"] = summary
            question = (
                CURRENT_QUESTION + request.question + CONVERSATION_CONTEXT
                + json.dumps(turns, ensure_ascii=False, default=str)
            )
        # System-wide search depth set by an administrator; a question cannot override it.
        saved, standard = await run_sync(search_settings.load, _timeout=10), search_settings.defaults()
        depth = {option: saved[name] for option, name in (("limit", "rerank_top"), ("candidates", "embedding_top"))
                 if saved[name] != standard[name]}
        method = request.metadata.get("retrieval_method", "dense_rerank")
        if saved["rerank_top"] == 0:  # no reranking: the answer model reads the best dense hits
            method, depth = "dense", {"limit": saved["direct_top"]}
        elif search_settings.reranker() == "aiteamrr":
            depth["candidates"] = saved["embedding_top"]  # asking for a number lets this slow model read more than 3
        if saved["hybrid"] and (method == "dense_rerank" or saved["rerank_top"] == 0):
            depth["bm25_share"] = saved["bm25_share"]
        trace = (request.metadata.get("trace") is True and request.identity is not None
                 and "agents:diagnostics" in request.identity.permissions)
        retrieval_log.start_question(trace)
        try:
            result = await run_sync(
                self.rag.generate_answer,
                question,
                decompose=multiquery,
                verify_claims=os.getenv("KNOWLEDGE_CLAIM_VERIFICATION_ENABLED", "0") == "1",
                _timeout=timeout,
                **depth,
                roles=sorted(request.identity.document_roles) if request.identity and request.identity.document_roles else None,
                retrieval_method=method,
            )
            retrieval_log.record_reply(shown=result.answer)
        except Exception as error:
            retrieval_log.record_reply(error=type(error).__name__)
            raise
        finally:
            deadline.reset(token)
        cited = set(result.source_ids)

        evidence = [
            Evidence(
                citation_id=context["source_id"],
                source_type="document",
                source=context["document_name"],
                content=context["content"],
                metadata={
                    **context["metadata"],
                    "chunk_index": context["chunk_index"],
                    "similarity_score": (
                        context["similarity_score"]
                    ),
                    "retrieval_method": context.get("retrieval_method", "dense_rerank"),
                    "retrieval_details": context.get("retrieval_details", {}),
                },
            )
            for context in result.contexts
            if context["source_id"] in cited
        ]

        metadata = {"ok": not result.insufficient_context, "insufficient_context": result.insufficient_context}
        if searched := getattr(result, "searched_question", None):
            metadata["searched_question"] = searched
        if usage := getattr(result, "context_usage", None):
            metadata["context_usage"] = {**usage, "session_tokens": usage_log.session_tokens(session) if session else 0,
                                         "session_limit": cap}
        if trace:
            metadata["trace"] = retrieval_log.traces()
            metadata["model_step"] = retrieval_log.model_step()
        if result.contexts:
            # For the UI's run details; kept even when nothing is cited (e.g. a withheld answer).
            details = result.contexts[0].get("retrieval_details") or {}
            metadata["search"] = {
                "lexical_queries": details.get("lexical_queries"),
                "candidate_count": details.get("reranker_candidate_count"),
                "passages_to_model": len(result.contexts),
                "reranker_model": details.get("reranker_model"),
                "context_radius": details.get("context_radius", 0),
                **({"hybrid": True, "bm25_share": details["bm25_share"]} if details.get("bm25_share") else {}),
            }
            # Every passage the answer model saw (already role-filtered), for the UI's retrieved-chunks list.
            metadata["retrieved"] = [
                {"source_id": context["source_id"], "document": context["document_name"],
                 "chunk_index": context["chunk_index"], "page_number": (context.get("metadata") or {}).get("page_number"),
                 "score": context.get("similarity_score"), "used": context["source_id"] in cited,
                 "content": context["content"]}
                for context in result.contexts
            ]
        if result.verification is not None:
            metadata["claim_verification"] = result.verification.model_dump()
            metadata["ok"] = metadata["ok"] and (result.verification.status == "supported"
                                                 or result.verification.audit_failed)
        identity = request.identity
        if result.withheld_draft and identity and "agents:diagnostics" in identity.permissions:
            metadata["withheld_draft"] = result.withheld_draft
        if result.contexts and not evidence:
            # Not covered or withheld: name the closest documents (already role-scoped) so the user has a next step.
            nearest = {(c["document_name"], (c.get("metadata") or {}).get("section_title")): None for c in result.contexts}
            metadata["nearest_documents"] = [{"document": d, "section": s} for d, s in list(nearest)[:3]]

        return AgentResult(
            answer=result.answer,
            agent="knowledge",
            evidence=evidence,
            metadata=metadata,
        )

    async def close(self) -> None:
        await asyncio.to_thread(self.rag.close)
