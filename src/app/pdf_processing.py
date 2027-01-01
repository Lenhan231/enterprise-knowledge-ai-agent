"""Parse large PDF uploads in bounded ranges that can be resumed from PostgreSQL."""

import base64
import hashlib
import json
import logging
import os
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO

import fitz

from app.picture_text import add_picture_text, read_words
from core.database.pdf_job_repository import pdf_jobs
from core.services.client import post

PDF_BATCH_SIZE = 8
FAST_PDF_BATCH_SIZE = 3
# Pages full of dense tables can take over a minute each. Past this time the parser gives a range up and it is sent
# again in halves, so the file still finishes. A single page has no limit of its own.
PDF_BATCH_MAX_SECONDS = 420
logger = logging.getLogger("uvicorn.error").getChild(__name__)


def document_processing_url(fast_pdf=False):
    quick_url = os.getenv("FAST_PDF_PROCESSING_URL") if fast_pdf else None
    return quick_url or os.getenv("DOCUMENT_PROCESSING_URL")


def pdf_page_count(content: bytes) -> int:
    try:
        with fitz.open(stream=content, filetype="pdf") as source:
            return source.page_count if not source.needs_pass else 0
    except (fitz.FileDataError, fitz.EmptyFileError):
        # Let the regular parser report invalid PDFs through its existing error path.
        return 0


# A page goes to OCR only when PyMuPDF finds too little usable text on it: fewer than this many characters, or a
# scan image covering at least half the page, or a broken text layer (replacement characters).
NATIVE_TEXT_MIN_CHARS = int(os.getenv("PDF_NATIVE_TEXT_MIN_CHARS", "200"))


def native_text_pages(source):
    """1-based numbers of pages whose embedded text layer is good enough to skip OCR."""
    pages = set()
    for number, page in enumerate(source, 1):
        text = page.get_text().strip()
        if len(text) < NATIVE_TEXT_MIN_CHARS or text.count("\ufffd") > 0.01 * len(text):
            continue
        if any(fitz.Rect(image["bbox"]).get_area() >= 0.5 * page.rect.get_area() for image in page.get_image_info()):
            continue
        pages.add(number)
    return pages


def _typed_batches(page_count, batch_size, native, start=1):
    """Page batches that never mix text-layer pages with pages that need OCR."""
    first = start
    while first <= page_count:
        kind = first in native
        last = first
        while last < page_count and last + 1 - first < batch_size and ((last + 1) in native) == kind:
            last += 1
        yield first, last, kind
        first = last + 1


def _parse_range(source, job, first_page, last_page, url, native=False):
    with fitz.open() as batch:
        batch.insert_pdf(source, from_page=first_page - 1, to_page=last_page - 1)
        content = batch.tobytes(garbage=3, deflate=True)
    result = post(url, "/parse", {
        "filename": job["filename"],
        "content": base64.b64encode(content).decode("ascii"),
        "metadata": job["document_metadata"],
        "config": {**job["parser_config"], "require_complete_pdf": True, **({"pdf_native_text": True} if native else {}),
                   **({"max_seconds": PDF_BATCH_MAX_SECONDS} if last_page > first_page else {})},
    }, timeout=int(os.getenv("DOCUMENT_PROCESSING_TIMEOUT_SECONDS", "1200")))  # includes waiting for other files
    expected_pages = set(range(1, last_page - first_page + 2))
    if {int(page) for page in result.get("page_sizes", {})} != expected_pages:
        raise ValueError("Parser did not return every page in the requested range")
    return result


def _parse_file(job, content, url):
    """Word, PowerPoint, Excel, text and image files are parsed whole, as a job with one step."""
    def parse(filename, body, config):
        return post(url, "/parse", {
            "filename": filename,
            "content": base64.b64encode(body).decode("ascii"),
            "metadata": job["document_metadata"],
            "config": config,
        }, timeout=int(os.getenv("DOCUMENT_PROCESSING_TIMEOUT_SECONDS", "600")))

    # Pictures can be taken out of the zipped Office formats only; the parser reads those of older files itself.
    describe = bool(job["parser_config"].get("vision_captioning")) and zipfile.is_zipfile(BytesIO(content))
    config = {**job["parser_config"], "vision_captioning": describe}
    parsed = parse(job["filename"], content, config)
    if describe:
        add_picture_text(parsed, content, lambda png: "\n".join(
            str(element.get("text") or "") for element in parse("picture.png", png, config)["elements"]).strip() or read_words(png))
    return parsed


