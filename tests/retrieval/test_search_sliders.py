import asyncio
from types import SimpleNamespace

from core.agents.knowledge.agent import KnowledgeAgent
from core.models.agents import AgentRequest, VerifiedIdentity


def test_sliders_reach_the_search_and_bad_values_are_ignored():
    seen = []

    def generate_answer(question, **options):
        seen.append(options)
        return SimpleNamespace(source_ids=[], contexts=[], insufficient_context=True, verification=None,
                               answer="none", withheld_draft=None, prompt_sha256=None)

    agent = KnowledgeAgent.__new__(KnowledgeAgent)
    agent.rag = SimpleNamespace(generate_answer=generate_answer)
    identity = VerifiedIdentity(subject="u", permissions=frozenset({"documents:read"}),
                                document_roles=frozenset({"employee"}))
    for metadata in ({"answer_top": 3, "rerank_top": 10}, {"answer_top": 999, "rerank_top": "x"}):
        asyncio.run(agent.run(AgentRequest(question="q", identity=identity, metadata=metadata)))
    assert (seen[0]["limit"], seen[0]["candidates"]) == (3, 10)
    assert "limit" not in seen[1] and "candidates" not in seen[1]
