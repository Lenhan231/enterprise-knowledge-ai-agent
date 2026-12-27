import sys
import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from PIL import Image

from document_processing.docling_adapter.scanned import embedded_images


class Picture:
    def __init__(self, shade):
        self.image = Image.new("RGB", (4, 4), (shade, 0, 0))

    def get_image(self, _document):
        return self.image


class EmbeddedImageBudgetTest(unittest.TestCase):
    def read(self, clock):
        pictures = [Picture(shade) for shade in range(17)]
        converter = MagicMock()
        converter.return_value.convert.return_value = SimpleNamespace(status="success")
        with (
            patch.object(embedded_images.time, "monotonic", side_effect=clock),
            patch.dict(sys.modules, {"document_processing.docling_adapter.result_mapper": SimpleNamespace(
                map_result=lambda *_args: {"elements": [], "tables": []})}),
        ):
            return embedded_images.process_embedded_images(
                result=SimpleNamespace(document=SimpleNamespace(iterate_items=lambda: [(p, 0) for p in pictures])),
                source_format="docx", formats_to_scan={"docx"}, picture_item_type=Picture,
                pipeline_options=MagicMock(), input_format=MagicMock(), pdf_format_option=MagicMock(),
                document_converter=converter, processor_config={}, table_item_type=object,
                ocr_enabled=True, docling_version=None,
            )

    def test_reads_every_picture_within_the_budget(self):
        self.assertEqual(len(self.read([0, 0, 1, 2])), 17)

    def test_keeps_finished_pictures_when_time_is_up(self):
        with self.assertLogs(embedded_images.__name__, "WARNING") as logs:
            self.assertEqual(len(self.read([0, 0, embedded_images.PICTURE_OCR_SECONDS])), 8)
        self.assertIn("9 of 17", logs.output[0])


if __name__ == "__main__":
    unittest.main()
