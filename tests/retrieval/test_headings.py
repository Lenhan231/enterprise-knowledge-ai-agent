from core.embeddings.headings import heading_of, word_sections


def block(text, *path, format="DOCX"):
    return {"text": text, "metadata": {"format": format, "section_path": list(path)}}


def test_a_passage_gets_the_section_most_of_it_belongs_to():
    long = "Chúng tôi chỉ chấm điểm việc tìm kiếm, không chấm câu trả lời cuối cùng. " * 4
    sections = word_sections([
        block("Kết quả đạt 0.788.", "VII. Kết luận", "1. Kết quả"),
        block(long, "VII. Kết luận", "2. Hạn chế", "Hình 7.1. Hạn chế"),
        block("Bìa báo cáo")])
    assert heading_of("Kết quả đạt 0.788.\n" + long[:200], sections) == "VII. Kết luận > 2. Hạn chế"  # cut at the edge
    assert heading_of("Kết quả đạt | 0.788.", sections) == "VII. Kết luận > 1. Kết quả"
    assert heading_of("Bìa báo cáo", sections) == heading_of("x", []) == ""


def test_headings_guessed_from_a_pdf_are_not_used():
    assert word_sections([block("5.2. Đi công tác", "4. Phương tiện", format="PDF")]) == []
