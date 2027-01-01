"""Private, single-purpose model and parser runtimes selected by SERVICE_KIND."""
import base64
import binascii
import json
import logging
import os
import secrets
import time
from contextlib import asynccontextmanager
from pathlib import Path
from queue import Queue
from typing import Literal
from threading import Lock, Thread

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

from document_processing.diagnostics import PageLimitExceeded, component_errors, document_log_context

LOCK = Lock()
FAST_PDF_LOCK = Lock()
logger = logging.getLogger(__name__)


def _invoice_provider_is_remote(config):
    provider = str(
        config.get("invoice_provider")
        or os.environ.get("DOCUMENT_PROCESSING_INVOICE_PROVIDER")
        or "modal"
    ).strip().lower()
    if provider in {"gemini", "groq"}:
        return True
    if provider == "modal":
        return bool(
            config.get("invoice_modal_url")
            or os.environ.get("DOCUMENT_PROCESSING_INVOICE_MODAL_URL")
        )
    return False


def authorize(request: Request):
    token = os.getenv("INTERNAL_SERVICE_TOKEN", "")
    if not token or not secrets.compare_digest(request.headers.get("authorization", ""), "Bearer " + token):
        raise HTTPException(401, "Internal service authentication required")


@asynccontextmanager
async def lifespan(app):
    if not os.getenv("INTERNAL_SERVICE_TOKEN"):
        raise RuntimeError("INTERNAL_SERVICE_TOKEN is required")
    kind = os.environ["SERVICE_KIND"]
    retrieval_service = None
    logger.info("Loading %s models before accepting requests", kind)
    if kind == "embeddings":
        from core.embeddings.embedding_service import _shared_backend
        from core.embeddings.settings import DEFAULT_EMBEDDING_MODEL
        app.state.encoder = _shared_backend(DEFAULT_EMBEDDING_MODEL, "local")
    elif kind == "reranker":
        from core.retrieval.reranker import _load_model
        app.state.encoder = _load_model()
    elif kind == "document-processing":
        from document_processing.docling_adapter.processor import DoclingProcessor
        DoclingProcessor({}).preload()
    elif kind == "retrieval":
        from core.retrieval.retrieval_service import RetrievalService
        retrieval_service = RetrievalService()
        app.state.retrieval_service = retrieval_service
    elif kind != "fast-pdf":
        raise RuntimeError("Unsupported SERVICE_KIND")
    logger.info("%s models ready", kind)
    try:
        yield
    finally:
        if retrieval_service is not None:
            retrieval_service.close()


app = FastAPI(lifespan=lifespan, dependencies=[Depends(authorize)])


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/usage")
def service_usage():
    from core.services.usage import usage
    return usage()


class Texts(BaseModel):
    texts: list[str] = Field(min_length=1, max_length=300)
    model_name: str | None = Field(default=None, max_length=255)
    query: str = Field(default="", max_length=32768)
    maxp: bool = False


class Retrieve(BaseModel):
    query: str = Field(min_length=1, max_length=4000)
    top_k: int = Field(default=5, ge=1, le=100)
    company: str | None = Field(default=None, max_length=255)
    roles: list[str] = Field(min_length=1, max_length=16)
    method: Literal["dense", "bm25", "hybrid", "parent", "translated_hybrid", "translated_hybrid_rerank", "dense_rerank"] = "dense_rerank"
    dense_weight: float = Field(default=1.0, ge=0)
    bm25_weight: float = Field(default=2.0, ge=0)
    rrf_k: int = Field(default=60, ge=1)
    document_ids: list[str] | None = Field(default=None, max_length=500)
    metadata_filter: dict | None = None
    query_language: Literal["auto", "en", "vn"] = "auto"
    document_languages: dict[str, str] | None = None
    candidates: int | None = Field(default=None, ge=1, le=100)
    bm25_share: int | None = Field(default=None, ge=1, le=99)
    embedding_model: str | None = Field(default=None, max_length=255)
    trace: bool = False


@app.post("/retrieve")
def retrieve(body: Retrieve, stream: bool = False):
    if os.getenv("SERVICE_KIND") != "retrieval":
        raise HTTPException(404)
    if not stream:
        return _run_retrieval(body, [])
    # NDJSON: one {"stage", "state", "elapsed_ms"} line per stage as it happens, then {"result"} or {"error"}.
    lines: Queue = Queue()
    events: list[dict] = []

    def notify(stage: str, state: str):
        line = {"stage": stage, "state": state}
        if state != "started" and events and events[-1]["stage"] == stage:
            line["elapsed_ms"] = events[-1]["elapsed_ms"]  # measure() records the event before notifying
        lines.put(line)

    def work():
        try:
            lines.put({"result": _run_retrieval(body, events, notify).model_dump(mode="json")})
        except Exception:
            logger.exception("Streaming retrieval failed")
            lines.put({"error": "Retrieval failed"})
        finally:
            lines.put(None)

    Thread(target=work, daemon=True).start()
    return StreamingResponse((json.dumps(line) + "\n" for line in iter(lines.get, None)),
                             media_type="application/x-ndjson")


