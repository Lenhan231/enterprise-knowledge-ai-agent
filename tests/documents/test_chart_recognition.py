import sys
import json
import os
import unittest
import importlib.util
import io
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

if any(importlib.util.find_spec(module) is None for module in ("docling", "docling_core", "PIL")):
    raise unittest.SkipTest("Docling and Pillow are optional document-processing dependencies")

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from document_processing.docling_adapter.chart_recognition import (
    _correct_chart_text,
    _openparser_table,
    _recognize_with_groq,
    recognize_chart_regions,
)


class ChartRecognitionTest(unittest.TestCase):
    def test_maps_openparser_chart_cells_to_pipe_rows(self):
        element = {"cells": [
            {"row_index": 1, "column_index": 1, "text": "10.100"},
            {"row_index": 0, "column_index": 0, "text": "Year"},
            {"row_index": 1, "column_index": 0, "text": "2025"},
            {"row_index": 0, "column_index": 1, "text": "Revenue"},
        ]}

        self.assertEqual(_openparser_table(element), "Year | Revenue\n2025 | 10.100")

    def test_recognizes_chart_from_three_x_page_crop(self):
        page = SimpleNamespace(
            size=SimpleNamespace(width=100, height=100),
            image=SimpleNamespace(pil_image=Image.new("RGB", (100, 100), "white")),
        )
        document = SimpleNamespace(pages={1: page})

        fake_openparser = SimpleNamespace(crop_size=None)

        def recognize(crop):
            fake_openparser.crop_size = crop.size
            return "Year | Value"

        with patch(
            "document_processing.docling_adapter.chart_recognition._recognize_with_openparser",
            side_effect=recognize,
        ):
            result = recognize_chart_regions(
                document,
                {},
                [{"page_no": 1, "bbox": [10, 20, 40, 60]}],
            )

        self.assertEqual(fake_openparser.crop_size, (90, 120))
        self.assertEqual(result[0]["text"], "Year | Value")

    @patch.dict(os.environ, {"GROQ_API_KEY": "test-secret"})
    @patch("document_processing.docling_adapter.chart_recognition._get_groq_client")
    def test_groq_corrects_text_without_changing_numeric_cells(self, get_client):
        response = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
            content=json.dumps({"corrections": [
                {"row": 0, "column": 0, "text": "Doanh thu"},
                {"row": 1, "column": 0, "text": "Lợi nhuận sau thuế"},
                {"row": 1, "column": 1, "text": "999"},
                {"row": 2, "column": 1, "text": "không có"},
            ]})
        ))])
        get_client.return_value.chat.completions.create.return_value = response

        result = _correct_chart_text(
            Image.new("RGB", (16, 16), "white"),
            "Doanh thu toản | Thực hiện\nLợi nhuận sau thuế | 10.100\nKỳ | —",
            ["Doanh thu toàn", "Lợi nhuận sau thuế"],
        )

        self.assertEqual(
            result,
            "Doanh thu | Thực hiện\nLợi nhuận sau thuế | 10.100\nKỳ | —",
        )

    @patch.dict(os.environ, {"GROQ_API_KEY": "test-secret"})
    @patch("document_processing.docling_adapter.chart_recognition._get_groq_client")
    def test_groq_direct_extraction_uses_structured_result(self, get_client):
        response = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(
            content=json.dumps({"charts": [{
                "title": "Doanh thu",
                "headers": ["Thực hiện", "Kế hoạch"],
                "rows": [{"label": "Năm 2025", "values": ["10.100", "9.400"]}],
            }]})
        ))])
        get_client.return_value.chat.completions.create.return_value = response

        text = _recognize_with_groq(Image.new("RGB", (16, 16), "white"), ["Doanh thu toàn"])

        self.assertEqual(
            text,
            "Chart title: Doanh thu\nThực hiện | Kế hoạch\nNăm 2025 | 10.100 | 9.400",
        )


