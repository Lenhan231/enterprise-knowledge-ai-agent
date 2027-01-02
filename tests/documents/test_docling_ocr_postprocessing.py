import sys
import unittest
import importlib.util
from unittest.mock import patch
from pathlib import Path
from types import ModuleType, SimpleNamespace

import numpy as np

if any(importlib.util.find_spec(module) is None for module in ("docling", "docling_core", "cv2")):
    raise unittest.SkipTest("OCR dependencies are optional outside the document-processing image")

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from docling_core.types.doc import BoundingBox, CoordOrigin
from document_processing.docling_adapter.result_mapper import _get_page_image, _merge_text_layout_elements
from document_processing.docling_adapter.orientation import (
    detect_paddle_orientation,
    detect_paddle_textline_orientations,
    preload_paddle_page_orientation_model,
    preload_paddle_textline_orientation_model,
)
from document_processing.docling_adapter.scanned.postprocessing import (
    clean_ocr_elements,
    recover_empty_cell_dashes,
)
from document_processing.docling_adapter.scanned.line_detection import create_line_detector
from document_processing.docling_adapter.scanned.vietocr import (
    VietOcrModel,
    _page_is_upside_down,
    _widen_text_regions,
    _set_torch_cpu_threads,
)


class VietOcrPostprocessingTest(unittest.TestCase):
    def test_vietocr_torch_inference_uses_docling_cpu_thread_budget(self):
        torch = SimpleNamespace(set_num_threads=unittest.mock.Mock())
        accelerator_options = SimpleNamespace(num_threads=2)

        _set_torch_cpu_threads(torch, accelerator_options)

        torch.set_num_threads.assert_called_once_with(2)

    def test_rapidocr_cpu_detector_uses_docling_thread_budget(self):
        torch = ModuleType("torch")
        torch.cuda = SimpleNamespace(is_available=lambda: False)
        rapidocr = ModuleType("rapidocr")
        rapidocr.EngineType = SimpleNamespace(TORCH="torch")
        rapidocr.RapidOCR = unittest.mock.Mock(return_value=object())

        with patch.dict(sys.modules, {"torch": torch, "rapidocr": rapidocr}):
            detector = create_line_detector(cpu_threads=2)

        self.assertIs(detector, rapidocr.RapidOCR.return_value)
        rapidocr.RapidOCR.assert_called_once_with(params={
            "Det.limit_type": "max",
            "EngineConfig.onnxruntime.intra_op_num_threads": 2,
        })

    def test_rapidocr_cuda_detector_does_not_set_cpu_thread_limit(self):
        torch = ModuleType("torch")
        torch.cuda = SimpleNamespace(is_available=lambda: True)
        rapidocr = ModuleType("rapidocr")
        rapidocr.EngineType = SimpleNamespace(TORCH="torch")
        rapidocr.RapidOCR = unittest.mock.Mock(return_value=object())

        with patch.dict(sys.modules, {"torch": torch, "rapidocr": rapidocr}):
            detector = create_line_detector(cpu_threads=2)

        self.assertIs(detector, rapidocr.RapidOCR.return_value)
        rapidocr.RapidOCR.assert_called_once_with(params={
            "Det.engine_type": "torch",
            "EngineConfig.torch.use_cuda": True,
            "EngineConfig.torch.cuda_ep_cfg.device_id": 0,
        })

    def test_preload_initializes_cached_page_orientation_model(self):
        with patch("document_processing.docling_adapter.orientation._paddle_orientation_model") as page_model:
            page_model.return_value.predict.return_value = iter([object()])
            preload_paddle_page_orientation_model()
        page_model.assert_called_once_with()
        page_model.return_value.predict.assert_called_once()

    def test_preload_initializes_cached_textline_orientation_model(self):
        with patch("document_processing.docling_adapter.orientation._paddle_textline_orientation_model") as textline_model:
            preload_paddle_textline_orientation_model()
        textline_model.assert_called_once_with()

    def test_vietocr_recognizes_bounded_batches_in_order(self):
        from document_processing.docling_adapter.scanned import vietocr as vietocr_module

        model = VietOcrModel.__new__(VietOcrModel)
        model.recognition_batch_size = vietocr_module._VIETOCR_BATCH_SIZE
        batch_sizes = []

        def predict_batch(images):
            batch_sizes.append(len(images))
            return [f"text-{len(batch_sizes)}-{index}" for index in range(len(images))]

        model.recognizer = SimpleNamespace(predict_batch=predict_batch)
        lines = [np.zeros((4, 8, 3), dtype=np.uint8) for _ in range(
            vietocr_module._VIETOCR_BATCH_SIZE + 2
        )]

        results = model._recognize_lines(lines)

        self.assertEqual(batch_sizes, [vietocr_module._VIETOCR_BATCH_SIZE, 2])
        self.assertEqual([route for _text, route in results], ["default"] * len(lines))
        self.assertEqual(results[0][0], "text-1-0")
        self.assertEqual(results[-1][0], "text-2-1")

    def test_vietocr_recognition_batch_size_is_configurable(self):
        model = VietOcrModel.__new__(VietOcrModel)
        model.recognition_batch_size = 4
        batch_sizes = []
        model.recognizer = SimpleNamespace(predict_batch=lambda images: (
            batch_sizes.append(len(images)) or ["ok"] * len(images)
        ))
        lines = [np.zeros((4, 8, 3), dtype=np.uint8) for _ in range(10)]

        self.assertEqual(len(model._recognize_lines(lines)), 10)
        self.assertEqual(batch_sizes, [4, 4, 2])

    def test_adaptive_vietocr_keeps_small_batches_for_normal_pages(self):
        model = VietOcrModel.__new__(VietOcrModel)
        model.recognition_batch_size = None
        batch_sizes = []
        model.recognizer = SimpleNamespace(predict_batch=lambda images: (
            batch_sizes.append(len(images)) or ["ok"] * len(images)
        ))
        line = np.zeros((4, 8, 3), dtype=np.uint8)

        model._recognize_lines([line] * 38)
        self.assertEqual(batch_sizes, [16, 16, 6])
        batch_sizes.clear()
        model._recognize_lines([line] * 150)
        self.assertEqual(batch_sizes, [64, 64, 22])

    def test_vietocr_batch_recognition_falls_back_to_single_predictions(self):
        model = VietOcrModel.__new__(VietOcrModel)
        model.recognizer = SimpleNamespace(predict=lambda _image: "  recognized  ")
        lines = [np.zeros((4, 8, 3), dtype=np.uint8) for _ in range(2)]

        self.assertEqual(model._recognize_lines(lines), [
            ("recognized", "default"), ("recognized", "default")
        ])

    def test_merges_only_ocr_fragments_inside_raw_text_region(self):
        def element(text, bbox, page=1):
            return {"text": text, "metadata": {"page_number": page, "bbox": bbox,
                    "element_type": "text", "text_extraction_method": "docling.vietocr"}}

        elements = [element("MAR", [22, 2, 48, 12]), element("31", [2, 3, 18, 13]),
                    element("2009", [52, 2, 88, 12]), element("footer", [2, 22, 30, 30]),
                    element("other page", [2, 3, 18, 13], page=2)]
        detections = [{"page_number": 1, "label": "text", "bbox": [0, 0, 100, 16]},
                      {"page_number": 1, "label": "footer", "bbox": [0, 20, 100, 35]}]
        merged = _merge_text_layout_elements(elements, detections)
        self.assertEqual([item["text"] for item in merged], ["31 MAR 2009", "footer", "other page"])
        self.assertEqual(merged[0]["metadata"]["bbox"], [0, 0, 100, 16])

    def test_non_text_region_wins_when_more_specific_and_lines_remain_separate(self):
        def element(text, bbox):
            return {"text": text, "metadata": {"page_number": 1, "bbox": bbox,
                    "element_type": "text", "text_extraction_method": "docling.tesseract"}}

        elements = [element("first", [1, 1, 20, 9]), element("line", [23, 2, 40, 10]),
                    element("second", [1, 15, 22, 23]), element("footer", [1, 30, 20, 38])]
        detections = [{"page_number": 1, "label": "text", "bbox": [0, 0, 100, 40]},
                      {"page_number": 1, "label": "footer", "bbox": [0, 28, 30, 40]}]
        merged = _merge_text_layout_elements(elements, detections)
        self.assertEqual([item["text"] for item in merged], ["first line\nsecond", "footer"])

    def test_paddle_orientation_maps_prediction_to_clockwise_correction(self):
        from PIL import Image

        for angle, correction in ((0, 0), (90, 270), (180, 180), (270, 90)):
            with self.subTest(angle=angle):
                prediction = SimpleNamespace(json={"res": {"label_names": [str(angle)], "scores": [0.9]}})
                model = SimpleNamespace(predict=lambda *_args, **_kwargs: iter([prediction]))
                with patch("document_processing.docling_adapter.orientation._paddle_orientation_model", return_value=model):
                    self.assertEqual(detect_paddle_orientation(Image.new("RGB", (4, 4))), (correction, angle, 0.9))

    def test_textline_orientation_batches_preserve_order_and_bound_batch_size(self):
        from PIL import Image

        calls = []

        def predict(images, *, batch_size):
            calls.append((len(images), batch_size))
            return iter(
                SimpleNamespace(json={"res": {
                    "label_names": [label], "scores": [score],
                }})
                for label, score in (("0_normal", 0.9), ("180_rotated", 0.8))[:len(images)]
            )

        model = SimpleNamespace(predict=predict)
        images = [Image.new("RGB", (8, 4), color=(index, 0, 0)) for index in range(5)]
        predictions = [("0_normal", 0.9), ("180_rotated", 0.8)] * 2 + [("0_normal", 0.9)]

        with patch(
            "document_processing.docling_adapter.orientation._paddle_textline_orientation_model",
            return_value=model,
        ):
            results = detect_paddle_textline_orientations(images, batch_size=2)

        self.assertEqual(calls, [(2, 2), (2, 2), (1, 2)])
        self.assertEqual(results, [
            (0, 0, 0.9), (180, 180, 0.8), (0, 0, 0.9),
            (180, 180, 0.8), (0, 0, 0.9),
        ])

    @staticmethod
    def _cell(text, box):
        left, top, right, bottom = box
        return SimpleNamespace(
            text=text,
            rect=SimpleNamespace(
                r_x0=left, r_y0=top, r_x1=right, r_y1=top,
                r_x2=right, r_y2=bottom, r_x3=left, r_y3=bottom,
            ),
        )

    def test_text_regions_are_widened_without_entering_the_next_column(self):
        def box(left, top, right, bottom):
            return BoundingBox(l=left, t=top, r=right, b=bottom, coord_origin=CoordOrigin.TOPLEFT)

        regions = [
            (box(100, 10, 200, 30), "text"),      # a neighbour 20 points to the right
            (box(220, 10, 300, 30), "text"),
            (box(5, 50, 590, 70), "list_item"),   # close to both page edges
            (box(100, 90, 200, 190), "table"),
        ]
        widened = _widen_text_regions(regions, 595)
        self.assertEqual(
            [(region.l, region.r) for region, _ in widened],
            [(76, 210), (210, 324), (0, 595), (100, 200)],
        )
        self.assertEqual([(region.t, region.b) for region, _ in widened], [(10, 30), (10, 30), (50, 70), (90, 190)])

    def test_upright_page_ignores_a_few_confident_upside_down_lines(self):
        self.assertFalse(_page_is_upside_down([(0, 0, 0.99)] * 40 + [(180, 180, 0.98)] * 2))
        self.assertTrue(_page_is_upside_down([(180, 180, 0.95)] * 30 + [(0, 0, 0.9)] * 3))
        self.assertFalse(_page_is_upside_down([(180, 180, 0.6)]))
        self.assertFalse(_page_is_upside_down([]))

    def test_deduplicates_same_line_only_across_overlapping_regions(self):
        first = self._cell("Báo cáo", [10, 10, 70, 20])
        duplicate = self._cell("  BÁO   CÁO ", [11, 10, 71, 20])
        same_region = self._cell("Báo cáo", [10, 10, 70, 20])
        result = VietOcrModel._deduplicate_overlapping_cells(
            [first, duplicate, same_region], [1, 2, 1]
        )
        self.assertEqual(result, [first, same_region])

    def test_dash_fallback_fills_only_an_empty_single_cell_with_visible_dash(self):
        cells = []
        for row, y in enumerate((10, 30)):
            for column, x in enumerate((10, 50)):
                cells.append(SimpleNamespace(
                    text="" if (row, column) == (1, 1) else "x",
                    start_row_offset_idx=row,
                    start_col_offset_idx=column,
                    row_span=1,
                    col_span=1,
                    bbox=SimpleNamespace(l=x, t=y, r=x + 40, b=y + 10, coord_origin="TOPLEFT"),
                ))
        image = np.full((100, 100, 3), 255, dtype=np.uint8)
        image[34, 75:83] = 0
        grid = [["x", "x"], ["x", ""]]

        recovered = recover_empty_cell_dashes(cells, grid, image, 100, 100)

        self.assertEqual(recovered, [[1, 1]])
        self.assertEqual(grid[1][1], "-")



    def test_page_image_loader_uses_preview_when_get_image_is_unavailable(self):
        from PIL import Image

        pil_image = Image.new("RGB", (4, 3), color=(255, 0, 0))
        page = SimpleNamespace(
            image=SimpleNamespace(pil_image=pil_image),
            get_image=lambda **_kwargs: (_ for _ in ()).throw(RuntimeError("no rendered image")),
        )
        cache = {}

        image = _get_page_image(page, cache, 1)

        self.assertEqual(image.shape, (3, 4, 3))
        self.assertEqual(image[0, 0].tolist(), [0, 0, 255])
        self.assertIs(cache[1], image)

    def test_repeated_word_ocr_is_removed_only_inside_detected_edge_strip(self):
        image = np.full((100, 100, 3), 255, dtype=np.uint8)
        repeated = "Nghi thi thi thi đị thị đị " + "được " * 16
        elements = [
            {"text": repeated, "metadata": {
                "page_number": 1, "bbox": [0, 0, 8, 100],
                "text_extraction_method": "docling.vietocr",
            }},
            {"text": repeated, "metadata": {
                "page_number": 1, "bbox": [30, 20, 90, 30],
                "text_extraction_method": "docling.vietocr",
            }},
        ]
        with patch(
            "document_processing.docling_adapter.scanned.postprocessing.detect_repeated_edge_strips",
            return_value=[[0.0, 0.0, 0.1, 1.0]],
        ):
            cleaned, diagnostics = clean_ocr_elements(
                elements, [], {1: image}, {1: (100, 100)}, "vietocr"
            )

        self.assertEqual(cleaned, [elements[1]])
        self.assertEqual(diagnostics[0]["reason"], "repeated_edge_artifact")

    def test_cleanup_removes_long_separator_but_keeps_table_content(self):
        image = np.full((100, 100, 3), 255, dtype=np.uint8)
        elements = [
            {"text": "- - - - - - - - -", "metadata": {
                "page_number": 1, "bbox": [10, 10, 60, 15],
                "text_extraction_method": "docling.vietocr",
            }},
            {"text": "- - - - - - - - -", "metadata": {
                "page_number": 1, "bbox": [10, 30, 60, 35],
                "text_extraction_method": "docling.vietocr",
            }},
        ]
        tables = [{"page_number": 1, "metadata": {"bbox": [5, 25, 70, 40]}}]

        cleaned, diagnostics = clean_ocr_elements(
            elements, tables, {1: image}, {1: (100, 100)}, "vietocr"
        )

        self.assertEqual([item["text"] for item in cleaned], [elements[1]["text"]])
        self.assertEqual(diagnostics[0]["reason"], "long_separator_outside_table")


