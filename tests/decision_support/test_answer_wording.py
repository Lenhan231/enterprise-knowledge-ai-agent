"""SQL answers name things as a reader would: no column names, empty clock times or bare long numbers."""

from datetime import date, datetime, timezone
from decimal import Decimal

from core.agents.decision_support.response import (
    _markdown_sql_findings, _scalar_sql_finding, _supported_numbers, _synthesis_context, _unverified_metric_sql_finding,
)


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
