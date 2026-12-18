from core.chunking.processor import ChunkingProcessor

TOC = "Article 1. Scope ........ 3\nArticle 2. Terms ........ 4"
BODY = (
    "CHAPTER I GENERAL PROVISIONS\n"
    "Article 1. Scope of Regulation\n1. This regulation applies to the BOD.\n2. It binds all members.\n"
    "Article 2. Quorum\nA meeting is valid when two thirds attend.\n"
    "CHAPTER II MEETINGS\nArticle 3. Repealed."
)


def _chunks(strategy, text=BODY, **config):
    parsed = {"elements": [{"text": text, "metadata": {"element_type": "text", "page_number": 1}}], "tables": []}
    return ChunkingProcessor({"chunking_strategy": strategy, **config}).process(parsed)["chunks"]


def test_one_article_per_chunk_with_title_and_chapter():
    chunks = _chunks("article")
    assert [c["metadata"]["article_title"] for c in chunks] == [
        "Article 1. Scope of Regulation", "Article 2. Quorum", "Article 3. Repealed."]
    assert chunks[0]["text"].startswith("Section: CHAPTER I GENERAL PROVISIONS > Article 1. Scope of Regulation\n1. This")
    assert chunks[2]["text"].startswith("Section: CHAPTER II MEETINGS > Article 3. Repealed.")


def test_table_of_contents_lines_are_dropped():
    chunks = _chunks("article", TOC + "\n" + BODY)
    assert len(chunks) == 3 and "........" not in "".join(c["text"] for c in chunks)



def test_text_without_articles_stays_one_block_for_token_windowing():
    plain = "A plain paragraph. " * 5
    chunks = _chunks("article", plain)
    assert len(chunks) == 1 and chunks[0]["metadata"]["rq2_windows"] is True




VIETNAMESE = (
    "MỤC LỤC\nĐiều 1. Phạm vi điều chỉnh ........ 2\nĐiều 2. Giải thích từ ngữ ........ 3\n"
    "Chương I\nNHỮNG QUY ĐỊNH CHUNG\n"
    "Điều 1. Phạm vi điều chỉnh\nQuy chế này quy định về tổ chức và hoạt động của Hội đồng quản trị.\n"
    "Điều 2. Giải thích từ ngữ\nTrong quy chế này, các từ ngữ dưới đây được hiểu như sau:\n"
    "1. Hội đồng quản trị là cơ quan quản lý công ty.\n2. Người quản lý gồm:\na) Chủ tịch Hội đồng quản trị;\nb) Tổng giám đốc.\n"
    "Chương II\nHỌP HỘI ĐỒNG QUẢN TRỊ\nĐiều 3. Cuộc họp bất thường\nHội đồng họp bất thường khi có yêu cầu."
)


def test_vietnamese_dieu_chuong_structure():
    chunks = _chunks("article", VIETNAMESE)
    assert [c["metadata"]["article_title"] for c in chunks] == [
        "Điều 1. Phạm vi điều chỉnh", "Điều 2. Giải thích từ ngữ", "Điều 3. Cuộc họp bất thường"]
    assert chunks[0]["text"].startswith("Section: Chương I NHỮNG QUY ĐỊNH CHUNG > Điều 1. Phạm vi điều chỉnh\n")
    assert chunks[2]["text"].startswith("Section: Chương II HỌP HỘI ĐỒNG QUẢN TRỊ > Điều 3.")
    assert "a) Chủ tịch" in chunks[1]["text"] and "...." not in "".join(c["text"] for c in chunks)


def test_a_long_article_stays_one_chunk_for_the_token_layer_to_window():
    clauses = "\n".join(f"{n}. " + "word " * 80 for n in range(1, 12))
    chunks = _chunks("article", f"Article 1. Long\n{clauses}\nArticle 2. Short\nx", chunk_size=500)
    long_chunks = [c for c in chunks if c["metadata"]["article_title"] == "Article 1. Long"]
    assert len(long_chunks) == 1 and len(long_chunks[0]["text"]) > 4000
    assert "parent_id" not in long_chunks[0]["metadata"] and long_chunks[0]["metadata"]["article_title"]


def test_tables_are_folded_into_their_article_and_other_text_is_not_sentence_split():
    from core.chunking.processor import ChunkingProcessor

    elements = [
        {"text": "Điều 1. Phạm vi\nÁp dụng cho mọi tổ chức.", "metadata": {"page_number": 1}},
        {"table_ref": 0, "metadata": {"element_type": "table", "page_number": 1}},
        {"text": "Điều 2. Mức phạt\nTheo bảng sau.", "metadata": {"page_number": 2}},
    ]
    tables = [{"columns": ["Hành vi", "Mức"], "rows": [{"Hành vi": "A", "Mức": "1"}, {"Hành vi": "B", "Mức": "2"}], "metadata": {"page_number": 1}}]
    chunks = ChunkingProcessor({"chunking_strategy": "article"}).process(
        {"elements": elements, "tables": tables})["chunks"]
    assert len(chunks) == 2
    assert "Hành vi" in chunks[0]["text"] and chunks[0]["metadata"]["table_indices"] == [0]
    assert "Hành vi" not in chunks[1]["text"]

    plain = [{"text": "Một đoạn dài. " * 80, "metadata": {"page_number": 1}}]
    chunks = ChunkingProcessor({"chunking_strategy": "article"}).process({"elements": plain, "tables": []})["chunks"]
    assert len(chunks) == 1 and chunks[0]["metadata"]["rq2_windows"] is True


def test_text_without_articles_is_blocked_per_page_and_short_fragments_are_carried_on():
    from core.chunking.processor import ChunkingProcessor

    body = "Nội dung chính của trang hai. " * 20
    elements = [
        {"text": "Group code: FA26", "metadata": {"page_number": 1}},
        {"text": "NEURO-SYMBOLIC TITLE", "metadata": {"page_number": 1, "element_type": "title"}},
        {"text": body, "metadata": {"page_number": 2}},
        {"text": body, "metadata": {"page_number": 2, "paragraph_index": 3}},
    ]
    chunks = ChunkingProcessor({"chunking_strategy": "article"}).process({"elements": elements, "tables": []})["chunks"]
    assert len(chunks) == 1  # page 1 is too short alone, so it joins page 2
    assert chunks[0]["text"].startswith("Group code: FA26") and "NEURO-SYMBOLIC TITLE" in chunks[0]["text"]
