"""Pictures of Office files: found in the file, put into words, and shown again next to their passage."""

import zipfile
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from PIL import Image

from app import picture_text, pdf_processing
from document_processing.docling_adapter.scanned import embedded_images


def png(shade):
    output = BytesIO()
    Image.new("RGB", (40, 20), (shade, 0, 0)).save(output, "PNG")
    return output.getvalue()


def office_file(count=3):
    output = BytesIO()
    with zipfile.ZipFile(output, "w") as archive:
        archive.writestr("word/document.xml", "<secret/>")
        for index in range(count):
            archive.writestr(f"word/media/image{index}.png", png(index))
    return output.getvalue()


def parsed(count=3):
    return {"elements": [{"text": "Intro"}] + [
        {"text": "", "metadata": {"picture": f"word/media/image{index}.png"}} for index in range(count)]}


def test_parser_names_each_picture_instead_of_reading_it():
    picture = type("Picture", (), {"get_image": lambda self, _: Image.open(BytesIO(png(2)))})()
    converter = MagicMock()
    with patch.dict("sys.modules", {"document_processing.docling_adapter.result_mapper": SimpleNamespace(map_result=None)}):
        result = embedded_images.process_embedded_images(
            result=SimpleNamespace(document=SimpleNamespace(iterate_items=lambda: [(picture, 0)])),
            source_format="docx", formats_to_scan={"docx"}, picture_item_type=type(picture),
            pipeline_options=MagicMock(), input_format=MagicMock(), pdf_format_option=MagicMock(),
            document_converter=converter, processor_config={"vision_captioning": True}, table_item_type=object,
            ocr_enabled=True, docling_version=None, source_bytes=office_file())
    assert result[id(picture)]["output"]["elements"][0]["metadata"]["picture"] == "word/media/image2.png"
    converter.return_value.convert.assert_not_called()


def test_model_describes_pictures_and_ocr_takes_over_when_no_key_is_left():
    llm = MagicMock()
    llm.generate.side_effect = ["Sơ đồ ba bước", RuntimeError("limit"), RuntimeError("limit")]
    output, ocr = parsed(5), MagicMock(return_value="words read by OCR")
    picture_text.add_picture_text(output, office_file(5), ocr, llm)
    assert [element["text"] for element in output["elements"]] == [
        "Intro", "[Hình] Sơ đồ ba bước", *["[Hình] words read by OCR"] * 4]
    assert llm.generate.call_count == 3


def test_unreadable_picture_does_not_stop_the_upload():
    output = parsed(1)
    llm = MagicMock()
    llm.generate.side_effect = RuntimeError
    picture_text.add_picture_text(output, office_file(1), MagicMock(side_effect=RuntimeError), llm)
    assert output["elements"][1]["text"] == ""


def test_only_pictures_can_be_taken_out_of_a_file():
    assert picture_text.picture_png(office_file(), "word/media/image1.png").startswith(b"\x89PNG")
    for name in ("word/document.xml", "word/media/../document.xml", "word/media/image9.png"):
        with pytest.raises(ValueError):
            picture_text.picture_png(office_file(), name)


def test_passage_shows_the_pictures_it_was_written_from():
    long = "[Hình] " + " ".join(f"ô {number}" for number in range(80))
    elements = [{"text": long, "metadata": {"picture": "a"}}, {"text": "[Hình] Công thức\nFE@5", "metadata": {"picture": "b"}},
                {"text": "", "metadata": {"picture": "c"}}]
    assert picture_text.pictures_in("before | " + long[:100], elements) == ["a"]
    assert picture_text.pictures_in(long[100:200], elements) == ["a"]
    assert picture_text.pictures_in(long[-90:] + " | [Hình] Công thức | FE@5", elements) == ["a", "b"]
    assert picture_text.pictures_in("other text", elements) == []


@pytest.mark.parametrize("content, described", [(office_file(), True), (b"\xd0\xcf old Word file", False)])
def test_only_zipped_office_files_leave_pictures_to_the_model(content, described):
    job = {"filename": "a.docx", "document_metadata": {}, "parser_config": {"vision_captioning": True}}
    with patch.object(pdf_processing, "post", return_value={"elements": []}) as post, \
            patch.object(pdf_processing, "add_picture_text") as add:
        pdf_processing._parse_file(job, content, "http://parser")
    assert post.call_args.args[2]["config"]["vision_captioning"] is described
    assert add.called is described


def test_a_picture_the_parser_finds_no_words_in_goes_to_the_quick_reader():
    job = {"filename": "a.docx", "document_metadata": {}, "parser_config": {"vision_captioning": True}}
    empty = {"elements": [{"text": ""}, {"text": ""}]}
    with patch.object(pdf_processing, "post", return_value=empty), \
            patch.object(pdf_processing, "read_words", return_value="Nghỉ phép") as quick, \
            patch.object(pdf_processing, "add_picture_text") as add:
        pdf_processing._parse_file(job, office_file(), "http://parser")
        read = add.call_args.args[2]
        assert read(b"png") == "Nghỉ phép"
        empty["elements"][0]["text"] = "Đã đọc được"
        assert read(b"png") == "Đã đọc được"
    quick.assert_called_once_with(b"png")