def _run_retrieval(body: Retrieve, events: list[dict], notify=None):
    from core.latency import latency_events, stage_listener
    from core.retrieval.retrieval import RetrievalRequest
    from core.retrieval.retrieval import RetrievalResponse

    # Stage timings would otherwise stay in this process; the caller replays them (remote_service.py).
    token, listener_token = latency_events.set(events), stage_listener.set(notify)
    try:
        result = app.state.retrieval_service.retrieve(
            RetrievalRequest(query=body.query, top_k=body.top_k),
            company=body.company,
            roles=body.roles,
            method=body.method,
            dense_weight=body.dense_weight,
            bm25_weight=body.bm25_weight,
            rrf_k=body.rrf_k,
            document_ids=body.document_ids,
            metadata_filter=body.metadata_filter,
            query_language=body.query_language,
            document_languages=body.document_languages,
            **({"candidates": body.candidates} if body.candidates else {}),
            **({"bm25_share": body.bm25_share} if body.bm25_share else {}),
            **({"embedding_model": body.embedding_model} if body.embedding_model else {}),
            **({"trace": True} if body.trace else {}),
        )
    finally:
        latency_events.reset(token)
        stage_listener.reset(listener_token)
    response = RetrievalResponse.model_validate(result)
    response.retrieval_details["stage_events"] = events
    return response


@app.post("/embed")
def embed(body: Texts):
    if os.getenv("SERVICE_KIND") != "embeddings":
        raise HTTPException(404)
    if len(body.texts) > 32 or any(len(text) > 32768 for text in body.texts):
        raise HTTPException(413, "Embedding batch exceeds limit")
    from core.embeddings.settings import DEFAULT_EMBEDDING_MODEL, embedding_models
    encoder = app.state.encoder
    if body.model_name not in (None, DEFAULT_EMBEDDING_MODEL):
        if body.model_name not in embedding_models():
            raise HTTPException(409, "Embedding model does not match configured service")
        from core.embeddings.embedding_service import _shared_backend
        encoder = _shared_backend(body.model_name, "local")  # loaded on first use, then kept
    with LOCK:
        vectors = encoder.embed_documents(body.texts)
    return {"vectors": vectors}


@app.post("/rerank")
def rerank(body: Texts):
    if os.getenv("SERVICE_KIND") != "reranker":
        raise HTTPException(404)
    if any(len(text) > 131072 for text in body.texts):
        raise HTTPException(413, "Reranker text exceeds limit")
    import torch
    from core.retrieval.reranker import (
        MAX_LENGTH, MODEL_ID, MODELS, REVISION, SWITCHABLE, _load_model, maxp_pairs, maxp_scores,
    )
    encoder, (model_id, revision, max_length) = app.state.encoder, (MODEL_ID, REVISION, MAX_LENGTH)
    if body.model_name is not None and MODELS.get(body.model_name) != (model_id, revision, max_length):
        if body.model_name not in SWITCHABLE:
            raise HTTPException(409, "Unknown reranker model")
        encoder, (model_id, revision, max_length) = _load_model(body.model_name), MODELS[body.model_name]
    pairs, owner = [(body.query, text) for text in body.texts], list(range(len(body.texts)))
    if body.maxp:
        pairs, owner = maxp_pairs(encoder.tokenizer, max_length, body.query, body.texts)
    with LOCK:
        scores = encoder.predict(
            pairs, batch_size=4, show_progress_bar=False, convert_to_numpy=True, activation_fn=torch.nn.Identity())
    if body.maxp:
        scores = maxp_scores(owner, scores, len(body.texts))
    # The caller's own env does not say which model this service loaded, so report it.
    return {"scores": [float(score) for score in scores], "model": model_id, "revision": revision,
            "max_pair_tokens": max_length, "quantize": os.getenv("RERANKER_QUANTIZE", "")}


class Parse(BaseModel):
    filename: str = Field(min_length=1, max_length=255)
    content: str = Field(max_length=70 * 1024 * 1024)
    metadata: dict = Field(default_factory=dict)
    config: dict = Field(default_factory=dict)


@app.post("/docx-preview")
def docx_preview(body: Parse):
    if os.getenv("SERVICE_KIND") != "document-processing":
        raise HTTPException(404)
    from document_processing.legacy_office import render_docx_preview

    try:
        content = base64.b64decode(body.content, validate=True)
        if len(content) > 50 * 1024 * 1024:
            raise HTTPException(413, "Document exceeds 50 MiB")
        pdf = render_docx_preview(content)
    except ValueError as error:
        raise HTTPException(422, "Could not render DOCX preview") from error
    return {"pdf": base64.b64encode(pdf).decode("ascii")}


