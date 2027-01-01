"""Plain count questions are answered, not sent back for a choice the user never needed to make."""

import asyncio
import json
from unittest.mock import AsyncMock, Mock, patch

import pytest

from core.agents.sql.intent_resolution import interpret_query_intent
from core.agents.sql.query_intent import PendingClarification, QueryIntent
from core.agents.sql.text_to_sql import APPROVED_COLUMNS


def interpret(question, options='{"allowed_choices":[]}', **fields):
    intent = {"original_question": question, "operation": "aggregate", "metrics": [],
              "time_scope": {"mode": "all", "ranges": []}, **fields}
    reply = {"intent": intent}
    if intent.get("unresolved_slots"):
        reply["clarification_question"] = "Which one?"
    generate = AsyncMock(side_effect=[json.dumps(reply), options])
    with patch("core.agents.sql.intent_resolution.generate", new=generate):
        return asyncio.run(interpret_query_intent(question, Mock(), APPROVED_COLUMNS)), generate


@pytest.mark.parametrize("question", ["có bao nhiêu sản phẩm trong kho", "có bao nhiêu sản phẩm"])
def test_a_stock_question_without_a_time_reads_the_latest_snapshot(question):
    result, generate = interpret(question, metrics=["observed_product_count"])
    assert isinstance(result, QueryIntent)
    assert result.time_scope.mode == "latest"
    assert generate.await_count == 1


@pytest.mark.parametrize("question", [
    "lịch sử số sản phẩm trong kho", "số sản phẩm trong kho gần đây", "số sản phẩm trong kho tháng 3",
    "product count in stock over time",
])
def test_a_stock_question_that_hints_at_a_time_is_still_asked_about(question):
    result, _ = interpret(question, metrics=["observed_product_count"])
    assert isinstance(result, PendingClarification)
    assert result.unresolved_slots == ["time_scope"]


def test_other_metrics_keep_their_whole_period():
    result, _ = interpret("tổng doanh thu", metrics=["revenue"])
    assert result.time_scope.mode == "all"


def test_a_spelled_out_count_runs_without_asking_which_metric():
    result, generate = interpret("có bao nhiêu khách hàng", unverified_metric_request="count distinct customer_id",
                                 unresolved_slots=["metric"])
    assert isinstance(result, QueryIntent)
    assert result.unresolved_slots == []
    assert result.unverified_metric_request == "count distinct customer_id"
    assert generate.await_count == 1


def test_an_unclear_metric_is_still_asked_about():
    result, _ = interpret("hiệu quả thế nào", unresolved_slots=["metric"])
    assert isinstance(result, PendingClarification)
