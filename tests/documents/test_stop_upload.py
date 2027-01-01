"""A wrong file can be stopped while it is being read."""

import ast
import base64
import os
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException

from app import main
from core.database.pdf_job_repository import PdfJobRepository
from core.services import runtime
from document_processing import cancellation


def job(**changes):
    return {"result": None, "pages_processed": 8, "page_count": 51, "processing_status": "processing",
            "storage_path": "a/b.pdf", **changes}


@pytest.mark.parametrize("state, deleted", [
    (job(), True), (job(pages_processed=51, processing_status="failed"), True),
    (job(pages_processed=51), False), (job(result={"processing_status": "ready"}), False), (None, False),
])
def test_only_a_file_still_being_read_or_failed_is_deleted(state, deleted):
    connection = MagicMock()
    repository = PdfJobRepository(connection)
    with patch.object(repository, "get", return_value=state):
        assert repository.stop("U", "owner", False) == ("a/b.pdf" if deleted else None)
    ran = [call.args[0] for call in connection.cursor.return_value.__enter__.return_value.execute.call_args_list]
    assert "FOR UPDATE" in ran[0]
    assert any("DELETE FROM public.documents" in sql for sql in ran) is deleted


def stop(jobs, post):
    @contextmanager
    def opened():
        yield jobs

    storage = MagicMock()
    with (patch.object(main, "_require_same_origin"), patch.object(main, "pdf_jobs", opened),
          patch.object(main, "post_internal_service", post), patch.object(main, "_storage_client", return_value=(storage, "b")),
          patch.dict(os.environ, {"DOCUMENT_PROCESSING_URL": "http://parser.test"})):
        return main.stop_pdf_job("U", MagicMock(), {"sub": "owner", "role": "user"}), storage


def test_stopping_works_even_when_the_parser_does_not_answer():
    jobs = MagicMock()
    jobs.stop.return_value = "a/b.pdf"
    result, storage = stop(jobs, MagicMock(side_effect=RuntimeError("busy")))
    assert result == {"document_id": "U", "stopped": True}
    jobs.stop.assert_called_once_with("U", "owner", False)
    storage.storage.from_.return_value.remove.assert_called_once_with(["a/b.pdf"])


def test_a_file_being_added_or_of_someone_else_is_left_alone():
    jobs, post = MagicMock(), MagicMock()
    jobs.stop.return_value = None
    with pytest.raises(HTTPException) as late:
        stop(jobs, post)
    jobs.get.return_value = None
    with pytest.raises(HTTPException) as missing:
        stop(jobs, post)
    assert (late.value.status_code, missing.value.status_code) == (409, 404)
    post.assert_not_called()


def test_the_parser_leaves_a_stopped_file_and_reads_the_next_one():
    def read(name, *_):
        if name == "wrong.pdf":
            runtime.stop_parse(runtime.Stop(document_id="wrong"))
        cancellation.check()
        return {"elements": []}

    def parse(name):
        return runtime.parse(runtime.Parse(filename=f"{name}.pdf", content=base64.b64encode(b"x").decode(),
                                           metadata={"document_id": name}, config={}))

    processor = MagicMock()
    processor.process.side_effect = read
    with (patch.dict(os.environ, {"SERVICE_KIND": "document-processing"}),
          patch("document_processing.document_processor.DocumentProcessor", return_value=processor)):
        for _ in range(2):  # stopped while it is read, then while it waits in the queue
            with pytest.raises(HTTPException) as stopped:
                parse("wrong")
            assert stopped.value.status_code == 409
        assert processor.process.call_count == 1
        assert parse("right") == {"elements": []}
    assert not runtime.LOCK.locked()


def test_model_images_start_without_the_parser_module():
    source = Path(runtime.__file__).read_text(encoding="utf-8")
    imports = [node for node in ast.parse(source).body if isinstance(node, ast.ImportFrom)]
    parser_modules = {node.module for node in imports if (node.module or "").startswith("document_processing")}
    assert parser_modules == {"document_processing.diagnostics"}  # the only one their Dockerfiles copy