def _shift_page(item, offset):
    if isinstance(item.get("page_number"), int):
        item["page_number"] += offset


def _pdf_batches(page_count, batch_size, fast_pdf, start=1):
    if fast_pdf and start == 1:
        yield 1, 1
        start = 2
    for first_page in range(start, page_count + 1, batch_size):
        yield first_page, min(first_page + batch_size - 1, page_count)


def merge_checkpoints(checkpoints, page_count):
    """Restore original page numbers, references, and reading order."""
    elements, tables = [], []
    page_sizes, metadata = {}, {}
    section_path = []
    diagnostic_lists = ("ocr_cleanup", "ocr_routing_diagnostics", "ocr_orientation_diagnostics")
    next_page = 1
    for row in checkpoints:
        output = row["output"]
        batch_page_sizes = output["page_sizes"]
        local_pages = {int(page) for page in batch_page_sizes}
        if row["first_page"] != next_page or not local_pages or (
            local_pages != set(range(1, len(batch_page_sizes) + 1))
        ):
            raise ValueError("PDF checkpoint sequence is incomplete")
        offset = next_page - 1
        next_page += len(batch_page_sizes)
        batch_metadata = output["metadata"]
        if not metadata:
            metadata.update({key: value for key, value in batch_metadata.items()
                             if key not in (*diagnostic_lists, "table_dash_recovery")})
        page_sizes.update({str(int(page) + offset): size for page, size in batch_page_sizes.items()})
        for key in diagnostic_lists:
            for entry in batch_metadata.get(key, []):
                _shift_page(entry, offset)
                metadata.setdefault(key, []).append(entry)
        for page, cells in batch_metadata.get("table_dash_recovery", {}).items():
            metadata.setdefault("table_dash_recovery", {})[str(int(page) + offset)] = cells

        table_offset = len(tables)
        batch_tables = output["tables"]
        for item in [*output["elements"], *batch_tables]:
            _shift_page(item, offset)
            item_metadata = item.setdefault("metadata", {})
            _shift_page(item_metadata, offset)
            item_metadata["page_count"] = page_count
        for element in output["elements"]:
            item_metadata = element["metadata"]
            if item_metadata.get("element_type") == "title" and element.get("text"):
                heading = element["text"]
                section_path = (section_path[:1] + [heading]
                                if item_metadata.get("docling_label") == "section_header" else [heading])
            if "section_path" in item_metadata:
                item_metadata.update(section_path=list(section_path),
                                     section_title=section_path[-1] if section_path else None,
                                     heading_level=min(len(section_path), 2) or None)
            if "table_ref" in element:
                element["table_ref"] += table_offset
            elements.append(element)
        tables.extend(batch_tables)

    if len(page_sizes) != page_count:
        raise ValueError("Merged parser output has incomplete page coverage")
    metadata["page_count"] = page_count
    return {"elements": elements, "tables": tables, "metadata": metadata, "page_sizes": page_sizes}


def _warm_safely(warm, job, partial):
    try:
        warm(job, partial)
    except Exception:
        logger.exception("PDF_WARM_FAILED %s", job.get("document_id"))