class ChartsWithoutAKeyTest(unittest.TestCase):
    """No key at all: a model in a container of the same computer reads the chart."""

    def read(self, reply, charts=1, **environment):
        page = SimpleNamespace(size=SimpleNamespace(width=900, height=900),
                               image=SimpleNamespace(pil_image=Image.new("RGB", (100, 100), "white")))
        self.asked = []

        def answer(request, timeout):
            self.asked.append((request.full_url, json.loads(request.data), timeout))
            if isinstance(reply, Exception):
                raise reply
            return io.BytesIO(json.dumps({"choices": [reply]}).encode())

        keys = {"OPEN_PARSER_API_KEY": "", "GROQ_API_KEY": "", "LOCAL_CHART_URL": "http://charts:8080/v1", **environment}
        with patch.dict(os.environ, keys), \
                patch("document_processing.docling_adapter.chart_recognition.urlopen", side_effect=answer):
            return recognize_chart_regions(SimpleNamespace(pages={1: page}), {},
                                           [{"page_no": 1, "bbox": [0, 0, 800, 600]} for _ in range(charts)])

    def test_the_table_ties_each_number_to_its_name(self):
        chart, = self.read({"message": {"content": "Chi nhánh | Đơn\nCần Thơ | 173"}})
        self.assertEqual((chart["text"], chart["text_refinement"]), ("Chi nhánh | Đơn\nCần Thơ | 173", "local_only"))
        (url, body, timeout), = self.asked
        self.assertEqual(url, "http://charts:8080/v1/chat/completions")
        self.assertEqual(body["messages"][0]["content"][1]["text"], "Chart Recognition:")
        self.assertLessEqual(timeout, 240)

    def test_a_chart_that_cannot_be_read_stays_empty(self):
        self.assertEqual(self.read({"message": {"content": "Một bức ảnh"}})[0]["text"], "")
        self.assertEqual(len(self.asked), 2, "asked again with a smaller picture")
        self.assertEqual(self.read(OSError("no container"))[0]["text"], "")
        self.assertEqual(len(self.asked), 1, "no second try when the container is missing")

    def test_a_table_with_shifted_cells_is_not_kept(self):
        from document_processing.docling_adapter.chart_recognition import _sound_table

        # Answers of PaddleOCR-VL 1.6 about charts of our own.
        self.assertEqual(_sound_table("Đơn hàng | Nơi | 298\nHà Nội |   | 412\nCần Thơ |   | 173"),
                         "Đơn hàng | 298\nHà Nội | 412\nCần Thơ | 173")
        self.assertEqual(_sound_table("Nghệ ph惊 | Number\nHà Nội | 412"), " | Number\nHà Nội | 412")
        for shifted in ("Đơn hàng | Nơi | 298\nHà Nội | Đà Nẵng | 173\nCần Thơ | Cần Thơ | 298",
                        "Tỷ lệ | Thiếu | Thiếu\nGiao trễ | 12.5% | 8.2%\nSai mẫu | 8.2% | 15.7%",
                        "Doanh thu\n2022\n1250", "A | B\nTổng | 100%\nTổng | 100%", "A | B\nX | 1\nY"):
            self.assertIsNone(_sound_table(shifted), shifted)

    def test_many_charts_share_the_time(self):
        clock = iter([0, 0, 0, 0, 200, 200, 200, 235, 235, 235])
        with patch("document_processing.docling_adapter.chart_recognition.time.monotonic", side_effect=lambda: next(clock)):
            self.read(OSError("slow"), charts=3)
        self.assertEqual([timeout for _, _, timeout in self.asked], [240, 40], "the third chart had 5 seconds left")

    def test_without_the_container_nothing_is_asked(self):
        self.assertEqual(self.read(AssertionError("not asked"), LOCAL_CHART_URL="")[0]["text"], "")
        self.assertEqual(self.asked, [])


class NativeChartTest(unittest.TestCase):
    """A chart drawn in PowerPoint keeps its numbers in the file: no model is needed, and no number may be lost."""

    def test_powerpoint_chart_numbers_are_kept(self):
        try:
            from docling.document_converter import DocumentConverter
            from docling_core.types.doc import TableItem
            from pptx import Presentation
            from pptx.chart.data import CategoryChartData
            from pptx.enum.chart import XL_CHART_TYPE
            from pptx.util import Inches
        except ImportError as error:
            self.skipTest(str(error))
        from document_processing.docling_adapter.result_mapper import map_result

        deck = Presentation()
        slide = deck.slides.add_slide(deck.slide_layouts[5])
        slide.shapes.title.text = "Giao hàng đúng hẹn"
        data = CategoryChartData()
        data.categories = ["Tháng 1", "Tháng 2"]
        data.add_series("Đúng hẹn (%)", [91, 88])
        slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(1), Inches(2), Inches(6), Inches(4), data)
        with tempfile.NamedTemporaryFile(suffix=".pptx") as file:
            deck.save(file.name)
            mapped = map_result(DocumentConverter().convert(file.name), {}, TableItem, False, None, "pptx")
        chart = [element for element in mapped["elements"] if element["metadata"]["element_type"] == "chart"]
        self.assertEqual([element["text"] for element in chart], ["| Đúng hẹn (%)\nTháng 1 | 91\nTháng 2 | 88"])


if __name__ == "__main__":
    unittest.main()
