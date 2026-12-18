"""Count invoices by review status. SQL chat only sees approved invoices, so pending ones are answered here."""

import re

_INVOICE = re.compile(r"h[oó]a\s+đơn|hoá\s+đơn|\binvoices?\b", re.I)
_COUNT = re.compile(r"bao nhiêu|mấy|số lượng|\bhow many\b|\bcount\b|\bnumber of\b", re.I)
_STATUSES = (
    ("review_required", r"(cần|chờ|đợi|chưa)\s+(được\s+)?(duyệt|review)|\bpending\b|\bawaiting\b|\b(need|needs|to)\s+review\b",
     "đang chờ duyệt", "waiting for review"),
    ("rejected", r"từ chối|\brejected\b", "đã bị từ chối", "rejected"),
    ("failed", r"trích xuất (bị )?lỗi|lỗi trích xuất|\bfailed\b", "trích xuất lỗi", "failed extraction"),
)


def requested_status(question: str):
    if not (_INVOICE.search(question) and _COUNT.search(question)):
        return None
    return next((item for item in _STATUSES if re.search(item[1], question, re.I)), None)


def answer(question: str, count: int) -> str:
    _, _, vietnamese, english = requested_status(question)
    if re.search(r"[à-ỹđ]", question, re.I):
        return f"Hiện có {count} hóa đơn {vietnamese}."
    return f"There {'is' if count == 1 else 'are'} {count} invoice{'' if count == 1 else 's'} {english}."
