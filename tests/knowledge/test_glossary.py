from unittest.mock import MagicMock, patch

import pytest

from core.agents.knowledge.rag_service import RAGService
from core.database import search_settings

GLOSSARY = "hard negative = ví dụ sai khó\nnegative = ví dụ sai\n\nC++ = ngôn ngữ C++ cũ"


@pytest.mark.parametrize("question, searched", [
    ("Lấy Hard Negative thế nào?", "Lấy Hard Negative (ví dụ sai khó) thế nào?"),  # not "negative" as well
    ("Chọn negative, bỏ negative nào?", "Chọn negative (ví dụ sai), bỏ negative nào?"),
    ("Hard negative và negative khác gì?", "Hard negative (ví dụ sai khó) và negative (ví dụ sai) khác gì?"),
    ("Chọn ví dụ sai khó (hard negative) thế nào?", "Chọn ví dụ sai khó (hard negative) thế nào?"),
    ("Nonnegative là gì?", "Nonnegative là gì?"),
    ("C++ là gì?", "C++ (ngôn ngữ C++ cũ) là gì?"),
])
def test_a_term_gets_its_meaning_once(question, searched):
    with patch.object(search_settings, "_saved", return_value={"glossary": GLOSSARY}):
        assert search_settings.with_glossary(question) == searched
    with patch.object(search_settings, "_saved", return_value={}):
        assert search_settings.with_glossary(question) == question


def test_the_search_uses_the_glossary_even_when_the_rewrite_fails():
    service = RAGService.__new__(RAGService)
    service.llm = MagicMock()
    service.llm.generate.return_value = "not json"
    service.retrieve_contexts = MagicMock(return_value=[])
    with patch.object(search_settings, "_saved", return_value={"glossary": GLOSSARY}), \
         patch("core.agents.knowledge.rag_service._accessible_titles", return_value=[]):
        result = service.generate_answer("hard negative là gì", decompose=True)
    assert service.retrieve_contexts.call_args.args[0] == "hard negative (ví dụ sai khó) là gì"
    assert result.searched_question == "hard negative (ví dụ sai khó) là gì"


def test_saving_checks_every_line():
    with patch.object(search_settings, "_merge") as merge:
        search_settings.save_rewrite({"glossary": f" {GLOSSARY}\n"})
        search_settings.save_rewrite({"glossary": ""})
        assert [call.args[0]["glossary"] for call in merge.call_args_list] == [GLOSSARY, ""]
        for bad in (None, "hard negative", "= nghĩa", "từ =", "a = b" * 500):
            with pytest.raises(ValueError):
                search_settings.save_rewrite({"glossary": bad})