class Stop(BaseModel):
    document_id: str = Field(min_length=1, max_length=255)


@app.post("/parse/stop")
def stop_parse(body: Stop):
    if os.getenv("SERVICE_KIND") != "document-processing":
        raise HTTPException(404)
    from document_processing import cancellation  # only this image has the parser

    cancellation.stop(body.document_id)
    return {"document_id": body.document_id}


@app.post("/parse")
def parse(body: Parse):
    service_kind = os.getenv("SERVICE_KIND")
    intent = str(body.config.get("intent", "document")).strip().lower()
    fast_pdf = (
        intent == "document" and Path(body.filename).suffix.lower() == ".pdf"
        and body.config.get("parser_engine") == "fast_pdf"
    )
    if service_kind != "document-processing" and not (service_kind == "fast-pdf" and fast_pdf):
        raise HTTPException(404)
    from document_processing import cancellation  # not in the model images, which share this file

    request_started = time.perf_counter()
    timings_ms = {}
    invoice_id = body.metadata.get("invoice_id")
    source_format = str(body.metadata.get("format") or Path(body.filename).suffix.lstrip(".") or "unknown").lower()
    log_context = document_log_context(body.metadata, source_format=source_format)
    result_status = "failed"
    try:
        stage_started = time.perf_counter()
        with component_errors(logger, "base64_decode", **log_context):
            content = base64.b64decode(body.content, validate=True)
        timings_ms["base64_decode"] = round((time.perf_counter() - stage_started) * 1000, 2)
        if len(content) > 50 * 1024 * 1024:
            raise HTTPException(413, "Document exceeds 50 MiB")
        from document_processing.document_processor import DocumentProcessor
        processor = DocumentProcessor(body.config)
        remote_invoice = (
            intent == "invoice" and _invoice_provider_is_remote(body.config)
        )
        if remote_invoice:
            timings_ms["queue_lock_wait"] = 0.0
            stage_started = time.perf_counter()
            try:
                result = processor.process(
                    body.filename,
                    content,
                    body.metadata,
                    invoice_docling_lock=LOCK,
                    on_invoice_docling_lock_wait=lambda wait_ms: timings_ms.__setitem__(
                        "queue_lock_wait", round(wait_ms, 2)
                    ),
                )
            finally:
                timings_ms["document_processor"] = round((time.perf_counter() - stage_started) * 1000, 2)
        else:
            parser_lock = FAST_PDF_LOCK if fast_pdf else LOCK
            lock_started = time.perf_counter()
            with parser_lock:
                timings_ms["queue_lock_wait"] = round((time.perf_counter() - lock_started) * 1000, 2)
                stage_started = time.perf_counter()
                try:
                    if not fast_pdf:
                        cancellation.start(body.metadata.get("document_id"), body.config.get("max_seconds"))
                    result = processor.process(body.filename, content, body.metadata)
                except Exception as error:
                    # Docling reports the stopped pages as its own failure, so the clock decides, not the error type.
                    if not fast_pdf and cancellation.too_slow():
                        raise HTTPException(504, "These pages take too long to read at once") from error
                    raise
                finally:
                    if not fast_pdf:
                        cancellation.finish()
                    timings_ms["document_processor"] = round((time.perf_counter() - stage_started) * 1000, 2)
        if "page_previews" in result:
            stage_started = time.perf_counter()
            with component_errors(logger, "preview_base64_encode", **log_context):
                result["page_previews"] = {key: base64.b64encode(value).decode("ascii")
                                           for key, value in result["page_previews"].items()}
            timings_ms["preview_base64_encode"] = round((time.perf_counter() - stage_started) * 1000, 2)
        result_status = "completed"
        return result
    except cancellation.ParseCancelled as error:
        raise HTTPException(409, str(error)) from error
    except PageLimitExceeded as error:
        raise HTTPException(422, str(error)) from error
    except (ValueError, binascii.Error) as error:
        raise HTTPException(422, "Invalid document") from error
    finally:
        logger.info(
            "DOCUMENT_PARSE_REQUEST_TIMING %s",
            json.dumps(
                {
                    "invoice_id": invoice_id,
                    "document_id": log_context.get("document_id"),
                    "filename_extension": source_format,
                    "content_bytes": len(content) if "content" in locals() else None,
                    "status": result_status,
                    "timings_ms": timings_ms,
                    "total_ms": round((time.perf_counter() - request_started) * 1000, 2),
                },
                separators=(",", ":"),
            ),
        )
