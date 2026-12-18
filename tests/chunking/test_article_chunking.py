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


def test_long_article_splits_only_at_clause_starts():
    clauses = "\n".join(f"{n}. " + "word " * 40 for n in range(1, 9))
    chunks = _chunks("article", f"Article 1. Long\n{clauses}\nArticle 2. Short\nx", chunk_size=500)
    long_parts = [c for c in chunks if c["metadata"]["article_title"] == "Article 1. Long"]
    assert len(long_parts) > 1
    assert all(c["text"].startswith("Section: Article 1. Long\n") for c in long_parts)
    assert all(c["text"].split("\n")[1][:2] in {f"{n}." for n in range(1, 9)} for c in long_parts)


def test_text_without_articles_falls_back_to_sentence_chunks():
    plain = "A plain paragraph. " * 5
    assert [c["metadata"].get("chunk_strategy") for c in _chunks("article", plain)] == ["sentence"]


def test_unnumbered_long_article_is_still_bounded():
    lines = "\n".join("sentence number %d of the same long article without clauses." % n for n in range(120))
    chunks = _chunks("article", f"Article 1. Long\n{lines}\nArticle 2. Short\nx", chunk_size=1000)
    assert max(len(c["text"]) for c in chunks) < 1700
    assert len([c for c in chunks if c["metadata"]["article_title"] == "Article 1. Long"]) > 3


def test_single_very_long_line_is_split_by_sentences():
    one_line = " ".join("Sentence number %d of one scanned paragraph." % n for n in range(150))
    chunks = _chunks("article", f"Article 1. Long\n{one_line}\nArticle 2. Short\nx", chunk_size=1000)
    assert max(len(c["text"]) for c in chunks) < 1700
