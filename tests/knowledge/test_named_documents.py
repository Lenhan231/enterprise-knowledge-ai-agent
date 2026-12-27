"""A question that names a document is searched in that document, not in a similar one."""

from unittest.mock import Mock, patch

import pytest

from core.agents.knowledge.named_documents import named_documents
from core.agents.knowledge.rag_service import RAGService
from core.prompts.Knowledge import INSUFFICIENT_ANSWER

TITLES = {
    "nb": "quy-che-chi-tieu-sdl-ninh-binh", "ct": "quy-che-chi-tieu-thads-can-tho",
    "lc": "quy-che-lam-viec-thads-lai-chau", "bo": "quy-che-lam-viec-mau-cua-bo-2005",
    "syt": "quy-trinh-kiem-soat-tai-lieu-syt-khanh-hoa", "sct": "quy-trinh-kiem-soat-tai-lieu-sct-khanh-hoa",
    "tg": "quy-trinh-kiem-soat-tai-lieu-sdttg-khanh-hoa", "tg2": "[TEST] lan 2 quy-trinh-kiem-soat-tai-lieu-sdttg-khanh-hoa",
    "report": "FA26AI48_Report (tiếng Việt)", "odoo": "odoo-phe-duyet",
}


@pytest.mark.parametrize("question, expected", [
    ("Quy chế chi tiêu của Thi hành án dân sự Cần Thơ: phụ cấp lưu trú bao nhiêu?", ["ct"]),
    ("Ở Sở Du lịch Ninh Bình, làm thêm ngày lễ được bao nhiêu?", ["nb"]),
    ("Ai soạn thảo quy trình kiểm soát tài liệu của Sở Công Thương?", ["sct"]),
    ("Ai phê duyệt quy trình kiểm soát tài liệu của Sở Y tế Khánh Hòa?", ["syt"]),
    ("So sánh quy chế chi tiêu của Sở Du lịch Ninh Bình và Thi hành án dân sự Cần Thơ", ["nb", "ct"]),
    ("Báo cáo FA26AI48 có hạn chế gì?", ["report"]),
    ("Ai phê duyệt quy trình kiểm soát tài liệu?", []),  # five documents fit
    ("Phụ cấp lưu trú khi đi công tác là bao nhiêu?", []),
    ("Cần làm gì để kéo dài tuổi thọ máy in?", []),  # "cần" and "thọ" are not "Cần Thơ"
    ("", []),
])
def test_named_documents(question, expected):
    assert named_documents(question, TITLES) == expected


def service(*answers):
    rag = RAGService.__new__(RAGService)
    rag.llm = Mock()
    rag.llm.generate.side_effect = ['{"questions": ["Quy chế chi tiêu của Thi hành án dân sự Cần Thơ nói gì?"]}', *answers]
    rag.retrieve_contexts = Mock(return_value=[{
        "source_id": "S1", "document_name": "d", "chunk_index": 1, "content": "x", "metadata": {"document_id": "ct"}}])
    return rag


@pytest.fixture
def rewriting():
    with patch("core.database.search_settings.rewrite_question", return_value=True):
        yield


@pytest.mark.usefixtures("rewriting")
@pytest.mark.parametrize("answers, scopes", [
    (["Có [S1]."], [["ct"]]),
    ([INSUFFICIENT_ANSWER, "Có [S1]."], [["ct"], None]),  # nothing there: search everything, as before
    (["Tôi không đủ dữ liệu để trả lời [S0].", "Có [S1]."], [["ct"], None]),  # a refusal worded by the administrator
])
def test_the_named_document_is_searched_first(answers, scopes):
    rag = service(*answers)
    with patch("core.agents.knowledge.rag_service._accessible_titles", return_value=TITLES) as titles, \
         patch("core.database.search_settings.instruction", return_value="Từ chối thì ghi [S0]."):
        result = rag.generate_answer("còn cần thơ?", decompose=True, roles=["employee"])
    titles.assert_called_once_with(["employee"])
    assert [call.kwargs["document_ids"] for call in rag.retrieve_contexts.call_args_list] == scopes
    assert result.answer == "Có [S1]."
    assert result.searched_question == "Quy chế chi tiêu của Thi hành án dân sự Cần Thơ nói gì?"


@pytest.mark.usefixtures("rewriting")
def test_a_failed_title_lookup_searches_everything():
    rag = service("Có [S1].")
    with patch("core.agents.knowledge.rag_service._accessible_titles", side_effect=RuntimeError):
        assert rag.generate_answer("còn cần thơ?", decompose=True, roles=["employee"]).answer == "Có [S1]."
    assert rag.retrieve_contexts.call_args.kwargs["document_ids"] is None
