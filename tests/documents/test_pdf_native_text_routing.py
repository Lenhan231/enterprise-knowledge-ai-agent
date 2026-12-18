import fitz

from app.pdf_processing import NATIVE_TEXT_MIN_CHARS, _typed_batches, native_text_pages


def _pdf(pages):
    doc = fitz.open()
    for text in pages:
        page = doc.new_page()
        if text:
            page.insert_textbox(fitz.Rect(40, 40, 550, 800), text, fontsize=10)
    return doc


def test_pages_with_enough_text_skip_ocr_and_sparse_pages_go_to_ocr():
    long_text = "Hợp đồng này có hiệu lực kể từ ngày ký. " * 12
    assert len(long_text) > NATIVE_TEXT_MIN_CHARS
    with _pdf([long_text, "", "short", long_text]) as doc:
        assert native_text_pages(doc) == {1, 4}


def test_batches_never_mix_text_layer_and_ocr_pages():
    batches = list(_typed_batches(10, 4, native={1, 2, 3, 4, 5, 6, 9, 10}))
    assert batches == [(1, 4, True), (5, 6, True), (7, 8, False), (9, 10, True)]