def process_pdf_job(document_id, attempt, read_source, finish_upload, warm=None):
    """Parse a PDF in page batches. `warm(job, partial_parsed)`, when given, runs in a background thread after
    each non-final batch so chunking and embedding of finished articles overlap the next batch's OCR.

    Returns the finished document, or the error that stopped it, for an upload request still waiting for it."""
    warmer = ThreadPoolExecutor(max_workers=1) if warm else None
    try:
        with pdf_jobs() as jobs:
            job = jobs.claim(document_id, attempt)
            if job is None:
                return
            first_page = None
            last_page = None
            batch_started = None
            try:
                page_count, batch_size = job["page_count"], job["batch_size"]
                is_pdf = job["filename"].lower().endswith(".pdf")
                fast_pdf = job["parser_config"].get("parser_engine") == "fast_pdf"
                if not fast_pdf:
                    batch_size = min(batch_size, PDF_BATCH_SIZE)
                if job["pages_processed"] < page_count:
                    first_page = job["pages_processed"] + 1
                    url = document_processing_url(fast_pdf)
                    if not url:
                        raise RuntimeError("DOCUMENT_PROCESSING_URL is required")
                    content = read_source(job["storage_path"])
                    if hashlib.sha256(content).hexdigest() != job["source_sha256"]:
                        raise RuntimeError("The stored file differs from the original upload")
                if not is_pdf:
                    if not job["pages_processed"]:
                        jobs.save_checkpoint(document_id, 1, 1, _parse_file(job, content, url))
                elif job["pages_processed"] < page_count:
                    with fitz.open(stream=content, filetype="pdf") as source:
                        native = set() if fast_pdf else native_text_pages(source)
                        logger.info("PDF_ROUTING %s", json.dumps({"document_id": document_id, "text_layer_pages": len(native),
                                                                   "ocr_pages": page_count - len(native)}))
                        while first_page <= page_count:
                            first_page, last_page, native_batch = next(
                                ((a, b, False) for a, b in _pdf_batches(page_count, batch_size, True, first_page))
                                if fast_pdf else _typed_batches(page_count, batch_size, native, first_page))
                            batch_started = time.perf_counter()
                            batch_context = {
                                "document_id": document_id,
                                "attempt": attempt,
                                "first_page": first_page,
                                "last_page": last_page,
                            }
                            logger.info("PDF_BATCH_STARTED %s", json.dumps(
                                batch_context, separators=(",", ":"),
                            ))
                            try:
                                result = _parse_range(source, job, first_page, last_page, url, native_batch)
                            except RuntimeError as error:
                                if last_page == first_page or getattr(error.__cause__, "code", None) != 504:
                                    raise
                                batch_size = (last_page - first_page + 1) // 2
                                logger.warning("PDF_BATCH_TOO_SLOW %s", json.dumps({**batch_context, "next_batch_size": batch_size}))
                                continue
                            parsed_at = time.perf_counter()
                            jobs.save_checkpoint(document_id, first_page, last_page, result)
                            saved_at = time.perf_counter()
                            if warmer is not None and last_page < page_count:
                                try:
                                    partial = merge_checkpoints(jobs.checkpoints(document_id), last_page)
                                    warmer.submit(_warm_safely, warm, job, partial)
                                except Exception:
                                    logger.exception("PDF_WARM_SKIPPED %s", document_id)
                            logger.info("PDF_BATCH_SAVED %s", json.dumps({
                                **batch_context,
                                "pages": last_page - first_page + 1,
                                "parse_elapsed_ms": round((parsed_at - batch_started) * 1000, 2),
                                "checkpoint_elapsed_ms": round((saved_at - parsed_at) * 1000, 2),
                                "elapsed_ms": round((saved_at - batch_started) * 1000, 2),
                                "pages_processed": last_page,
                            }, separators=(",", ":")))
                            batch_started = None
                            first_page = last_page + 1
                first_page = None
                last_page = None
                if warmer is not None:
                    warmer.shutdown(wait=True)  # finished warm-ups must land before finalization reads the cache
                checkpoints = jobs.checkpoints(document_id)
                parsed = merge_checkpoints(checkpoints, page_count) if is_pdf else checkpoints[0]["output"]
                result = finish_upload(job, parsed, jobs.connection)
                jobs.complete(document_id, result)
                return result
            except Exception as error:
                logger.exception("PDF_JOB_FAILED %s", json.dumps({
                    "document_id": document_id,
                    "attempt": attempt,
                    "first_page": first_page,
                    "last_page": last_page,
                    "elapsed_ms": round((time.perf_counter() - batch_started) * 1000, 2)
                    if batch_started is not None else None,
                }, separators=(",", ":")))
                jobs.fail(document_id, first_page)
                return error
    except Exception as error:
        logger.exception("Could not start or update PDF processing job %s", document_id)
        return error
