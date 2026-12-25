"""Word, Excel, text and image uploads run as a job, so the web proxy cannot cut a slow one off."""

import asyncio
import hashlib
import json
import time
from contextlib import contextmanager
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from fastapi import BackgroundTasks, HTTPException, UploadFile

from app import main, pdf_processing


def upload(job, wait=5):
    jobs = MagicMock()

    @contextmanager
    def opened():
        yield jobs

    async def run():
        ticks = 0
        with (
            patch.object(main, "_require_same_origin"), patch.object(main, "DocumentRepository"),
            patch.object(main, "_storage_client", return_value=(MagicMock(), "private")),
            patch.object(main, "PdfJobRepository") as repository, patch.object(main, "pdf_jobs", opened),
            patch.object(main, "process_pdf_job", job), patch.object(main, "UPLOAD_WAIT_SECONDS", wait),
        ):
            request = asyncio.create_task(main.upload_document(
                request=SimpleNamespace(url=SimpleNamespace(path="/api/documents/upload")),
                file=UploadFile(filename="note.txt", file=BytesIO(b"Some text")), title="Note",
                document_type="note", domain="general", fiscal_year=None, allowed_roles=["admin"],
                ocr_language="eng", background_tasks=BackgroundTasks(),
                user={"sub": "owner", "permissions": {"upload_documents", "classify_documents"}}))
            while not request.done():
                ticks += 1
                await asyncio.sleep(0.01)
            return request, ticks, repository.return_value.enqueue

    return *asyncio.run(run()), jobs


def test_fast_file_gets_its_direct_answer_and_others_are_served_meanwhile():
    def job(*_):
        time.sleep(0.3)
        return {"processing_status": "ready", "indexed_chunk_count": 1}
    request, ticks, enqueue, _ = upload(job)
    assert request.result()["processing_status"] == "ready"
    assert ticks > 5  # the event loop kept running
    assert enqueue.call_args.args[-2:] == (1, 1)


def test_slow_file_is_answered_before_the_proxy_gives_up():
    request, *_ = upload(lambda *_: time.sleep(0.3), wait=0.05)
    assert request.result().status_code == 202
    assert json.loads(request.result().body)["processing_status"] == "processing"


def test_unreadable_file_keeps_its_reason_and_leaves_no_job_to_retry():
    error = ValueError("No readable text was found in this file.")
    error.upload_stage = "prepare_passages"
    request, _, _, jobs = upload(lambda *_: error)
    with pytest.raises(HTTPException) as raised:
        request.result()
    assert raised.value.status_code == 422 and "No readable text" in raised.value.detail
    jobs.discard.assert_called_once()


def test_temporary_failure_can_be_retried():
    request, _, _, jobs = upload(lambda *_: RuntimeError("service down"))
    with pytest.raises(HTTPException) as raised:
        request.result()
    assert raised.value.status_code == 503
    jobs.discard.assert_not_called()


@pytest.mark.parametrize("already_parsed", [False, True])
def test_job_parses_a_file_once_and_finishes_it(already_parsed):
    parsed = {"elements": [{"text": "x"}], "tables": [], "page_sizes": {}}
    saved = [{"first_page": 1, "output": parsed}] if already_parsed else []
    jobs = MagicMock()
    jobs.claim.return_value = {
        "document_id": "U", "filename": "note.docx", "page_count": 1, "batch_size": 1,
        "pages_processed": int(already_parsed), "parser_config": {}, "document_metadata": {}, "storage_path": "p",
        "source_sha256": hashlib.sha256(b"data").hexdigest()}
    jobs.save_checkpoint.side_effect = lambda _, first, last, output: saved.append({"first_page": first, "output": output})
    jobs.checkpoints.side_effect = lambda _: saved

    @contextmanager
    def opened():
        yield jobs

    with (patch.object(pdf_processing, "pdf_jobs", opened), patch.object(pdf_processing, "post", return_value=parsed) as post,
          patch.dict("os.environ", {"DOCUMENT_PROCESSING_URL": "http://parser.test"})):
        result = pdf_processing.process_pdf_job("U", 1, lambda _: b"data", lambda _job, output, _c: {"got": output})
    assert result == {"got": parsed}
    assert post.call_count == (0 if already_parsed else 1)
    jobs.complete.assert_called_once()
    jobs.fail.assert_not_called()