class TableTextIsKeptTest(unittest.TestCase):
    def mapped(self, *rows):
        from types import SimpleNamespace
        from docling_core.types.doc import DoclingDocument, TableCell, TableData, TableItem
        from document_processing.docling_adapter.result_mapper import map_result

        doc = DoclingDocument(name="Sheet")
        doc.add_table(data=TableData(num_rows=len(rows), num_cols=len(rows[0]), table_cells=[
            TableCell(text=text, start_row_offset_idx=row, end_row_offset_idx=row + 1, start_col_offset_idx=column,
                      end_col_offset_idx=column + 1, column_header=row == 0)
            for row, values in enumerate(rows) for column, text in enumerate(values)
        ]))
        return map_result(SimpleNamespace(document=doc), {}, TableItem, False, "test", "xlsx")

    def test_a_table_with_only_a_header_row_keeps_its_text(self):
        parsed = self.mapped(["BẢNG LƯƠNG THÁNG 12"])
        self.assertEqual(parsed["tables"], [])
        self.assertEqual([e["text"] for e in parsed["elements"]], ["BẢNG LƯƠNG THÁNG 12"])

    def test_columns_with_the_same_name_keep_every_value(self):
        table = self.mapped(["Tên", "Số tiền", "Số tiền"], ["An", "100", "200"])["tables"][0]
        self.assertEqual(table["rows"], [{"Tên": "An", "Số tiền": "100", "Số tiền (2)": "200"}])


