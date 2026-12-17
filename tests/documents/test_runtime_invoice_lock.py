import base64
import os
import sys
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import Mock, patch
from fastapi import HTTPException

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from core.services.runtime import FAST_PDF_LOCK, LOCK, Parse, _invoice_provider_is_remote, parse


class InvoiceRuntimeLockTest(unittest.TestCase):
    def _body(self, provider, **config):
        return Parse(
            filename="invoice.pdf",
            content=base64.b64encode(b"%PDF test").decode("ascii"),
            config={"intent": "invoice", "invoice_provider": provider, **config},
        )

    def test_remote_provider_selection_excludes_local_modal_fallback(self):
        self.assertTrue(_invoice_provider_is_remote({"invoice_provider": "gemini"}))
        self.assertTrue(_invoice_provider_is_remote({"invoice_provider": "groq"}))
        with patch.dict(os.environ, {"DOCUMENT_PROCESSING_INVOICE_MODAL_URL": ""}):
            self.assertTrue(_invoice_provider_is_remote({
                "invoice_provider": "modal", "invoice_modal_url": "https://modal.example/run",
            }))
            self.assertFalse(_invoice_provider_is_remote({"invoice_provider": "modal"}))
        self.assertFalse(_invoice_provider_is_remote({"invoice_provider": "local"}))

    def test_remote_provider_does_not_hold_parser_lock_for_extraction(self):
        processor = Mock()

        def process(*args, **kwargs):
            parser_lock = kwargs["invoice_docling_lock"]
            self.assertIs(parser_lock, LOCK)
            self.assertTrue(parser_lock.acquire(blocking=False))
            parser_lock.release()
            kwargs["on_invoice_docling_lock_wait"](2.5)
            return {"elements": [], "tables": []}

        processor.process.side_effect = process
        with (
            patch.dict(os.environ, {
                "SERVICE_KIND": "document-processing",
                "INTERNAL_SERVICE_TOKEN": "test-token",
            }),
            patch("document_processing.document_processor.DocumentProcessor", return_value=processor),
        ):
            result = parse(self._body("gemini"))

        self.assertEqual(result["elements"], [])
        self.assertFalse(LOCK.locked())

    def test_local_modal_fallback_keeps_parser_lock_for_extraction(self):
        processor = Mock()
        processor.process.side_effect = lambda *args, **kwargs: (
            {"elements": [], "tables": []} if LOCK.locked()
            else self.fail("local invoice inference did not retain the parser lock")
        )
        with (
            patch.dict(os.environ, {
                "SERVICE_KIND": "document-processing",
                "INTERNAL_SERVICE_TOKEN": "test-token",
                "DOCUMENT_PROCESSING_INVOICE_PROVIDER": "modal",
                "DOCUMENT_PROCESSING_INVOICE_MODAL_URL": "",
            }),
            patch("document_processing.document_processor.DocumentProcessor", return_value=processor),
        ):
            result = parse(self._body("modal"))

        self.assertEqual(result["elements"], [])
        self.assertFalse(LOCK.locked())

    def test_quick_pdf_completes_while_the_standard_pdf_lock_is_held(self):
        body = Parse(
            filename="scanned.pdf",
            content=base64.b64encode(b"%PDF test").decode("ascii"),
            config={"parser_engine": "fast_pdf"},
        )
        processor = Mock()

        def process(*args):
            self.assertTrue(LOCK.locked())
            self.assertTrue(FAST_PDF_LOCK.locked())
            return {"elements": [{"text": "First quick chunk"}]}

        processor.process.side_effect = process
        with (
            patch.dict(os.environ, {"SERVICE_KIND": "document-processing"}),
            patch("document_processing.document_processor.DocumentProcessor", return_value=processor),
            ThreadPoolExecutor(max_workers=1) as executor,
        ):
            with LOCK:
                result = executor.submit(parse, body).result(timeout=2)
        self.assertEqual(result["elements"], [{"text": "First quick chunk"}])
        self.assertFalse(FAST_PDF_LOCK.locked())

    def test_dedicated_fast_pdf_service_rejects_regular_parsing(self):
        with patch.dict(os.environ, {"SERVICE_KIND": "fast-pdf"}):
            with self.assertRaises(HTTPException) as error:
                parse(self._body("gemini"))
        self.assertEqual(error.exception.status_code, 404)


if __name__ == "__main__":
    unittest.main()
