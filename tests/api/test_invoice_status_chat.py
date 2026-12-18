from app import agents
from core.agents import invoice_status
from core.database import invoice_repository


def test_only_status_count_questions_are_intercepted():
    assert invoice_status.requested_status("hiện tại có bao nhiêu hóa đơn cần duyệt")[0] == "review_required"
    assert invoice_status.requested_status("How many invoices were rejected?")[0] == "rejected"
    assert invoice_status.requested_status("số hóa đơn có trong kho hiện tại") is None
    assert invoice_status.requested_status("quy định duyệt hóa đơn cần chứng từ gì") is None


def test_pending_count_is_scoped_to_own_uploads_unless_admin(monkeypatch):
    seen = []

    class Repository:
        def count_by_status(self, status, username, include_all=False):
            seen.append((status, username, include_all))
            return 4

        def close(self):
            pass

    monkeypatch.setattr(invoice_repository, "InvoiceRepository", Repository)
    user = {"sub": "analyst", "role": "finance_analyst", "permissions": {"view_analytics"}}
    result = agents._invoice_status_result(user, "có bao nhiêu hóa đơn chờ duyệt")
    assert result.answer == "Hiện có 4 hóa đơn đang chờ duyệt."
    assert seen == [("review_required", "analyst", False)]
    assert agents._invoice_status_result({**user, "permissions": set()}, "có bao nhiêu hóa đơn chờ duyệt") is None