class TableReadingStopsTest(unittest.TestCase):
    def test_a_stopped_upload_leaves_before_the_next_table(self):
        from docling_ibm_models.tableformer.data_management.tf_predictor import TFPredictor
        from document_processing import cancellation
        from document_processing.docling_adapter.converters import _check_between_tables

        with patch.object(TFPredictor, "multi_table_predict", lambda *_: "read"):
            _check_between_tables()
            _check_between_tables()
            self.assertEqual(TFPredictor.multi_table_predict(None), "read")
            try:
                cancellation.start(None, 1e-9)
            except cancellation.ParseTooSlow:
                pass
            with self.assertRaises(cancellation.ParseTooSlow):
                TFPredictor.multi_table_predict(None)
            cancellation.finish()


class ChartWithoutKeysTest(unittest.TestCase):
    """A chart that nothing could read keeps the names OCR found inside it, never a number without its name."""

    def setUp(self):
        def cell(text, left, top):
            return SimpleNamespace(text=text, to_bounding_box=lambda: BoundingBox(l=left, r=left + 10, t=top, b=top + 10))

        clusters = [SimpleNamespace(cells=[cell("Kho Huế", 60, 90), cell("287", 60, 40), cell("Ngoài biểu đồ", 60, 300)]),
                    SimpleNamespace(cells=[cell("287", 60, 40)])]  # the same word found by an overlapping region
        self.pages = [SimpleNamespace(page_no=number, predictions=SimpleNamespace(layout=SimpleNamespace(clusters=found)))
                      for number, found in ((1, []), (2, clusters))]
        self.chart = {"page_no": 2, "bbox": [50, 30, 200, 120], "text": "", "model": "x"}
        self.words = "Biểu đồ này chưa đọc được số liệu, hãy mở tài liệu gốc để xem. Chữ trong biểu đồ: Kho Huế"

    def test_only_an_unread_chart_gets_its_words_and_says_what_is_unknown(self):
        from document_processing.docling_adapter.chart_recognition import keep_ocr_text

        charts = [self.chart, {**self.chart, "text": "A | 1"}, {**self.chart, "input": "disabled_chart_recognition"},
                  {**self.chart, "page_no": 1}]
        keep_ocr_text(charts, self.pages)
        self.assertEqual([chart["text"] for chart in charts], [self.words, "A | 1", "", ""])
        self.assertEqual(self.chart["text_refinement"], "ocr_lines_only")

    def test_a_table_read_on_this_computer_gets_the_names_as_ocr_spells_them(self):
        from document_processing.docling_adapter.chart_recognition import keep_ocr_text

        chart = {**self.chart, "text": "Kho | Value\nKho Hue | 287", "text_refinement": "local_only"}
        keep_ocr_text([chart], self.pages)
        self.assertEqual(chart["text"], "Kho | Value\nKho Hue | 287\nChữ trong biểu đồ: Kho Huế")

    def test_a_pdf_with_a_text_layer_is_read_with_ocr_on_the_chart_page_only(self):
        from document_processing.docling_adapter import processor

        asked = []

        def convert(_path, page_range):
            asked.append(page_range)
            return SimpleNamespace(pages=self.pages)

        reader = processor.DoclingProcessor({})
        with patch.object(processor, "get_converter", return_value=SimpleNamespace(convert=convert)), \
                patch.object(reader, "_pipeline_options"):
            reader._read_charts_with_ocr([self.chart, {**self.chart, "page_no": 5, "text": "A | 1"}], None, b"%PDF-")
            reader._read_charts_with_ocr([{**self.chart, "text": "A | 1"}], None, b"%PDF-")
        self.assertEqual(asked, [(2, 2)])
        self.assertEqual(self.chart["text"], self.words)


if __name__ == "__main__":
    unittest.main()
