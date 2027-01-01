"""SQL answers name things as a reader would: no column names, empty clock times or bare long numbers."""

import asyncio
import json
from datetime import date, datetime, timezone
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from core.agents.decision_support.response import (
    _markdown_sql_findings, _months_of_year_sql_finding, _two_month_sql_finding, _scalar_sql_finding, _supported_numbers, _synthesis_context, _unverified_metric_sql_finding,
    assemble_response,
)
from core.agents.decision_support.execution import TaskOutcome
from core.models.agent_plan import AgentPlan, AgentTask
from core.models.agents import AgentRequest, AgentResult, Evidence, VerifiedIdentity


def item(*rows, **fields):
    return {"data": {"rows": list(rows)}, "evidence": [{"citation_id": "S1"}], **fields}


def test_a_stock_count_names_the_snapshot_day():
    row = item({"snapshot_date": date(2026, 11, 13), "observed_product_count": 97})
    assert _scalar_sql_finding(row, "có bao nhiêu sản phẩm trong kho") == (
        "Số sản phẩm trong kho (ngày 13/11/2026): 97 [S1].")
    assert _scalar_sql_finding(row, "how many products") == (
        "Products in the stock records (as of 2026-11-13): 97 [S1].")


def test_an_unverified_count_is_a_sentence_and_still_says_so():
    row = item({"total_customers": 2398}, metric_validation={"status": "unverified"})
    answer = _unverified_metric_sql_finding(row, "có bao nhiêu khách hàng")
    assert answer.startswith("Số khách hàng: 2,398 [S1].")
    assert "chưa phải chỉ số đã được duyệt" in answer


def test_rows_lose_empty_clock_times_and_keep_their_values():
    rows = [{"month": datetime(2026, 1, 1, tzinfo=timezone.utc), "revenue": Decimal("1686596.81")}]
    table = _markdown_sql_findings(rows, vietnamese=True)
    assert "| Tháng | Doanh thu |" in table and "| 01/2026 | 1,686,596.81 |" in table
    _, prompt = _synthesis_context([item(*rows)], vietnamese=True)
    assert "01/2026" in prompt and "00:00:00" not in prompt
    assert rows[0]["revenue"] == Decimal("1686596.81")  # the returned data is untouched


def test_reformatted_days_still_pass_the_number_check():
    source = [item({"date": date(2026, 8, 31), "revenue": Decimal("196351.50")})]
    assert _supported_numbers("31/08/2026: 196,351.50 [S1]", source, "")
    assert not _supported_numbers("30/08/2026: 196,351.50 [S1]", source, "")


def test_identifiers_are_not_given_separators():
    assert "| 123456 |" in _markdown_sql_findings([{"order_id": 123456}])


def _answer(row_count, question="doanh thu từng ngày trong tháng 8 năm 2026", reply=None, rows=None):
    rows = rows or [{"date": date(2026, 8, day), "revenue": Decimal(day)} for day in range(1, row_count + 1)]
    task = AgentTask(id="s", agent="sql", question=question)
    result = AgentResult(
        answer="Query completed.", agent="analytics", metadata={"ok": True},
        evidence=[Evidence(citation_id="S1", source_type="database", source="commerce.sales")],
        data={"rows": rows, "query_status": "executed"})
    execution = SimpleNamespace(outcomes={"s": TaskOutcome(task, "complete", result)}, trace=[], invocations=1)
    generate = AsyncMock(return_value=json.dumps({"answer": reply, "used_tasks": ["s"]})) if reply else AsyncMock(
        side_effect=TimeoutError)
    with patch("core.agents.decision_support.response.generate", new=generate):
        return asyncio.run(assemble_response(
            AgentRequest(question=question, identity=VerifiedIdentity(subject="t", permissions={"analytics:read"})),
            AgentPlan(objective=question, tasks=[task]), execution, object())).answer


def test_an_answer_written_from_part_of_the_rows_says_so():
    assert "chỉ dựa trên 20/31 dòng đầu" in _answer(31, reply="01/08/2026: 1 [S1]")
    assert "first 20/31 rows" in _answer(31, "daily revenue in August 2026", "2026-08-01: 1 [S1]")
    assert "chỉ dựa trên 10/31 dòng đầu" in _answer(31)  # the table shown when the model fails


def test_a_complete_answer_has_no_such_note():
    assert "dòng đầu" not in _answer(20, reply="01/08/2026: 1 [S1]")
    assert "dòng đầu" not in _answer(8)


def test_two_months_are_compared_with_a_computed_difference():
    rows = item({"month": datetime(2026, 9, 1, tzinfo=timezone.utc), "revenue": Decimal("2090232.15")},
                {"month": datetime(2026, 8, 1, tzinfo=timezone.utc), "revenue": Decimal("1832695.76")})
    assert _two_month_sql_finding(rows, "so sánh doanh thu tháng 8 và tháng 9 năm 2026") == (
        "Doanh thu tháng 8 năm 2026: 1,832,695.76; tháng 9 năm 2026: 2,090,232.15. "
        "Tháng 9 tăng 257,536.39 (14.1%) so với tháng 8 [S1].")
    assert _two_month_sql_finding(rows, "doanh thu theo tháng") is None


def test_each_month_of_a_year_is_listed_in_vietnamese_without_the_model():
    rows = item({"month": date(2026, 2, 1), "gross_profit": Decimal("153551.58")},
                {"month": date(2026, 1, 1), "gross_profit": Decimal("326984.86")})
    assert _months_of_year_sql_finding(rows, "lợi nhuận gộp theo tháng năm 2026") == (
        "Lợi nhuận gộp theo tháng năm 2026 [S1]:\n\n- 01/2026: 326,984.86\n- 02/2026: 153,551.58")
    for question in ("tháng nào lợi nhuận gộp cao nhất năm 2026", "doanh thu theo tháng năm 2026",
                     "lợi nhuận gộp theo tháng năm 2025"):
        assert _months_of_year_sql_finding(rows, question) is None


def test_a_full_monthly_list_does_not_claim_to_be_cut():
    rows = [{"month": date(2026, month, 1), "revenue": Decimal(f"{month}000.50")} for month in range(1, 12)]
    answer = _answer(11, "doanh thu theo tháng năm 2026", rows=rows)
    assert "- 01/2026: 1,000.50" in answer and "- 11/2026: 11,000.50" in answer
    assert "dòng đầu" not in answer
