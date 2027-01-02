import asyncio
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from app.agents import AgentChatRequest, agent_chat_stream
from core.latency import measure
from core.models.agents import AgentResult


def _events(body: str) -> list[tuple[str, dict]]:
    out = []
    for block in body.split("\n\n"):
        lines = dict(line.split(": ", 1) for line in block.splitlines() if not line.startswith(":"))
        if lines:
            out.append((lines["event"], json.loads(lines["data"])))
    return out


def _stream(runtime, payload=None) -> list[tuple[str, dict]]:
    return _events(_body(runtime, payload))


def _body(runtime, payload=None) -> str:
    async def collect():
        with patch("app.agents._get_runtime", new=AsyncMock(return_value=runtime)), \
                patch("app.agents._record_agent_run"):
            response = await agent_chat_stream(
                payload or AgentChatRequest(question="policy?", agent_mode="knowledge"), Mock(),
                user={"role": "admin", "sub": "test"})
            assert response.headers["content-type"].startswith("text/event-stream")
            return "".join([chunk async for chunk in response.body_iterator])
    return asyncio.run(collect())


class ChatStreamTest(unittest.TestCase):
    def test_clarification_choice_metadata_reaches_the_selected_agent(self):
        selection = {'question': 'How should revenue be calculated?', 'index': 1}
        received = {}

        async def run_mode(request, mode):
            received.update(request.metadata)
            return AgentResult(answer='Selected', agent=mode)

        runtime = Mock()
        runtime.run_mode = run_mode
        payload = AgentChatRequest(question='Dựa trên order_items', agent_mode='knowledge',
                                   metadata={'clarification_choice': selection})
        events = _stream(runtime, payload)

        self.assertEqual(received['clarification_choice'], selection)
        self.assertEqual(events[-1][1]['answer'], 'Selected')

    def test_a_question_that_finds_groq_out_is_asked_again_with_time_for_the_open_weight_model(self):
        from core.agents.runtime import time_scale
        for first in (RuntimeError("limit"), AgentResult(answer="failed", agent="knowledge", metadata={"ok": False})):
            with self.subTest(first=first):
                scales = []

                async def run_mode(request, mode):
                    scales.append(time_scale.get())
                    if len(scales) == 1:
                        if isinstance(first, Exception):
                            raise first
                        return first
                    return AgentResult(answer="from the open-weight model", agent=mode)

                with patch("app.agents.on_backup", side_effect=lambda: bool(scales)):
                    events = _stream(Mock(run_mode=run_mode))
                self.assertEqual(events[-1][1]["answer"], "from the open-weight model")
                self.assertEqual(scales, [1.0, 8.0])

    def test_the_open_weight_model_checks_a_question_that_was_let_through_when_groq_went_out(self):
        asked = []

        async def run_mode(request, mode):
            asked.append(mode)
            raise RuntimeError("limit")

        with patch("app.agents.on_backup", side_effect=lambda: bool(asked)), \
                patch("app.agents.guardrails.check_question", new=AsyncMock(side_effect=[None, "harmful"])):
            events = _stream(Mock(run_mode=run_mode))
        self.assertEqual(events[-1][1]["agent"], "guardrail")
        self.assertEqual(len(asked), 1)

    def test_stages_from_worker_threads_arrive_before_the_verified_answer(self):
        def rerank():
            with measure("reranking"):
                pass

        async def run_mode(request, mode):
            await asyncio.to_thread(rerank)
            with measure("claim_verification"):
                pass
            return AgentResult(answer="Answer [S1]", agent="knowledge")

        runtime = Mock()
        runtime.run_mode = run_mode
        events = _stream(runtime)

        self.assertEqual([(kind, data.get("stage"), data.get("state")) for kind, data in events[:-1]], [
            ("stage", "guardrail", "started"), ("stage", "guardrail", "completed"),
            ("stage", "reranking", "started"), ("stage", "reranking", "completed"),
            ("stage", "claim_verification", "started"), ("stage", "claim_verification", "completed"),
        ])
        kind, result = events[-1]
        self.assertEqual(kind, "result")
        self.assertEqual(result["answer"], "Answer [S1]")
        self.assertIn("latency", result["metadata"])

    def test_a_quiet_step_is_followed_by_a_write_so_a_proxy_passes_its_start_on(self):
        async def run_mode(request, mode):
            with measure("reranking"):
                await asyncio.sleep(0.8)
            return AgentResult(answer="ok", agent=mode)

        body = _body(Mock(run_mode=run_mode))
        started, completed = (body.index(json.dumps({"stage": "reranking", "state": state})) for state in ("started", "completed"))
        self.assertIn(": still working", body[started:completed])

    def test_failure_is_sent_as_an_error_event_without_an_answer(self):
        runtime = Mock()
        runtime.run_mode = AsyncMock(side_effect=RuntimeError("boom"))
        events = _stream(runtime)

        self.assertEqual([event for event in events if event[0] != "stage"], [("error", {"status": 503, "detail": "The agent service is unavailable"})])


if __name__ == "__main__":
    unittest.main()
