"""Plain count questions are answered, not sent back for a choice the user never needed to make."""

import asyncio
import json
from datetime import date
from unittest.mock import AsyncMock, Mock, patch

import pytest

from core.agents.sql.agent import SQLAnalyticsAgent
from core.agents.sql.compiler_dispatch import CompilerKind, match_fixed_query, without_chart_words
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


AUGUST = {"mode": "range", "ranges": [{"start": "2026-08-01", "end_exclusive": "2026-09-01"}]}


@pytest.mark.parametrize("question, grain", [
    ("giá vốn tháng 8 năm 2026", None), ("cogs in August 2026", None),
    ("giá vốn theo tháng năm 2026", "month"), ("giá vốn từng ngày trong tháng 8 năm 2026", "month"),
])
def test_a_named_month_is_a_period_unless_grouping_is_asked_for(question, grain):
    result, _ = interpret(question, metrics=["cogs"], time_scope=AUGUST, time_grain="month")
    assert result.time_grain == grain


@pytest.mark.parametrize("question", [
    "doanh thu tháng 8 năm 2026", "tổng doanh thu tháng 8/2026 là bao nhiêu", "doanh thu trong tháng 08 2026",
])
def test_revenue_of_one_named_month_is_compiled(question):
    match = match_fixed_query(question, today=date(2027, 1, 1))
    assert match.compiler == CompilerKind.EXPLICIT_MONTH_REVENUE
    assert match.parameters == (date(2026, 8, 1), date(2026, 9, 1))


@pytest.mark.parametrize("question", [
    "doanh thu từng ngày trong tháng 8 năm 2026", "doanh thu tháng 8 và tháng 9 năm 2026",
    "doanh thu theo danh mục tháng 8 năm 2026", "so sánh doanh thu tháng 8 năm 2026 tháng trước",
])
def test_other_month_requests_are_not_reduced_to_one_total(question):
    assert match_fixed_query(question, today=date(2027, 1, 1)).compiler != CompilerKind.EXPLICIT_MONTH_REVENUE


@pytest.mark.parametrize("fields, expected", [
    ({"attempted_sql": "SELECT 1", "query_status": "rejected"}, "đã bị chặn trước khi chạy"),
    ({"query_status": "error"}, "Database chưa hoàn tất"),
    ({"metadata": {"metric_error_code": "requested_period_unavailable", "latest_available_snapshot": "2026-11-13"}},
     "ngày 13/11/2026"),
])
def test_a_vietnamese_question_fails_in_vietnamese(fields, expected):
    def failed():
        return {"ok": False, "answer": "I couldn't run it: reason", **fields, "metadata": dict(fields.get("metadata", {}))}
    result = SQLAnalyticsAgent._error_in_vietnamese(failed(), "so sánh doanh thu")
    assert expected in result["answer"]
    assert result["metadata"]["error_detail"] == "I couldn't run it: reason"
    assert SQLAnalyticsAgent._error_in_vietnamese(failed(), "compare revenue")["answer"] == "I couldn't run it: reason"


@pytest.mark.parametrize("question, metric, months", [
    ("so sánh doanh thu tháng 8 và tháng 9 năm 2026", "revenue", (8, 9)),
    ("So sánh số đơn hàng tháng 10/2026 với tháng 6/2026?", "order_count", (6, 10)),
    ("so sánh lợi nhuận gộp tháng 12 năm 2025 và tháng 1 năm 2026", "gross_profit", (12, 1)),
])
def test_two_named_months_are_compiled(question, metric, months):
    match = match_fixed_query(question)
    assert match.compiler == CompilerKind.TWO_MONTHS and match.metric_names == {metric}
    assert (match.parameters[0].month, match.parameters[2].month) == months
    assert match.parameters[1].month == match.parameters[0].month % 12 + 1


@pytest.mark.parametrize("question", [
    "so sánh doanh thu theo danh mục tháng 8 và tháng 9 năm 2026", "so sánh doanh thu tháng 8 và tháng 8 năm 2026",
    "so sánh doanh thu tháng 8 và tháng 9", "so sánh doanh thu tháng 7, tháng 8 và tháng 9 năm 2026",
    "so sánh đơn hàng đã hủy tháng 8 và tháng 9 năm 2026",
])
def test_other_comparisons_are_left_to_the_model(question):
    assert match_fixed_query(question).compiler != CompilerKind.TWO_MONTHS


@pytest.mark.parametrize("question, metric", [
    ("doanh thu theo tháng năm 2026", "revenue"), ("Cho tôi xem giá vốn từng tháng trong năm 2026?", "cogs"),
    ("lợi nhuận gộp theo từng tháng 2026", "gross_profit"), ("số đơn hàng mỗi tháng năm 2026", "order_count"),
])
def test_each_month_of_a_named_year_is_compiled(question, metric):
    match = match_fixed_query(question)
    assert match.compiler == CompilerKind.MONTHS_OF_YEAR and match.metric_names == {metric}
    assert match.parameters == (date(2026, 1, 1), date(2027, 1, 1))


@pytest.mark.parametrize("question", [
    "doanh thu theo tháng", "doanh thu theo tháng và danh mục năm 2026", "doanh thu theo tháng năm 2025 và 2026",
    "doanh thu tháng cao nhất năm 2026", "đơn hàng bị hủy theo tháng năm 2026",
])
def test_other_monthly_requests_are_left_to_the_model(question):
    assert match_fixed_query(question).compiler != CompilerKind.MONTHS_OF_YEAR


@pytest.mark.parametrize("question, rest", [
    ("Vẽ biểu đồ doanh thu theo tháng năm 2026", "doanh thu theo tháng năm 2026"),
    ("Doanh thu theo tháng năm 2026, dạng biểu đồ đường.", "Doanh thu theo tháng năm 2026"),
    ("doanh thu tháng 5/2026", "doanh thu tháng 5/2026"),
])
def test_chart_words_are_separated_from_the_data_request(question, rest):
    assert without_chart_words(question) == rest
