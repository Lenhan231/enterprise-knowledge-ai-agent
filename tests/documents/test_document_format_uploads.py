"""Exercise format validation, persistence handoff, and Upload Test previews."""

import asyncio
import base64
from io import BytesIO
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, MagicMock, patch
from zipfile import ZipFile

import fitz
from fastapi import BackgroundTasks, HTTPException, UploadFile
from PIL import Image


sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from app import main, upload_test
from app.pdf_processing import _pdf_batches, document_processing_url, merge_checkpoints
from core.chunking.processor import ChunkingProcessor
from document_processing.document_processor import DocumentProcessor
from document_processing.formats import unreadable_reason


class DocumentFormatUploadTest(unittest.IsolatedAsyncioTestCase):
    def test_standard_cpu_pdf_uses_adaptive_ocr_batches_without_overriding_pins(self):
        parser = MagicMock()
        parser.return_value.process.return_value = {"elements": [], "tables": []}
        module = "document_processing.docling_adapter.processor"
        with (
            patch.dict("os.environ", {"DOCUMENT_PROCESSING_URL": ""}),
            patch.dict(sys.modules, {module: SimpleNamespace(DoclingProcessor=parser)}),
        ):
            DocumentProcessor({}).process("report.pdf", b"%PDF", {})
            self.assertIsNone(parser.call_args.args[0]["docling_vietocr_batch_size"])
            self.assertEqual(parser.call_args.args[0]["docling_layout_model_name"], "PP-DocLayout-M")
            DocumentProcessor({}).process("report.docx", b"PK", {})
            self.assertEqual(parser.call_args.args[0]["docling_layout_model_name"], "PP-DocLayout-M")
            DocumentProcessor({"docling_vietocr_batch_size": 16}).process("report.pdf", b"%PDF", {})
            self.assertEqual(parser.call_args.args[0]["docling_vietocr_batch_size"], 16)
            DocumentProcessor({"docling_layout_model_name": "PP-DocLayoutV3"}).process("report.pdf", b"%PDF", {})
            self.assertEqual(parser.call_args.args[0]["docling_layout_model_name"], "PP-DocLayoutV3")
            DocumentProcessor({"docling_device": "cuda"}).process("report.pdf", b"%PDF", {})
            self.assertNotIn("docling_vietocr_batch_size", parser.call_args.args[0])

    def test_quick_pdf_uses_its_own_service_when_configured(self):
        with patch.dict("os.environ", {
            "FAST_PDF_PROCESSING_URL": "http://fast-pdf.test",
            "DOCUMENT_PROCESSING_URL": "http://docling.test",
        }):
            self.assertEqual(document_processing_url(fast_pdf=True), "http://fast-pdf.test")
            self.assertEqual(document_processing_url(), "http://docling.test")

    async def test_quick_pdf_handoff_queues_small_batches(self):
        with fitz.open() as pdf:
            pdf.new_page().insert_text((70, 70), "A source paragraph for chunk review.")
            source = pdf.tobytes()
        request = SimpleNamespace(url=SimpleNamespace(path="/api/documents/quick-pdf"))
        background = BackgroundTasks()
        with (
            patch.object(main, "_require_same_origin"),
            patch.object(main, "DocumentRepository"),
            patch.object(main, "_storage_client", return_value=(MagicMock(), "private")),
            patch.object(main, "PdfJobRepository") as jobs,
        ):
            response = await main.upload_document(
                request=request, file=UploadFile(filename="report.pdf", file=BytesIO(source)),
                title="Report", document_type="internal_report", domain="operations", fiscal_year=None,
                allowed_roles=["finance_analyst"], ocr_language="eng",
                background_tasks=background, user={"sub": "owner", "permissions": {"upload_documents", "classify_documents"}},
            )
        self.assertEqual(response.status_code, 202)
        queued = jobs.return_value.enqueue.call_args.args
        self.assertEqual(queued[3]["parser_engine"], "fast_pdf")
        self.assertEqual(queued[-3:], (True, 1, 3))
        self.assertEqual(background.tasks[0].func, main.process_pdf_job)

    async def test_unreadable_files_are_refused_with_a_reason_before_registration(self):
        def archive(name):
            buffer = BytesIO()
            with ZipFile(buffer, "w") as output:
                output.writestr(name, "x")
            return buffer.getvalue()

        with fitz.open() as pdf:
            pdf.new_page()
            blank = pdf.tobytes()
            pdf[0].insert_text((70, 70), "Leave policy")
            locked = pdf.tobytes(encryption=fitz.PDF_ENCRYPT_AES_256, user_pw="a", owner_pw="b")
            readable = pdf.tobytes()
        cases = (
            ("empty.txt", b" \n", "empty"), ("empty.pdf", b"", "empty"),
            ("noise.txt", b"a\0b", "binary"), ("blank.pdf", blank, "no text or images"),
            ("locked.pdf", locked, "password"), ("broken.pdf", b"%PDF-1.7 test", "damaged"),
            ("locked.docx", b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1rest", "password"),
            ("broken.docx", archive("word/document.xml")[:20], "damaged"),
        )
        for filename, content, reason in cases:
            with (
                self.subTest(filename=filename), patch.object(main, "_require_same_origin"),
                patch.object(main, "DocumentRepository") as documents,
                self.assertRaises(HTTPException) as raised,
            ):
                await main.upload_document(
                    request=None, file=UploadFile(filename=filename, file=BytesIO(content)),
                    title="File", document_type="internal_report", domain="operations",
                    allowed_roles=["admin"], ocr_language="eng", user={"sub": "owner"},
                )
            self.assertEqual(raised.exception.status_code, 422)
            self.assertIn(reason, raised.exception.detail)
            documents.assert_not_called()
        for content, suffix in ((readable, ".pdf"), (archive("word/document.xml"), ".docx"), ("chữ".encode("utf-16"), ".txt")):
            self.assertIsNone(unreadable_reason(content, suffix))

    async def test_quick_pdf_reads_native_and_scan_text_before_chunking(self):
        image = BytesIO()
        Image.new("RGB", (200, 200), "white").save(image, format="PNG")
        with fitz.open() as pdf:
            pdf.new_page().insert_text((70, 70), "Native text stays intact.")
            scan = pdf.new_page()
            scan.insert_image(scan.rect, stream=image.getvalue(), keep_proportion=False)
            scan.insert_text((70, 70), "Scan footer.")
            source = pdf.tobytes()
        with (
            patch.dict("os.environ", {"DOCUMENT_PROCESSING_URL": ""}),
            patch("document_processing.fast_pdf._tesseract_page", return_value="OCR text from the scan.") as ocr,
        ):
            parsed = DocumentProcessor({"parser_engine": "fast_pdf"}).process("report.pdf", source, {})
        self.assertEqual(ocr.call_count, 1)
        self.assertEqual(list(parsed["page_sizes"]), ["1", "2"])
        chunks = ChunkingProcessor().process(parsed)["chunks"]
        self.assertEqual([chunk["metadata"]["page_number"] for chunk in chunks], [1, 2])
        self.assertEqual([chunk["text"] for chunk in chunks], ["Native text stays intact.", "OCR text from the scan."])
        with (
            patch.dict("os.environ", {"DOCUMENT_PROCESSING_URL": ""}),
            patch("document_processing.fast_pdf._tesseract_page", return_value=""),
            patch("document_processing.fast_pdf._rapidocr_page", return_value="Fallback scan text."),
        ):
            parsed = DocumentProcessor({"parser_engine": "fast_pdf"}).process("report.pdf", source, {})
        self.assertEqual(parsed["elements"][1]["text"], "Fallback scan text.")

    async def test_quick_pdf_preview_preserves_original_page_number(self):
        with patch.object(main, "pdf_jobs") as jobs_context:
            jobs = jobs_context.return_value.__enter__.return_value
            jobs.get.return_value = {
                "processing_status": "processing", "result": None, "page_count": 12,
                "pages_processed": 6, "failed_page": None, "uploaded_by": "owner",
                "parser_config": {"parser_engine": "fast_pdf"},
            }
            jobs.first_text_checkpoint.return_value = {
                "first_page": 4, "output": {"elements": [
                    {"text": "This is the first passage available for review.", "metadata": {"page_number": 2}},
                ]},
            }
            result = main.get_pdf_job(
                "upload-1", include_preview=True,
                user={"sub": "owner", "role": "reader", "permissions": {"classify_documents"}},
            )
            self.assertEqual(result["preview_chunks"], [
                {"text": "This is the first passage available for review.", "page_number": 5},
            ])
            jobs.get.assert_called_once_with("upload-1", "owner", False)

    async def test_quick_pdf_chunks_require_ownership_even_for_an_admin(self):
        with patch.object(main, "pdf_jobs") as jobs_context:
            jobs = jobs_context.return_value.__enter__.return_value
            jobs.get.return_value = None
            with self.assertRaises(HTTPException) as error:
                main.get_quick_pdf_chunks(
                    "someone-elses-upload",
                    user={"sub": "demo-admin", "role": "admin", "permissions": {"classify_documents"}},
                )
            self.assertEqual(error.exception.status_code, 404)
            jobs.get.assert_called_once_with("someone-elses-upload", "demo-admin", is_admin=False)

    async def test_quick_pdf_saves_first_page_separately_and_merges_remaining_batches(self):
        batches = list(_pdf_batches(5, 3, True))
        self.assertEqual(batches, [(1, 1), (2, 4), (5, 5)])
        checkpoints = []
        for first, last in batches:
            checkpoints.append({
                "first_page": first,
                "output": {
                    "page_sizes": {str(page): {} for page in range(1, last - first + 2)},
                    "metadata": {},
                    "elements": [{"text": "First paragraph", "metadata": {"page_number": 1}}],
                    "tables": [],
                },
            })
        merged = merge_checkpoints(checkpoints, 5)
        self.assertEqual(list(merged["page_sizes"]), ["1", "2", "3", "4", "5"])
        self.assertEqual([e["metadata"]["page_number"] for e in merged["elements"]], [1, 2, 5])

    async def test_standard_pdf_retry_preserves_larger_legacy_checkpoint(self):
        self.assertEqual(list(_pdf_batches(27, 5, False, start=21)), [(21, 25), (26, 27)])
        checkpoints = [
            {"first_page": first, "output": {
                "page_sizes": {str(page): {} for page in range(1, count + 1)},
                "metadata": {}, "elements": [], "tables": [],
            }}
            for first, count in ((1, 20), (21, 5), (26, 2))
        ]
        self.assertEqual(len(merge_checkpoints(checkpoints, 27)["page_sizes"]), 27)
        with self.assertRaisesRegex(ValueError, "checkpoint sequence"):
            merge_checkpoints([checkpoints[0], checkpoints[2]], 27)

    async def upload(self, suffix, content, parsed):
        request = SimpleNamespace(url=SimpleNamespace(path="/api/documents/parser-handoff"))
        storage = MagicMock()
        with (
            patch.dict("os.environ", {"DOCUMENT_PROCESSING_URL": "http://parser.test"}),
            patch.object(main, "_require_same_origin"),
            patch.object(main, "DocumentRepository") as repository,
            patch.object(main, "_storage_client", return_value=(storage, "private")),
            patch.object(main, "post_internal_service", return_value=parsed) as parse,
            patch("core.database.document_processing_output_repository.DocumentProcessingOutputRepository"),
        ):
            result = await main.upload_document(
                request=request, file=UploadFile(filename=f"report{suffix}", file=BytesIO(content)),
                title="Report", document_type="internal_report", domain="operations", fiscal_year=None,
                allowed_roles=["finance_analyst"], ocr_language="eng", user={"sub": "owner"},
            )
        return result, storage.storage.from_.return_value.upload, parse, repository

    async def test_knowledge_upload_passes_original_bytes_with_matching_media_type(self):
        office_header = bytearray(512)
        office_header[:8] = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
        office_header[24:26] = (0x003E).to_bytes(2, "little")
        office_header[26:28] = (3).to_bytes(2, "little")
        office_header[28:30] = (0xFFFE).to_bytes(2, "little")
        office_header[30:32] = (9).to_bytes(2, "little")
        office_header[32:34] = (6).to_bytes(2, "little")
        office_header[44:48] = (1).to_bytes(4, "little")
        office_header[48:52] = (1).to_bytes(4, "little")
        office_header[56:60] = (4096).to_bytes(4, "little")
        office_header[60:64] = (0xFFFFFFFE).to_bytes(4, "little")
        office_header[68:72] = (0xFFFFFFFE).to_bytes(4, "little")
        office_header[76:80] = (0).to_bytes(4, "little")
        for offset in range(80, 512, 4):
            office_header[offset:offset + 4] = (0xFFFFFFFF).to_bytes(4, "little")
        office = bytes(office_header) + bytes(2 * 512)
        cases = (
            (".doc", office, "application/msword"),
            (".xls", office, "application/vnd.ms-excel"),
            (".ppt", office, "application/vnd.ms-powerpoint"),
            (".bmp", b"BM", "image/bmp"),
            (".gif", b"GIF89a", "image/gif"),
            (".heic", b"\0\0\0\x10ftypheic\0\0\0\0", "image/heic"),
            (".heif", b"\0\0\0\x10ftypmif1\0\0\0\0", "image/heif"),
            (".avif", b"\0\0\0\x10ftypavif\0\0\0\0", "image/avif"),
            (".webp", b"RIFF\0\0\0\0WEBP", "image/webp"),
            (".svg", b'<svg width="4" height="3"/>', "image/svg+xml"),
        )
        for suffix, content, mime_type in cases:
            with self.subTest(suffix=suffix):
                parsed = {"elements": [], "tables": [], "page_sizes": {"1": {}, "2": {}}}
                result, upload, parse, repository = await self.upload(suffix, content, parsed)
                self.assertEqual(result["processing_status"], "parsed")
                self.assertEqual(upload.call_args.args[1], content)
                self.assertEqual(upload.call_args.args[2]["content-type"], mime_type)
                self.assertEqual(parse.call_args.args[2]["content"], base64.b64encode(content).decode())
                self.assertEqual(repository.return_value.register_upload.call_args.args[0]["format"],
                                 suffix[1:].upper())
                if suffix == ".gif":
                    self.assertEqual(result["page_count"], 2)

    async def test_mislabeled_raster_is_rejected(self):
        with self.assertRaises(HTTPException) as error:
            await self.upload(".avif", b"GIF89a", {})
        self.assertEqual(error.exception.status_code, 415)

    async def test_truncated_legacy_office_is_rejected_before_storage(self):
        office_header = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + bytes(504)
        for suffix in (".doc", ".xls", ".ppt"):
            with self.subTest(suffix=suffix):
                request = SimpleNamespace(url=SimpleNamespace(path="/api/documents/parser-handoff"))
                storage = MagicMock()
                with (
                    patch.dict("os.environ", {"DOCUMENT_PROCESSING_URL": "http://parser.test"}),
                    patch.object(main, "_require_same_origin"),
                    patch.object(main, "DocumentRepository") as repository,
                    patch.object(main, "_storage_client", return_value=(storage, "private")),
                ):
                    with self.assertRaises(HTTPException) as error:
                        await main.upload_document(
                            request=request,
                            file=UploadFile(filename=f"truncated{suffix}", file=BytesIO(office_header)),
                            title="Truncated Office file", document_type="internal_report",
                            domain="operations", fiscal_year=None, allowed_roles=["finance_analyst"],
                            ocr_language="eng", user={"sub": "owner"},
                        )
                    self.assertEqual(error.exception.status_code, 415)
                    self.assertIn("invalid legacy Office header", error.exception.detail)
                    repository.return_value.register_upload.assert_not_called()
                    storage.storage.from_.return_value.upload.assert_not_called()

    async def test_upload_test_previews_both_animated_frames(self):
        buffer = BytesIO()
        Image.new("RGB", (12, 8), "red").save(
            buffer, format="WEBP", lossless=True, save_all=True,
            append_images=[Image.new("RGB", (12, 8), "blue")],
        )
        content = buffer.getvalue()
        with (
            patch.object(upload_test, "_require_same_origin"),
            patch.dict(upload_test._UPLOAD_TEST_JOBS, clear=True),
            patch.object(upload_test, "_run_upload_test_job", new_callable=AsyncMock) as job,
        ):
            result = await upload_test.create_upload_test(
                request=None, file=UploadFile(filename="scan.webp", file=BytesIO(content)),
                intent="document", docling_device="cpu", docling_ocr=True,
                docling_ocr_language="eng", docling_table_structure=True,
                docling_num_threads=2, user={"sub": "owner"},
            )
            await asyncio.gather(*tuple(upload_test._UPLOAD_TEST_TASKS))
        self.assertEqual(result["status"], "processing")
        args = job.call_args.args[1]
        self.assertEqual(args["content"], content)
        self.assertEqual(args["page_count"], 2)
        for index, color in enumerate(((255, 0, 0), (0, 0, 255))):
            with Image.open(BytesIO(args["page_previews"][index])) as preview:
                self.assertEqual(preview.getpixel((0, 0)), color)

    async def test_upload_test_logs_observed_pdf_pages_over_the_limit(self):
        import fitz

        with fitz.open() as pdf:
            for _ in range(51):
                pdf.new_page()
            content = pdf.tobytes()
        with (
            patch.object(upload_test, "_require_same_origin"),
            patch.object(upload_test, "_run_upload_test_job", new_callable=AsyncMock) as job,
            self.assertLogs("app.upload_test", level="ERROR") as logs,
            self.assertRaises(HTTPException) as error,
        ):
            await upload_test.create_upload_test(
                request=None, file=UploadFile(filename="private.pdf", file=BytesIO(content)),
                intent="document", docling_device="cpu", docling_ocr=True,
                docling_ocr_language="eng", docling_table_structure=True,
                docling_num_threads=2, user={"sub": "owner"},
            )
        self.assertEqual(error.exception.status_code, 422)
        self.assertIn("51 pages", error.exception.detail)
        job.assert_not_called()
        event, payload = logs.records[0].getMessage().split(" ", 1)
        self.assertEqual(event, "DOCUMENT_PROCESS_COMPONENT_ERROR")
        details = json.loads(payload)
        self.assertEqual(details["component"], "upload_test_page_previews")
        self.assertEqual(details["error_code"], "page_limit_exceeded")
        self.assertEqual((details["page_count"], details["page_limit"], details["count_unit"]), (51, 50, "pages"))
        self.assertNotIn("private.pdf", payload)

    def test_svg_original_is_served_as_an_attachment(self):
        storage = MagicMock()
        storage.storage.from_.return_value.download.return_value = b"<svg/>"
        with (
            patch.object(main, "DocumentRepository") as repository,
            patch.object(main, "_storage_client", return_value=(storage, "private")),
        ):
            repository.return_value.uploaded_source.return_value = {
                "title": "Report", "format": "SVG", "storage_path": "report.svg",
            }
            response = main._uploaded_source_response("document", {"role": "admin", "sub": "owner"})
        self.assertTrue(response.headers["content-disposition"].startswith("attachment"))
        self.assertEqual(response.headers["content-type"], "image/svg+xml")
