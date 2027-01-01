"""Pages that take too long to read together are sent again in smaller ranges, so the file still finishes."""

import base64
import hashlib
from contextlib import contextmanager
from unittest.mock import MagicMock, patch
from urllib.error import HTTPError

import fitz
import pytest
from fastapi import HTTPException

from app import pdf_processing
from core.services import runtime
from document_processing import cancellation


def read(page_count, answer):
    """Run a job whose parser is `answer(first page text, page count)`; return the ranges sent, and the jobs."""
    with fitz.open() as pdf:
        for number in range(1, page_count + 1):
            pdf.new_page().insert_text((70, 70), f"P{number}")
        content = pdf.tobytes()
    saved, sent, jobs = [], [], MagicMock()
    jobs.claim.return_value = {
        "document_id": "D", "filename": "a.pdf", "page_count": page_count, "pages_processed": 0, "batch_size": 8,
        "storage_path": "s", "source_sha256": hashlib.sha256(content).hexdigest(), "document_metadata": {},
        "parser_config": {}}
    jobs.save_checkpoint.side_effect = lambda _, first, last, output: saved.append({"first_page": first, "output": output})
    jobs.checkpoints.side_effect = lambda _: saved

    def post(url, path, payload, timeout):
        with fitz.open(stream=base64.b64decode(payload["content"]), filetype="pdf") as part:
            texts = [page.get_text().strip() for page in part]
        sent.append((texts[0], len(texts), payload["config"].get("max_seconds")))
        answer(*sent[-1][:2])
        return {"page_sizes": {str(n): {} for n in range(1, len(texts) + 1)}, "metadata": {}, "tables": [],
                "elements": [{"text": text, "page_number": n, "metadata": {}} for n, text in enumerate(texts, 1)]}

    @contextmanager
    def opened():
        yield jobs

    finish = MagicMock(return_value={"processing_status": "ready"})
    with patch.object(pdf_processing, "pdf_jobs", opened), patch.object(pdf_processing, "post", post), \
         patch.object(pdf_processing, "document_processing_url", return_value="http://parser.test"):
        result = pdf_processing.process_pdf_job("D", 1, lambda _: content, finish)
    return sent, result, finish, jobs


def refuse(code):
    try:
        raise HTTPError("http://parser.test", code, "", {}, None)
    except HTTPError as error:
        raise RuntimeError("Internal backend service unavailable or invalid response") from error


def test_slow_pages_are_read_in_halves_and_keep_their_order():
    def answer(first, count):
        if count > 2:
            refuse(504)

    sent, result, finish, _ = read(9, answer)
    limit = pdf_processing.PDF_BATCH_MAX_SECONDS
    assert sent == [("P1", 8, limit), ("P1", 4, limit), ("P1", 2, limit), ("P3", 2, limit), ("P5", 2, limit),
                    ("P7", 2, limit), ("P9", 1, None)]
    assert result == {"processing_status": "ready"}
    elements = finish.call_args.args[1]["elements"]
    assert [(e["text"], e["page_number"]) for e in elements] == [(f"P{n}", n) for n in range(1, 10)]


def test_ordinary_files_are_still_read_eight_pages_at_a_time():
    sent, *_ = read(10, lambda first, count: None)
    assert [(first, count) for first, count, _ in sent] == [("P1", 8), ("P9", 2)]


def test_other_failures_and_a_slow_single_page_still_fail_the_job():
    for pages, code in ((8, 500), (1, 504)):
        sent, result, finish, jobs = read(pages, lambda first, count, code=code: refuse(code))
        assert len(sent) == 1 and isinstance(result, RuntimeError)
        finish.assert_not_called()
        jobs.fail.assert_called_once_with("D", 1)


def test_the_parser_gives_up_a_slow_range_and_reads_the_next_one():
    def process(*_):
        try:
            cancellation.check()
        except cancellation.ParseTooSlow as error:
            raise RuntimeError("Docling conversion failed") from error  # how Docling reports a stopped page
        return {"elements": []}

    def parse(**config):
        return runtime.parse(runtime.Parse(filename="a.pdf", content=base64.b64encode(b"x").decode(),
                                           metadata={"document_id": "D"}, config=config))

    with patch.dict("os.environ", {"SERVICE_KIND": "document-processing"}), \
         patch("document_processing.document_processor.DocumentProcessor") as processor:
        processor.return_value.process.side_effect = process
        with pytest.raises(HTTPException) as slow:
            parse(max_seconds=-1)
        assert slow.value.status_code == 504
        assert parse(max_seconds=60) == parse() == {"elements": []}
