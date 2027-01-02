from pathlib import Path
from contextlib import asynccontextmanager
from functools import lru_cache
import asyncio
import hashlib
import base64
import json
import logging
import os
import threading
import re
import time
import secrets
import uuid
import unicodedata
import traceback
from typing import Annotated, Literal
import jwt

from fastapi import BackgroundTasks, Body, Depends, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field, field_validator
from urllib.parse import quote, urlsplit
from urllib.request import urlopen
from dotenv import load_dotenv

from core.database.document_repository import DocumentRepository
from core.agents.sql.commerce_decision_support import COMMERCE_DECISION_PROFILES
from supabase import create_client
from app.security import (
    DOCUMENT_ROLES, PERMISSION_CATALOG, ROLE_PERMISSIONS, _is_trusted_frontend_origin,
    _require_same_origin, _roles_with_permission,
    get_role_permission_matrix, get_role_permissions,
    require_permission, require_roles,
)
from app.agents import router as agents_router
from app.dashboards import router as dashboards_router
from app.reports import router as reports_router
from core.agents.knowledge.explanation import ExplainRequest
from core.database import search_settings
from app.retrieval import router as retrieval_router
from app.picture_text import picture_png, pictures_in
from app.pdf_processing import (
    FAST_PDF_BATCH_SIZE, PDF_BATCH_SIZE,
    document_processing_url, pdf_page_count, process_pdf_job,
)
from core.database.pdf_job_repository import PdfJobRepository, pdf_jobs
from app.upload_test import (
    router as upload_test_router,
)
from core.services.client import post as post_internal_service
from document_processing.formats import (
    IMAGE_FORMATS, LEGACY_OFFICE_FORMATS, MEDIA_TYPES, SUPPORTED_FORMATS, matches_signature, unreadable_reason,
)
from document_processing.image_input import validate_svg

logger = logging.getLogger(__name__)
@asynccontextmanager
async def _lifespan(application: FastAPI):
    load_dotenv(Path(__file__).resolve().parents[2] / ".env", override=False)
    if os.getenv("EMBEDDING_PRELOAD") == "1":
        from core.embeddings import EmbeddingService
        logger.info("Loading embedding model before accepting requests")
        EmbeddingService()
        logger.info("Embedding model ready")
    if os.getenv("RERANKER_PRELOAD") == "1":
        from core.retrieval.reranker import _load_model
        _load_model()
    if os.getenv("GUARDRAILS_ENABLED", "1") != "0":
        from core.agents import guardrails
        threading.Thread(target=guardrails.warm_up, daemon=True).start()
    yield
    runtime = getattr(application.state, "agent_router", None)
    if runtime is not None:
        await runtime.close()


app = FastAPI(title="Commerce Decision Support", lifespan=_lifespan)
_direct_upload_origins = [
    value.strip().rstrip("/") for value in os.getenv("TRUSTED_FRONTEND_ORIGINS", "").split(",") if value.strip()
]
if _direct_upload_origins:
    from fastapi.middleware.cors import CORSMiddleware

    # Lets the trusted web frontend upload files straight to this backend (see /api/auth/upload-token).
    # No credentials are allowed: the browser authenticates with the short-lived bearer token only.
    app.add_middleware(
        CORSMiddleware, allow_origins=_direct_upload_origins, allow_credentials=False,
        allow_methods=["POST", "OPTIONS"], allow_headers=["Authorization", "Content-Type"], max_age=600,
    )
app.include_router(upload_test_router)
app.include_router(agents_router)
app.include_router(dashboards_router)
app.include_router(reports_router)
app.include_router(retrieval_router)

APP_DIR = Path(__file__).resolve().parent
STATIC_DIR = APP_DIR / "static"
# The demo no longer depends on a seed-company manifest.
CORPUS_COMPANY = os.getenv("COMMERCE_DEMO_COMPANY", "Commerce Demo")
if os.getenv("BACKEND_ONLY") != "1":
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
OCR_LANGUAGES = {"eng", "vie+eng"}


def _storage_client():
    if os.getenv("LOCAL_STORAGE_DIR"):
        from app.local_storage import LocalStorage
        return LocalStorage(os.environ["LOCAL_STORAGE_DIR"]), "enterprise-documents"
    url = os.getenv("SUPABASE_URL") or os.getenv("NEXT_PUBLIC_SUPABASE_URL")
    key = os.getenv("SUPABASE_SECRET_KEY") or os.getenv("SUPABASE_SERVICE_ROLE_KEY")
    if not url or not key:
        raise HTTPException(503, "SUPABASE_URL and server-only SUPABASE_SECRET_KEY are required for uploads")
    if os.getenv("SUPABASE_DOCUMENT_BUCKET", "enterprise-documents") != "enterprise-documents":
        raise HTTPException(503, "SUPABASE_DOCUMENT_BUCKET must match the private enterprise-documents bucket")
    return create_client(url, key), os.getenv("SUPABASE_DOCUMENT_BUCKET", "enterprise-documents")


def _storage_filename(filename: str) -> str:
    """Return a conservative ASCII object name while keeping the original UI name."""
    suffix = Path(filename).suffix.lower()
    stem = filename[:-len(suffix)] if suffix else filename
    stem = stem.translate(str.maketrans({"Đ": "D", "đ": "d"}))
    stem = unicodedata.normalize("NFKD", stem).encode("ascii", "ignore").decode("ascii")
    stem = re.sub(r"[^A-Za-z0-9_-]+", "_", stem).strip("_-")
    stem = re.sub(r"[_-]{2,}", "_", stem)[:180].rstrip("_-")
    return f"{stem or 'document'}{suffix}"


def _upload_error_log_payload(
    document_id: str,
    stage: str,
    original_filename: str,
    storage_filename: str,
    error: Exception,
    *,
    http_status: int | None = None,
) -> str:
    """Build a searchable upload failure record without logging configured credentials."""
    error_message = " ".join(str(error).split())
    for variable in (
        "SUPABASE_SECRET_KEY",
        "SUPABASE_SERVICE_ROLE_KEY",
        "INTERNAL_SERVICE_TOKEN",
    ):
        secret = os.getenv(variable)
        if secret:
            error_message = error_message.replace(secret, "[REDACTED]")
    error_message = re.sub(r"(?i)\bBearer\s+[^\s,;]+", "Bearer [REDACTED]", error_message)

    payload = {
        "reference_id": document_id,
        "stage": stage,
        "original_filename": original_filename,
        "storage_filename": storage_filename,
        "error_type": type(error).__name__,
        "error_message": error_message[:1000],
        "error_location": [
            f"{frame.filename}:{frame.lineno}:{frame.name}"
            for frame in traceback.extract_tb(error.__traceback__)
        ],
    }
    if http_status is not None:
        payload["http_status"] = http_status
    else:
        storage_status = getattr(error, "status_code", getattr(error, "statusCode", None))
        if storage_status is not None:
            payload["storage_status_code"] = storage_status
    return json.dumps(payload, ensure_ascii=False, sort_keys=True)


def _role_accounts() -> dict[str, tuple[str, str]]:
    accounts = {}
    for role in ("admin", "analyst", "viewer", "sustainability_analyst", "document_processing_owner", "customer"):
        username = os.getenv(f"DEMO_{role.upper()}_USERNAME")
        password = os.getenv(f"DEMO_{role.upper()}_PASSWORD")
        if username and password:
            accounts[username] = (password, role)
    # Map the existing demo identities to document groups. Admin can inspect all groups.
    role_map = {"viewer": "employee", "analyst": "finance_analyst", "admin": "admin"}
    uploader_username = os.getenv("DEMO_UPLOADER_USERNAME")
    uploader_password = os.getenv("DEMO_UPLOADER_PASSWORD")
    if uploader_username and uploader_password:
        accounts[uploader_username] = (uploader_password, "document_uploader")
    return {username: (password, role_map.get(role, role)) for username, (password, role) in accounts.items()}


def _issue_token(username: str, role: str) -> str:
    secret = os.getenv("AUTH_SECRET_KEY", "")
    if len(secret) < 32:
        raise HTTPException(503, "AUTH_SECRET_KEY must contain at least 32 characters")
    return jwt.encode({"sub": username, "role": role, "exp": int(time.time()) + 3600}, secret, algorithm="HS256")


def _commerce_reference_metadata(
    knowledge_domains: list[str], source_publisher: str | None, reference_type: str,
    reference_applicability: str | None = None,
    synthetic_company_policy: bool = False,
) -> dict:
    domains = list(dict.fromkeys(value.strip() for value in knowledge_domains if value.strip()))
    known_domains = set(COMMERCE_DECISION_PROFILES)
    if set(domains) - known_domains:
        raise HTTPException(422, "Choose only supported Commerce decision domains")

    reference_type = reference_type.strip()
    supported_types = {
        "management_cookbook_reference", "company_practice_reference",
        "company_policy_reference", "platform_operating_rule",
    }
    if reference_type and reference_type not in supported_types:
        raise HTTPException(422, "Choose a supported Commerce reference type")
    publisher = source_publisher.strip() if source_publisher else ""
    applicability = reference_applicability.strip() if reference_applicability else ""
    if bool(domains) != bool(reference_type):
        raise HTTPException(422, "Commerce references require both a type and at least one decision domain")
    if reference_type and not publisher:
        raise HTTPException(422, "Commerce references require the source publisher")
    if reference_type and not applicability:
        raise HTTPException(422, "Commerce references require an applicability scope")
    if synthetic_company_policy:
        if reference_type != "company_policy_reference":
            raise HTTPException(422, "Synthetic Commerce Demo documents must be classified as company policies")
        if publisher != "Commerce Demo (fictional organization)":
            raise HTTPException(422, "Synthetic policies must use the Commerce Demo fictional publisher")
        if not any(term in applicability.casefold() for term in ("fictional", "giả lập", "demo")):
            raise HTTPException(422, "Synthetic policy scope must explicitly identify the fictional demo")

    evidence_class = reference_type or None
    return {
        "knowledge_domains": domains,
        "source_publisher": publisher or None,
        "reference_applicability": applicability or None,
        "evidence_class": evidence_class,
        "external_reference_type": reference_type or None,
        "external_policy_reference": reference_type == "platform_operating_rule",
        "external_business_reference": reference_type == "company_practice_reference" or (
            reference_type == "company_policy_reference" and not synthetic_company_policy
        ),
        "synthetic_company_policy": synthetic_company_policy,
        "commerce_reference_active": bool(domains),
    }


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    username: str = Field(min_length=1, max_length=100)
    password: str = Field(min_length=1, max_length=200)


class RolePermissionAssignment(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role: str = Field(min_length=1, max_length=50)
    permissions: set[str] = Field(max_length=len(PERMISSION_CATALOG))


class AccessMatrixUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    roles: list[RolePermissionAssignment] = Field(
        min_length=len(ROLE_PERMISSIONS), max_length=len(ROLE_PERMISSIONS),
    )


class KnowledgeBaseStatusRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    active: bool


class DocumentAccessRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    allowed_roles: list[str] = Field(min_length=1, max_length=len(DOCUMENT_ROLES))

    @field_validator("allowed_roles")
    @classmethod
    def validate_allowed_roles(cls, value: list[str]) -> list[str]:
        if len(value) != len(set(value)) or set(value) - DOCUMENT_ROLES:
            raise ValueError("Choose each valid document role at most once")
        return value


class InvoiceReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    invoice_data: dict


@app.get("/", include_in_schema=False)
def home():
    if os.getenv("BACKEND_ONLY") == "1":
        return {"service": "backend-api", "docs": "/docs"}
    return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-cache"})


@app.get("/health")
def health():
    return {"status": "ok"}


UPLOAD_TOKEN_SECONDS = 600


@app.post("/api/auth/upload-token")
def issue_upload_token(user: dict = Depends(require_permission("upload_documents"))):
    """Short-lived token that is only good for the upload endpoints, so large files can skip the web proxy."""
    secret = os.getenv("AUTH_SECRET_KEY", "")
    if len(secret) < 32:
        raise HTTPException(503, "AUTH_SECRET_KEY must contain at least 32 characters")
    token = jwt.encode(
        {"sub": user["sub"], "role": user["role"], "scope": "upload", "exp": int(time.time()) + UPLOAD_TOKEN_SECONDS},
        secret, algorithm="HS256",
    )
    base = os.getenv("DIRECT_UPLOAD_BASE_URL", "").strip().rstrip("/")
    return {"token": token, "expires_in": UPLOAD_TOKEN_SECONDS, "upload_base": base or None}


@app.post("/api/auth/login")
def login(request: Request, payload: LoginRequest):
    accounts = _role_accounts()
    account = accounts.get(payload.username)
    if account is None or not secrets.compare_digest(account[0].encode("utf-8"), payload.password.encode("utf-8")):
        raise HTTPException(401, "Invalid username or password")
    response = JSONResponse({
        "username": payload.username,
        "role": account[1],
        "permissions": sorted(get_role_permissions(account[1])),
        "expires_in": 3600,
    })
    secure_cookie = os.getenv("AUTH_COOKIE_SECURE", "false").lower() == "true" \
        or _is_trusted_frontend_origin(request.headers.get("origin"))
    response.set_cookie("enterprise_session", _issue_token(payload.username, account[1]), httponly=True, secure=secure_cookie, samesite="lax", max_age=3600, path="/")
    return response


@app.get("/api/health/db")
def database_health(user: dict = Depends(require_roles(*ROLE_PERMISSIONS.keys()))):
    """Time one connect + select 1, the cost a real request pays; the web page uses it to pick the faster backend.
    Signed-in only, so it cannot be used to open database connections anonymously."""
    from core.database.connection_limit import close_database_connection, connect_database

    started = time.perf_counter()
    try:
        connection = connect_database()
        try:
            connection.execute("select 1")
        finally:
            close_database_connection(connection)
    except Exception as error:
        logger.warning("Database health check failed: %s", type(error).__name__)
        raise HTTPException(503, "Database unreachable") from error
    return {"database_ms": round((time.perf_counter() - started) * 1000)}


@app.get("/api/auth/me")
def who_am_i(user: dict = Depends(require_roles(*ROLE_PERMISSIONS.keys()))):
    return {
        "username": user["sub"],
        "role": user["role"],
        "permissions": sorted(get_role_permissions(user["role"])),
    }


@app.post("/api/auth/logout")
def logout():
    response = JSONResponse({"status": "signed_out"})
    response.delete_cookie("enterprise_session", path="/")
    return response


@app.get("/api/dashboard")
def dashboard_data(user: dict = Depends(require_permission("view_corpus"))):
    repository = None
    try:
        repository = DocumentRepository()
        return repository.corpus_dashboard(
            user["role"], user["sub"],
        )
    except Exception as error:
        logger.exception("Could not load the enterprise document overview")
        raise HTTPException(
            status_code=503,
            detail="The enterprise knowledge database is unavailable. Check DATABASE_URL and migrations.",
        ) from error
    finally:
        if repository is not None:
            repository.close()


@app.get("/api/documents/upload-capability")
def upload_capability(user: dict = Depends(require_permission("view_corpus"))):
    return {"can_upload": "upload_documents" in user["permissions"]}


@app.get("/api/documents/roles")
def document_roles(user: dict = Depends(require_permission("classify_documents"))):
    return {"roles": sorted(DOCUMENT_ROLES)}


@app.get("/api/admin/knowledge-documents")
def admin_knowledge_documents(user: dict = Depends(require_permission("list_processing_documents"))):
    repository = None
    try:
        repository = DocumentRepository()
        return {"documents": repository.list_knowledge_documents()}
    except Exception as error:
        logger.exception("Could not list knowledge-base documents")
        raise HTTPException(503, "Knowledge-base document management is unavailable") from error
    finally:
        if repository is not None:
            repository.close()


@app.get("/api/admin/knowledge-documents/{document_id}/processing-output")
def admin_knowledge_document_processing_output(
    document_id: str,
    user: dict = Depends(require_permission("manage_knowledge")),
):
    from core.database.document_processing_output_repository import DocumentProcessingOutputRepository

    repository = DocumentProcessingOutputRepository()
    try:
        output = repository.get_document_output(document_id, company=CORPUS_COMPANY)
        if output is None:
            raise HTTPException(404, "No parser output is available for this source")
        return {"document_id": document_id, **output}
    except HTTPException:
        raise
    except Exception as error:
        logger.exception("Could not load parser output for %s", document_id)
        raise HTTPException(503, "Parser output could not be loaded") from error
    finally:
        repository.close()


@app.get("/api/admin/knowledge-documents/{document_id}/chunks")
def admin_knowledge_document_chunks(
    document_id: str,
    user: dict = Depends(require_permission("manage_knowledge")),
):
    from core.database.document_processing_output_repository import DocumentProcessingOutputRepository

    repository = DocumentRepository()
    try:
        chunks = repository.list_indexed_chunks(document_id)
        outputs = DocumentProcessingOutputRepository()
        try:
            output = outputs.get_document_output(document_id, company=CORPUS_COMPANY)
        finally:
            outputs.close()
        elements = [element for element in (output or {}).get("elements", [])
                    if (element.get("metadata") or {}).get("picture")]
        for chunk in chunks:
            chunk["pictures"] = pictures_in(chunk["content"], elements)
        return {"document_id": document_id, "chunks": chunks}
    except Exception as error:
        logger.exception("Could not load indexed chunks for %s", document_id)
        raise HTTPException(503, "Indexed chunks could not be loaded") from error
    finally:
        repository.close()


@lru_cache(maxsize=2)  # the pictures of one passage come from the same file; a stored upload never changes
def _stored_upload(storage_path: str) -> bytes:
    storage, bucket = _storage_client()
    return storage.storage.from_(bucket).download(storage_path)


@app.get("/api/admin/knowledge-documents/{document_id}/picture")
def admin_knowledge_document_picture(
    document_id: str, name: str,
    user: dict = Depends(require_permission("manage_knowledge")),
):
    """One picture of an uploaded Office file, for the passage that was written from it."""
    repository = DocumentRepository()
    try:
        source = repository.uploaded_source(
            document_id, company=CORPUS_COMPANY, role=user["role"], username=user["sub"])
    finally:
        repository.close()
    if source is None:
        raise HTTPException(404, "Uploaded source not found in the active company corpus")
    try:
        content = _stored_upload(source["storage_path"])
    except Exception as error:
        logger.exception("Could not open uploaded source %s", document_id)
        raise HTTPException(502, "The stored source file could not be opened") from error
    try:
        png = picture_png(content, name)
    except ValueError as error:
        raise HTTPException(404, str(error)) from error
    return Response(png, media_type="image/png",
                    headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"})


@app.put("/api/admin/knowledge-documents/{document_id}/chunks/{chunk_index}")
def admin_set_knowledge_chunk_enabled(
    document_id: str, chunk_index: int, request: Request,
    enabled: bool = Body(embed=True),
    user: dict = Depends(require_permission("manage_knowledge")),
):
    _require_same_origin(request)
    repository = DocumentRepository()
    try:
        found = repository.set_chunk_enabled(document_id, chunk_index, enabled)
    except Exception as error:
        logger.exception("Could not switch chunk %s of %s", chunk_index, document_id)
        raise HTTPException(503, "The chunk could not be changed") from error
    finally:
        repository.close()
    if not found:
        raise HTTPException(404, "Chunk not found")
    return {"document_id": document_id, "chunk_index": chunk_index, "enabled": enabled}


def _synthetic_policy_file_response(document_id: str) -> Response:
    """Resolve a synthetic policy PDF only through the checked-in corpus manifest."""
    root = Path(__file__).resolve().parents[2]
    manifest_path = root / "data/commerce_knowledge/manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as error:
        logger.exception("Could not read the Commerce knowledge manifest")
        raise HTTPException(503, "Commerce policy sources are unavailable") from error

    source = next((item for item in manifest.get("sources", [])
                   if item.get("source_id") == document_id
                   and item.get("synthetic_company_policy") is True), None)
    if source is None or not source.get("local_path"):
        raise HTTPException(404, "Synthetic policy PDF not found")

    policy_root = (root / "data/commerce_knowledge/synthetic_policies").resolve()
    file_path = (root / source["local_path"]).resolve()
    if policy_root not in file_path.parents or file_path.suffix.lower() != ".pdf":
        raise HTTPException(404, "Synthetic policy PDF not found")
    if not file_path.is_file():
        raise HTTPException(404, "Synthetic policy PDF not found")

    return FileResponse(
        file_path,
        media_type="application/pdf",
        filename=file_path.name,
        content_disposition_type="inline",
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff"},
    )


@app.get("/api/admin/knowledge-documents/{document_id}/source")
def open_knowledge_review_source(
    document_id: str,
    user: dict = Depends(require_permission("manage_knowledge")),
    preview: Literal["pdf"] | None = None,
):
    if not document_id.startswith("UPLOAD-"):
        return _synthetic_policy_file_response(document_id)
    from core.database.document_processing_output_repository import DocumentProcessingOutputRepository

    repository = DocumentProcessingOutputRepository()
    try:
        source = repository.get_docx_review_source(document_id, company=CORPUS_COMPANY)
    finally:
        repository.close()
    if source is None:
        raise HTTPException(404, "DOCX source not found for parser review")
    return _stored_source_response(document_id, source, preview_pdf=preview == "pdf")


@app.patch("/api/admin/knowledge-documents/{document_id}")
def set_knowledge_document_status(
    document_id: str,
    request: KnowledgeBaseStatusRequest,
    http_request: Request,
    user: dict = Depends(require_permission("manage_knowledge")),
):
    _require_same_origin(http_request)
    repository = None
    try:
        repository = DocumentRepository()
        if not repository.set_knowledge_base_active(document_id, request.active):
            raise HTTPException(404, "Knowledge document not found")
        return {"document_id": document_id, "active": request.active}
    except HTTPException:
        raise
    except Exception as error:
        logger.exception("Could not update knowledge-base document %s", document_id)
        raise HTTPException(503, "Knowledge-base document could not be updated") from error
    finally:
        if repository is not None:
            repository.close()


@app.delete("/api/admin/knowledge-documents/{document_id}")
def delete_removed_knowledge_document(
    document_id: str,
    request: Request,
    user: dict = Depends(require_permission("manage_knowledge")),
):
    _require_same_origin(request)
    repository = DocumentRepository()
    try:
        storage_path = repository.delete_removed_upload(document_id)
        if storage_path is None:
            raise HTTPException(409, "Only removed uploads with no active PDF processing can be deleted")
    except HTTPException:
        raise
    except Exception as error:
        logger.exception("Could not permanently delete knowledge source %s", document_id)
        raise HTTPException(503, "Knowledge source could not be deleted") from error
    finally:
        repository.close()

    source_file_removed = not storage_path
    if storage_path:
        try:
            storage, bucket = _storage_client()
            storage.storage.from_(bucket).remove([storage_path])
            source_file_removed = True
        except Exception:
            logger.exception("Source file cleanup failed after deleting %s", document_id)
    return {"document_id": document_id, "deleted": True, "source_file_removed": source_file_removed}


@app.patch("/api/admin/knowledge-documents/{document_id}/access")
def set_knowledge_document_access(
    document_id: str,
    request: DocumentAccessRequest,
    http_request: Request,
    user: dict = Depends(require_permission("manage_knowledge")),
):
    _require_same_origin(http_request)
    repository = None
    try:
        repository = DocumentRepository()
        if not repository.set_document_allowed_roles(document_id, request.allowed_roles):
            raise HTTPException(404, "Knowledge document not found")
        return {"document_id": document_id, "allowed_roles": request.allowed_roles}
    except HTTPException:
        raise
    except Exception as error:
        logger.exception("Could not update document access for %s", document_id)
        raise HTTPException(503, "Document access could not be updated") from error
    finally:
        if repository is not None:
            repository.close()


def _document_page_count(parsed: dict, extension: str) -> int | None:
    if (extension == ".pdf" or extension in IMAGE_FORMATS) and parsed.get("page_sizes"):
        return len(parsed["page_sizes"])
    page_numbers = (
        item.get("metadata", {}).get("page_number")
        for item in [*parsed.get("elements", []), *parsed.get("tables", [])]
    )
    return max(
        (number for number in page_numbers if isinstance(number, int)),
        default=1 if extension in IMAGE_FORMATS else None,
    )


def _finish_document_upload(
    document_id, filename, title, allowed_roles, storage_path, source_hash,
    parser_handoff, parser_config, parsed, on_stage, connection=None,
):
    from core.database.document_processing_output_repository import DocumentProcessingOutputRepository

    database = {"connection": connection} if connection is not None else {}
    extension = Path(filename).suffix.lower()
    on_stage("save_parser_output")
    outputs_repository = DocumentProcessingOutputRepository(**database)
    try:
        outputs_repository.replace_document(document_id, parsed)
    finally:
        outputs_repository.close()

    if parser_handoff:
        page_count = _document_page_count(parsed, extension)
        return {
            "document_id": document_id,
            "storage_path": storage_path,
            "processing_status": "parsed",
            "searchable": False,
            "sha256": source_hash,
            "page_count": page_count,
            "element_count": len(parsed.get("elements", [])),
            "table_count": len(parsed.get("tables", [])),
            "indexed_chunk_count": 0,
        }

    on_stage("chunk_document")
    from core.chunking.processor import ChunkingProcessor
    processed = ChunkingProcessor(parser_config).process(parsed)
    parser_chunks = processed["chunks"]
    chunks = parser_chunks
    on_stage("prepare_passages")
    if not chunks:
        raise ValueError("No readable text was found in this file. Images without text, blank pages and scans too faint for OCR cannot be indexed; try a clearer file.")
    page_count = next((
        int(chunk["metadata"]["page_count"])
        for chunk in parser_chunks
        if chunk.get("metadata", {}).get("page_count") is not None
    ), _document_page_count(parsed, extension))
    ocr_chunk_count = sum(
        bool(chunk.get("metadata", {}).get("ocr"))
        or bool(chunk.get("metadata", {}).get("ocr_model"))
        or chunk.get("metadata", {}).get("text_extraction_method") in {"tesseract", "pymupdf+tesseract"}
        for chunk in parser_chunks
    )
    for chunk in chunks:
        chunk["metadata"].pop("title", None)
        chunk["metadata"].pop("author", None)
    from core.database.parser_chunks_repository import ParserChunksRepository

    on_stage("save_parser_chunks")
    parsed_repository = ParserChunksRepository(**database)
    try:
        parsed_repository.replace_document(document_id, chunks)
    finally:
        parsed_repository.close()

    from core.embeddings.embedding_service import EmbeddingService, titled
    from core.database.document_chunks_repository import DocumentChunkRepository
    on_stage("create_embeddings")
    from core.embeddings.reembedding import index_lock

    with index_lock:
        embedding_service = EmbeddingService(search_settings.embedding_model())
        from core.tokenization.token_counter import TokenCounter
        from core.tokenization.embedding_chunker import build_embedding_chunks

        token_counter = TokenCounter(embedding_service.model_name)
        chunks = build_embedding_chunks(
            chunks,
            token_counter,
            embedding_service.max_sequence_length,
            embedding_service.model_name,
            fill=True, **search_settings.chunk_options(),
        )
        texts = [chunk["text"] for chunk in chunks]
        cache = _EMBED_CACHE.pop((document_id, embedding_service.model_name), {})
        missing = [text for text in dict.fromkeys(texts) if text not in cache]
        if missing:
            from core.embeddings.headings import heading_of, word_sections

            sections = word_sections(parsed.get("elements", []))
            cache.update(zip(missing, embedding_service.embed_documents(
                [titled(title, text, heading_of(text, sections)) for text in missing]), strict=True))
        vectors = [cache[text] for text in texts]
        on_stage("index_document")
        chunk_repository = DocumentChunkRepository(**database)
        try:
            chunk_repository.replace_document(document_id, [
                (filename, index, chunk["text"],
                 {**chunk["metadata"], "document_id": document_id, "allowed_roles": allowed_roles}, vector)
                for index, (chunk, vector) in enumerate(zip(chunks, vectors, strict=True))
            ])
        finally:
            chunk_repository.close()
    return {
        "document_id": document_id, "storage_path": storage_path,
        "processing_status": "ready", "searchable": True, "sha256": source_hash,
        "page_count": page_count, "parser_chunk_count": len(parser_chunks),
        "indexed_chunk_count": len(chunks), "ocr_chunk_count": ocr_chunk_count,
        "table_count": len(processed.get("tables", [])),
    }


# The Vercel proxy cuts a request off after 120 seconds; a file still being read by then is answered with 202 and the
# page follows the job. Faster files keep their direct answer, with the reason when one cannot be read.
UPLOAD_WAIT_SECONDS = 60
_upload_jobs: set[asyncio.Task] = set()  # asyncio keeps only weak references to running tasks
_UNREADABLE_STAGES = {"parse_document", "save_parser_output", "chunk_document", "prepare_passages"}


@app.post("/api/documents/parser-handoff")
@app.post("/api/documents/quick-pdf")
@app.post("/api/documents/upload")
async def upload_document(
    request: Request,
    file: UploadFile = File(...),
    title: str = Form(...),
    document_type: str = Form(...),
    domain: str = Form(...),
    fiscal_year: int | None = Form(default=None),
    source_url: str | None = Form(default=None),
    knowledge_domains: Annotated[list[str], Form()] = [],
    source_publisher: Annotated[str | None, Form(max_length=200)] = None,
    reference_type: Annotated[str, Form(max_length=40)] = "",
    reference_applicability: Annotated[str | None, Form(max_length=1000)] = None,
    synthetic_company_policy: Annotated[bool, Form()] = False,
    allowed_roles: list[str] = Form(default=[]),
    ocr_language: str = Form(default="vie+eng"),
    background_tasks: BackgroundTasks = None,
    user: dict = Depends(require_permission("upload_documents")),
):
    """Keep original bytes in private Storage; persist parsed evidence in PostgreSQL."""
    _require_same_origin(request)
    upload_path = request.url.path if request is not None else "/api/documents/upload"
    fast_pdf = upload_path == "/api/documents/quick-pdf"
    parser_handoff = fast_pdf or upload_path == "/api/documents/parser-handoff"
    permissions = user.get("permissions")
    if permissions is not None:
        if parser_handoff and not fast_pdf and "process_documents" not in permissions:
            raise HTTPException(403, "Document processing permission is required for parser handoff")
        if (not parser_handoff or fast_pdf) and "classify_documents" not in permissions:
            raise HTTPException(403, "Document classification permission is required for upload")
    filename = Path((file.filename or "").replace("\\", "/")).name
    extension = Path(filename).suffix.lower()
    if not filename or extension not in SUPPORTED_FORMATS:
        raise HTTPException(415, "Unsupported document format")
    if fast_pdf and extension != ".pdf":
        raise HTTPException(415, "Quick PDF chunks require a PDF")
    if not title.strip() or not document_type.strip() or not domain.strip():
        raise HTTPException(422, "Title, document type, and domain are required")
    if ocr_language not in OCR_LANGUAGES:
        raise HTTPException(422, "OCR language must be eng or vie+eng")
    # HTTP requests always receive a validated role from the auth dependency;
    # direct handler calls in unit tests omit it because they bypass dependencies.
    if synthetic_company_policy and user.get("role") not in (None, "admin"):
        raise HTTPException(403, "Only an admin can register a synthetic Commerce Demo policy")
    reference_metadata = _commerce_reference_metadata(
        knowledge_domains, source_publisher, reference_type, reference_applicability,
        synthetic_company_policy,
    )
    if not isinstance(source_url, str):
        source_url = None
    if source_url:
        parsed_source_url = urlsplit(source_url.strip())
        if parsed_source_url.scheme != "https" or not parsed_source_url.netloc:
            raise HTTPException(422, "Source URL must use HTTPS")
        source_url = source_url.strip()
    if not allowed_roles or set(allowed_roles) - DOCUMENT_ROLES:
        raise HTTPException(422, "Select one or more valid access roles")
    content = await file.read(50 * 1024 * 1024 + 1)
    if len(content) > 50 * 1024 * 1024:
        raise HTTPException(413, "Maximum file size is 50 MiB")
    if not content.strip():
        raise HTTPException(422, "This file is empty.")
    if not matches_signature(content, extension):
        detail = (
            "File is truncated or has an invalid legacy Office header"
            if extension in LEGACY_OFFICE_FORMATS
            else "File content does not match its extension"
        )
        raise HTTPException(415, detail)
    if extension == ".svg":
        try:
            validate_svg(content)
        except ValueError as error:
            raise HTTPException(422, str(error)) from error
    if reason := unreadable_reason(content, extension):
        raise HTTPException(422, reason)

    document_id = f"UPLOAD-{uuid.uuid4().hex}"
    storage_filename = _storage_filename(filename)
    storage_path = f"{document_id}/{storage_filename}"
    if storage_filename != filename:
        logger.info(
            "Normalized upload filename for storage: document_id=%s original_filename=%r storage_filename=%r",
            document_id, filename, storage_filename,
        )
    content_type = MEDIA_TYPES[extension]
    source_hash = hashlib.sha256(content).hexdigest()
    repository = None
    registered = False
    stage = "register_document"

    def set_stage(value):
        nonlocal stage
        stage = value

    try:
        repository = DocumentRepository()
        repository.register_upload({
            "document_id": document_id,
            "domain": domain,
            "title": title.strip(),
            "year_or_version": str(fiscal_year) if fiscal_year else None,
            "format": extension[1:].upper(),
            "source_url": source_url,
            "verification": f"User upload SHA-256 {source_hash}",
            "document_type": document_type,
            "fiscal_year": str(fiscal_year) if fiscal_year else None,
            "company": CORPUS_COMPANY,
            "source_type": "user_upload",
            "allowed_roles": allowed_roles,
            "storage_path": storage_path,
            "uploaded_by": user["sub"],
            "processing_status": "uploaded",
        })
        registered = True

        stage = "store_source_file"
        storage, bucket = _storage_client()
        storage.storage.from_(bucket).upload(
            storage_path, content,
            {"content-type": content_type, "upsert": "false"},
        )

        metadata = {
            "document_id": document_id,
            "company": CORPUS_COMPANY,
            "domain": domain,
            "title": title.strip(),
            "document_type": document_type,
            "fiscal_year": fiscal_year,
            "source_url": source_url,
            "source_type": "user_upload",
            "allowed_roles": allowed_roles,
            **reference_metadata,
        }
        if synthetic_company_policy:
            metadata["source_type"] = "synthetic_demo_policy"
        try:
            parser_config = {
                "parser_engine": "fast_pdf" if fast_pdf else "docling",
                "chunking_strategy": os.getenv("DOCUMENT_CHUNKING_STRATEGY", "article"),
                "paddle_layout": os.getenv("DOCUMENT_PADDLE_LAYOUT", "false").strip().lower() == "true",
                "paddle_chart_recognition": os.getenv(
                    "DOCUMENT_PADDLE_CHART_RECOGNITION", "false",
                ).strip().lower() == "true",
                "paddle_formula_recognition": os.getenv(
                    "DOCUMENT_PADDLE_FORMULA_RECOGNITION", "false",
                ).strip().lower() == "true",
                "vision_captioning": os.getenv("DOCUMENT_VISION_CAPTIONS", "true").strip().lower() == "true",
                "ocr_language": ocr_language,
                # Saved with the job, so a resumed PDF keeps the engine it started with.
                **({"docling_ocr_engine": engine} if (engine := search_settings.ocr_engine()) else {}),
            }
            if extension == ".pdf" and background_tasks is not None:
                stage = "queue_pdf"
                page_count = pdf_page_count(content)
                if page_count:  # every PDF runs in the background: a long synchronous request is cut off by the Vercel proxy
                    batch_size = FAST_PDF_BATCH_SIZE if fast_pdf else PDF_BATCH_SIZE
                    PdfJobRepository(repository.conn).enqueue(
                        document_id, filename, source_hash, parser_config, metadata,
                        parser_handoff, page_count, batch_size,
                    )
                    background_tasks.add_task(
                        process_pdf_job, document_id, 1, _stored_pdf, _finish_pdf_upload, _warm_embeddings,
                    )
                    return JSONResponse(status_code=202, content={
                        "document_id": document_id, "processing_status": "processing",
                        "page_count": page_count, "pages_processed": 0,
                    })

            elif background_tasks is not None:
                stage = "parse_document"
                PdfJobRepository(repository.conn).enqueue(
                    document_id, filename, source_hash, parser_config, metadata, parser_handoff, 1, 1,
                )
                repository.close()
                repository = None  # the job keeps the status from here on
                # In a thread, so other people can keep asking questions while this file is read.
                job = asyncio.create_task(asyncio.to_thread(
                    process_pdf_job, document_id, 1, _stored_pdf, _finish_pdf_upload))
                _upload_jobs.add(job)
                job.add_done_callback(_upload_jobs.discard)
                await asyncio.wait({job}, timeout=UPLOAD_WAIT_SECONDS)
                if not job.done():
                    return JSONResponse(status_code=202, content={
                        "document_id": document_id, "processing_status": "processing",
                        "page_count": 1, "pages_processed": 0,
                    })
                outcome = job.result()
                if isinstance(outcome, dict):
                    return outcome
                stage = getattr(outcome, "upload_stage", stage)
                if isinstance(outcome, ValueError) and stage in _UNREADABLE_STAGES:
                    with pdf_jobs() as jobs:
                        jobs.discard(document_id)
                raise outcome or RuntimeError("The upload job did not start")

            stage = "mark_processing"
            repository.update_processing_status(document_id, "processing")
            processing_url = document_processing_url(fast_pdf)
            if not processing_url:
                raise RuntimeError("DOCUMENT_PROCESSING_URL is required")
            stage = "parse_document"
            parsed = post_internal_service(processing_url, "/parse", {
                "filename": filename,
                "content": base64.b64encode(content).decode("ascii"),
                "metadata": metadata,
                "config": parser_config,
            }, timeout=int(os.getenv("DOCUMENT_PROCESSING_TIMEOUT_SECONDS", "600")))
            result = _finish_document_upload(
                document_id, filename, title, allowed_roles, storage_path, source_hash,
                parser_handoff, parser_config, parsed, set_stage,
            )
        except ValueError as error:
            if stage in _UNREADABLE_STAGES:
                raise HTTPException(422, str(error)) from error
            raise
        stage = "mark_parsed" if parser_handoff else "mark_ready"
        repository.update_processing_status(document_id, result["processing_status"])
        return result
    except HTTPException as error:
        if registered and repository is not None:
            try:
                repository.update_processing_status(document_id, "failed")
            except Exception:
                logger.exception("Failed to record rejected upload %s", document_id)
        logger.warning(
            "DOCUMENT_UPLOAD_ERROR %s",
            _upload_error_log_payload(
                document_id, stage, filename, storage_filename, error,
                http_status=error.status_code,
            ),
        )
        raise
    except Exception as error:
        if registered and repository is not None:
            try:
                repository.update_processing_status(document_id, "failed")
            except Exception:
                logger.exception("Failed to record failed status for %s", document_id)
        logger.error(
            "DOCUMENT_UPLOAD_ERROR %s",
            _upload_error_log_payload(document_id, stage, filename, storage_filename, error),
        )
        user_stage = {
            "register_document": "registering the document",
            "store_source_file": "saving the original file",
            "mark_processing": "starting document processing",
            "queue_pdf": "queuing PDF processing",
            "parse_document": "extracting text and tables",
            "save_parser_output": "saving extracted content",
            "chunk_document": "splitting the document into passages",
            "prepare_passages": "preparing document passages",
            "save_parser_chunks": "saving document passages",
            "create_embeddings": "creating search embeddings",
            "index_document": "indexing the document for search",
            "mark_ready": "finishing the document index",
        }.get(stage, stage.replace("_", " "))
        raise HTTPException(
            503,
            f"Document upload failed while {user_stage}. Reference ID: {document_id}. "
            "Check the document status or share the reference ID with support.",
        ) from error
    finally:
        if repository is not None:
            repository.close()


def _stored_pdf(storage_path):
    storage, bucket = _storage_client()
    return storage.storage.from_(bucket).download(storage_path)


_EMBED_CACHE: dict[tuple[str, str], dict[str, list[float]]] = {}  # by document and embedding model


def _warm_embeddings(job, parsed):
    """Chunk the pages parsed so far and embed every passage that cannot change when more pages arrive.

    The last article is still open (it may continue on the next page, or a table may be appended), so it is left
    for finalization; identical text is looked up in the cache there, anything different is simply re-embedded."""
    from core.chunking.processor import ChunkingProcessor
    from core.embeddings.embedding_service import EmbeddingService, titled
    from core.tokenization.embedding_chunker import build_embedding_chunks
    from core.tokenization.token_counter import TokenCounter

    chunks = ChunkingProcessor(job["parser_config"]).process(parsed)["chunks"]
    if len(chunks) < 2:
        return
    service = EmbeddingService(search_settings.embedding_model())
    chunks = build_embedding_chunks(chunks, TokenCounter(service.model_name), service.max_sequence_length,
                                    service.model_name, fill=True, **search_settings.chunk_options())
    tail = chunks[-1]["metadata"].get("article_title")
    stable = [c["text"] for c in chunks[:-1] if not (tail and c["metadata"].get("article_title") == tail)]
    cache = _EMBED_CACHE.setdefault((job["document_id"], service.model_name), {})
    todo = [text for text in dict.fromkeys(stable) if text not in cache]
    if todo:
        cache.update(zip(todo, service.embed_documents([titled(job["title"], text) for text in todo]), strict=True))
    logger.info("PDF_WARMED %s", json.dumps({"document_id": job["document_id"], "cached": len(cache)}))


def _finish_pdf_upload(job, parsed, connection):
    stage = "save_parser_output"

    def set_stage(value):
        nonlocal stage
        stage = value

    try:
        return _finish_document_upload(
            job["document_id"], job["filename"], job["title"],
            job["document_metadata"]["allowed_roles"], job["storage_path"], job["source_sha256"],
            job["parser_handoff"], job["parser_config"], parsed, set_stage, connection,
        )
    except Exception as error:
        error.upload_stage = stage
        logger.error("PDF finalization failed for %s at %s", job["document_id"], stage)
        raise


@app.get("/api/documents/pdf-jobs")
def list_pdf_jobs(user: dict = Depends(require_permission("upload_documents"))):
    with pdf_jobs() as jobs:
        return {"documents": jobs.list_pending(user["sub"], user["role"] == "admin")}


@app.get("/api/documents/pdf-jobs/{document_id}")
def get_pdf_job(
    document_id: str,
    include_preview: bool = False,
    user: dict = Depends(require_permission("upload_documents")),
):
    with pdf_jobs() as jobs:
        job = jobs.get(document_id, user["sub"], user["role"] == "admin")
        checkpoint = jobs.first_text_checkpoint(document_id) if job and include_preview and (
            job["parser_config"].get("parser_engine") == "fast_pdf"
            and job["uploaded_by"] == user["sub"]
            and job["pages_processed"]
            and "classify_documents" in user["permissions"]
        ) else None
    if job is None:
        raise HTTPException(404, "PDF job not found")
    preview = {}
    if checkpoint:
        from core.chunking.processor import ChunkingProcessor

        chunks = ChunkingProcessor(job["parser_config"]).process(checkpoint["output"])["chunks"]
        preview["preview_chunks"] = [
            {"text": chunk["text"], "page_number": checkpoint["first_page"] + chunk["metadata"]["page_number"] - 1}
            for chunk in chunks[:3]
        ]
    return {
        **(job["result"] or {}),
        **preview,
        "document_id": document_id,
        "processing_status": job["processing_status"],
        "page_count": job["page_count"],
        "pages_processed": job["pages_processed"],
        "failed_page": job["failed_page"],
    }


@app.get("/api/documents/pdf-jobs/{document_id}/chunks")
def get_quick_pdf_chunks(
    document_id: str, offset: int = 0,
    user: dict = Depends(require_permission("upload_documents")),
):
    if "classify_documents" not in user["permissions"]:
        raise HTTPException(403, "Document classification permission is required for quick PDF chunks")
    with pdf_jobs() as jobs:
        job = jobs.get(document_id, user["sub"], is_admin=False)
    if not job or job["parser_config"].get("parser_engine") != "fast_pdf":
        raise HTTPException(404, "Quick PDF job not found")
    if job["processing_status"] != "chunked":
        raise HTTPException(409, "PDF chunks are still processing")

    from core.database.parser_chunks_repository import ParserChunksRepository

    limit = 25
    repository = ParserChunksRepository()
    try:
        rows = repository.get_document(document_id, limit=limit + 1, offset=offset, company=CORPUS_COMPANY)
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    finally:
        repository.close()
    return {
        "chunks": [
            {"text": row["content"], "page_number": row["metadata"].get("page_number")}
            for row in rows[:limit]
        ],
        "next_offset": offset + limit if len(rows) > limit else None,
    }


@app.delete("/api/documents/pdf-jobs/{document_id}")
def stop_pdf_job(
    document_id: str,
    request: Request,
    user: dict = Depends(require_permission("upload_documents")),
):
    """Stop reading an uploaded file and delete it."""
    _require_same_origin(request)
    is_admin = user["role"] == "admin"
    with pdf_jobs() as jobs:
        if jobs.get(document_id, user["sub"], is_admin) is None:
            raise HTTPException(404, "PDF job not found")
        storage_path = jobs.stop(document_id, user["sub"], is_admin)
    if storage_path is None:
        raise HTTPException(409, "All pages are read and the file is being added now, so it can no longer be stopped. "
                                 "Remove it from the knowledge base instead.")
    for key in [key for key in _EMBED_CACHE if key[0] == document_id]:
        _EMBED_CACHE.pop(key, None)
    # The file is already gone from the site; these two only free the parser sooner and the stored copy.
    try:
        if url := document_processing_url():
            post_internal_service(url, "/parse/stop", {"document_id": document_id}, timeout=5)
    except Exception:
        logger.exception("The parser could not be told to stop %s", document_id)
    try:
        if storage_path:
            storage, bucket = _storage_client()
            storage.storage.from_(bucket).remove([storage_path])
    except Exception:
        logger.exception("Source file cleanup failed after stopping %s", document_id)
    return {"document_id": document_id, "stopped": True}


@app.post("/api/documents/pdf-jobs/{document_id}/retry", status_code=202)
def retry_pdf_job(
    document_id: str,
    request: Request,
    background_tasks: BackgroundTasks,
    user: dict = Depends(require_permission("upload_documents")),
):
    _require_same_origin(request)
    is_admin = user["role"] == "admin"
    with pdf_jobs() as jobs:
        job = jobs.get(document_id, user["sub"], is_admin)
        if job is None:
            raise HTTPException(404, "PDF job not found")
        attempt = jobs.retry(document_id, user["sub"], is_admin)
        if attempt is None:
            raise HTTPException(409, "This PDF cannot be retried in its current state. Refresh its status.")
    background_tasks.add_task(process_pdf_job, document_id, attempt, _stored_pdf, _finish_pdf_upload, _warm_embeddings)
    return {"document_id": document_id, "processing_status": "processing",
            "page_count": job["page_count"], "pages_processed": job["pages_processed"]}


def _process_invoice_upload(
    invoice_id: str,
    filename: str,
    content: bytes | None,
    uploaded_by: str,
    source_sha256: str,
    model_provider: str,
    *,
    storage_path: str | None = None,
) -> None:
    """Run invoice OCR after the upload response has been sent."""
    from core.database.invoice_repository import InvoiceRepository

    repository = InvoiceRepository()
    process_started = time.perf_counter()
    try:
        if content is None:
            try:
                stage_started = time.perf_counter()
                storage, bucket = _storage_client()
                content = storage.storage.from_(bucket).download(storage_path)
                logger.info("INVOICE_UPLOAD_COMPONENT %s", json.dumps({
                    "component": "source_download", "invoice_id": invoice_id,
                    "elapsed_ms": round((time.perf_counter() - stage_started) * 1000, 2),
                    "content_bytes": len(content),
                }, separators=(",", ":")))
            except Exception as error:
                raise RuntimeError("Stored invoice source could not be read") from error
        processing_url = os.environ.get("DOCUMENT_PROCESSING_URL")
        if not processing_url:
            raise RuntimeError("DOCUMENT_PROCESSING_URL is required")
        stage_started = time.perf_counter()
        parsed = post_internal_service(processing_url, "/parse", {
            "filename": filename,
            "content": base64.b64encode(content).decode("ascii"),
            "metadata": {
                "invoice_id": invoice_id,
                "uploaded_by": uploaded_by,
                "source_sha256": source_sha256,
                "intent": "invoice",
            },
            "config": {
                "intent": "invoice",
                "parser_engine": "docling",
                "invoice_provider": model_provider,
                "docling_ocr": True,
                "docling_ocr_engine": os.getenv("DOCUMENT_PROCESSING_OCR_ENGINE", "vietocr"),
                "docling_ocr_language": "vie+eng",
                "docling_table_structure": True,
                "docling_table_mode": "fast",
                "docling_layout_num_threads": int(os.getenv(
                    "DOCUMENT_PROCESSING_INVOICE_LAYOUT_THREADS", "2",
                )),
            },
        }, timeout=int(os.getenv("DOCUMENT_PROCESSING_INVOICE_TIMEOUT_SECONDS", "600")))
        logger.info("INVOICE_UPLOAD_COMPONENT %s", json.dumps({
            "component": "document_processing_request", "invoice_id": invoice_id,
            "elapsed_ms": round((time.perf_counter() - stage_started) * 1000, 2),
        }, separators=(",", ":")))
        extraction = parsed.get("invoice_extraction") or {}
        if extraction.get("status") != "review_required":
            raise RuntimeError("Invoice parser returned no reviewable extraction")
        invoice_data = extraction.get("fields")
        stage_started = time.perf_counter()
        repository.save_result(
            invoice_id,
            invoice_data=invoice_data if isinstance(invoice_data, dict) else {},
            ocr_elements=parsed.get("elements") or [],
            ocr_tables=parsed.get("tables") or [],
            extraction_model=str(extraction.get("model") or ""),
            extraction_metadata={
                "revision": extraction.get("revision"),
                "schema_version": extraction.get("schema_version", "invoice.v1"),
                "metrics": extraction.get("metrics") or {},
                "raw_response": extraction.get("raw_response", ""),
            },
            error_message=extraction.get("parse_error"),
        )
        logger.info("INVOICE_UPLOAD_COMPONENT %s", json.dumps({
            "component": "save_result", "invoice_id": invoice_id,
            "elapsed_ms": round((time.perf_counter() - stage_started) * 1000, 2),
        }, separators=(",", ":")))
    except Exception as error:
        logger.exception("Invoice extraction failed for %s", invoice_id)
        try:
            failure = str(error)
            safe_failure = next((
                label for marker, label in (
                    ("Gemini invoice API returned HTTP 503", "Gemini temporarily unavailable (HTTP 503)"),
                    ("Gemini invoice API returned HTTP 429", "Gemini rate limited (HTTP 429)"),
                    ("Groq invoice API returned HTTP 429", "Groq rate limited (HTTP 429)"),
                    ("Groq invoice API returned HTTP 503", "Groq temporarily unavailable (HTTP 503)"),
                    ("GROQ_API_KEY is required", "Groq API key is not configured"),
                    ("Stored invoice source could not be read", "Could not read the stored invoice file"),
                ) if marker in failure
            ), type(error).__name__)
            repository.mark_failed(invoice_id, safe_failure)
        except Exception:
            logger.exception("Failed to record invoice failure %s", invoice_id)
    finally:
        logger.info("INVOICE_UPLOAD_COMPONENT %s", json.dumps({
            "component": "background_processing_total", "invoice_id": invoice_id,
            "elapsed_ms": round((time.perf_counter() - process_started) * 1000, 2),
        }, separators=(",", ":")))
        repository.close()


@app.post("/api/invoices/upload")
async def upload_invoice(
    request: Request,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    model_provider: str = Form("gemini"),
    user: dict = Depends(require_permission("upload_documents")),
):
    """OCR an invoice and save its reviewable JSON outside the document corpus."""
    _require_same_origin(request)
    model_provider = model_provider.strip().lower()
    if model_provider not in {"gemini", "groq", "modal"}:
        raise HTTPException(422, "Choose Gemini, Groq GPT-OSS 120B, or Qwen on Modal")
    filename = Path((file.filename or "").replace("\\", "/")).name
    extension = Path(filename).suffix.lower()
    supported = {".pdf", ".png", ".jpg", ".jpeg", ".tif", ".tiff"}
    if not filename or extension not in supported:
        raise HTTPException(415, "Invoice upload supports PDF, PNG, JPG and TIFF files")
    stage_started = time.perf_counter()
    content = await file.read(50 * 1024 * 1024 + 1)
    logger.info("INVOICE_UPLOAD_COMPONENT %s", json.dumps({
        "component": "request_file_read", "filename_extension": extension,
        "elapsed_ms": round((time.perf_counter() - stage_started) * 1000, 2),
        "content_bytes": len(content),
    }, separators=(",", ":")))
    if len(content) > 50 * 1024 * 1024:
        raise HTTPException(413, "Maximum file size is 50 MiB")
    stage_started = time.perf_counter()
    signatures = {
        ".pdf": content.startswith(b"%PDF-"),
        ".png": content.startswith(b"\x89PNG\r\n\x1a\n"),
        ".jpg": content.startswith(b"\xff\xd8\xff"),
        ".jpeg": content.startswith(b"\xff\xd8\xff"),
        ".tif": content.startswith((b"II*\x00", b"MM\x00*")),
        ".tiff": content.startswith((b"II*\x00", b"MM\x00*")),
    }
    if not signatures[extension]:
        raise HTTPException(415, "File content does not match its extension")
    logger.info("INVOICE_UPLOAD_COMPONENT %s", json.dumps({
        "component": "file_validation", "filename_extension": extension,
        "elapsed_ms": round((time.perf_counter() - stage_started) * 1000, 2),
    }, separators=(",", ":")))

    invoice_id = f"INV-{uuid.uuid4().hex}"
    storage_path = f"invoices/{invoice_id}/{_storage_filename(filename)}"
    stage_started = time.perf_counter()
    source_sha256 = hashlib.sha256(content).hexdigest()
    logger.info("INVOICE_UPLOAD_COMPONENT %s", json.dumps({
        "component": "source_sha256", "invoice_id": invoice_id,
        "elapsed_ms": round((time.perf_counter() - stage_started) * 1000, 2),
        "content_bytes": len(content),
    }, separators=(",", ":")))
    storage, bucket = _storage_client()
    uploaded = False
    repository = None
    registered = False
    upload_started = time.perf_counter()
    try:
        stage_started = time.perf_counter()
        storage.storage.from_(bucket).upload(
            storage_path, content,
            {"content-type": {
                ".pdf": "application/pdf", ".png": "image/png",
                ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
                ".tif": "image/tiff", ".tiff": "image/tiff",
            }[extension], "upsert": "false"},
        )
        uploaded = True
        logger.info("INVOICE_UPLOAD_COMPONENT %s", json.dumps({
            "component": "storage_upload", "invoice_id": invoice_id,
            "elapsed_ms": round((time.perf_counter() - stage_started) * 1000, 2),
            "content_bytes": len(content),
        }, separators=(",", ":")))
        from core.database.invoice_repository import InvoiceRepository

        repository = InvoiceRepository()
        stage_started = time.perf_counter()
        repository.create_upload({
            "invoice_id": invoice_id,
            "source_filename": filename,
            "source_format": extension[1:].upper(),
            "source_sha256": source_sha256,
            "storage_path": storage_path,
            "uploaded_by": user["sub"],
        })
        registered = True
        logger.info("INVOICE_UPLOAD_COMPONENT %s", json.dumps({
            "component": "create_upload_record", "invoice_id": invoice_id,
            "elapsed_ms": round((time.perf_counter() - stage_started) * 1000, 2),
        }, separators=(",", ":")))

        background_tasks.add_task(
            _process_invoice_upload,
            invoice_id,
            filename,
            content,
            user["sub"],
            source_sha256,
            model_provider,
        )
        return {
            "invoice_id": invoice_id,
            "processing_status": "processing",
        }
    except HTTPException:
        raise
    except Exception as error:
        logger.exception("Invoice upload or extraction failed for %s", invoice_id)
        if registered and repository is not None:
            try:
                repository.mark_failed(invoice_id, type(error).__name__)
            except Exception:
                logger.exception("Failed to record invoice failure %s", invoice_id)
        elif uploaded:
            try:
                storage.storage.from_(bucket).remove([storage_path])
            except Exception:
                logger.exception("Failed cleaning unregistered invoice source %s", invoice_id)
        raise HTTPException(503, f"Invoice processing failed for {invoice_id}") from error
    finally:
        logger.info("INVOICE_UPLOAD_COMPONENT %s", json.dumps({
            "component": "upload_request_total", "invoice_id": invoice_id,
            "elapsed_ms": round((time.perf_counter() - upload_started) * 1000, 2),
        }, separators=(",", ":")))
        if repository is not None:
            repository.close()


@app.get("/api/invoices/{invoice_id}")
def get_invoice(
    invoice_id: str,
    include_evidence: bool = True,
    user: dict = Depends(require_permission("upload_documents")),
):
    """Return the uploader's invoice draft; admins can review any invoice."""
    from core.database.invoice_repository import InvoiceRepository

    repository = InvoiceRepository()
    try:
        invoice = repository.get_invoice(invoice_id, include_evidence=include_evidence)
        if invoice is None or (
            user.get("role") != "admin" and invoice["uploaded_by"] != user.get("sub")
        ):
            raise HTTPException(404, "Invoice not found")
        invoice["source_available"] = bool(invoice.pop("storage_path", None))
        return invoice
    finally:
        repository.close()


@app.get("/api/invoices/{invoice_id}/evidence")
def get_invoice_evidence(
    invoice_id: str,
    user: dict = Depends(require_permission("upload_documents")),
):
    from core.database.invoice_repository import InvoiceRepository

    repository = InvoiceRepository()
    try:
        evidence = repository.get_invoice_evidence(invoice_id)
        if evidence is None or (
            user.get("role") != "admin" and evidence["uploaded_by"] != user.get("sub")
        ):
            raise HTTPException(404, "Invoice not found")
        evidence.pop("uploaded_by", None)
        return evidence
    finally:
        repository.close()


@app.get("/api/invoices")
def list_invoices(user: dict = Depends(require_permission("upload_documents"))):
    from core.database.invoice_repository import InvoiceRepository

    repository = InvoiceRepository()
    try:
        return {"invoices": repository.list_invoices(
            user["sub"], include_all=user.get("role") == "admin", limit=100,
        )}
    finally:
        repository.close()


def _invoice_for_user(repository, invoice_id: str, user: dict) -> dict:
    invoice = repository.get_invoice(invoice_id, include_evidence=False)
    if invoice is None or (
        user.get("role") != "admin" and invoice["uploaded_by"] != user.get("sub")
    ):
        raise HTTPException(404, "Invoice not found")
    return invoice


class InvoiceRetryRequest(BaseModel):
    model_provider: Literal["gemini", "groq", "modal"]


@app.post("/api/invoices/{invoice_id}/retry", status_code=202)
def retry_invoice_extraction(
    invoice_id: str,
    request: Request,
    background_tasks: BackgroundTasks,
    payload: InvoiceRetryRequest,
    user: dict = Depends(require_permission("upload_documents")),
):
    _require_same_origin(request)
    from core.database.invoice_repository import InvoiceRepository

    repository = InvoiceRepository()
    try:
        invoice = _invoice_for_user(repository, invoice_id, user)
        if not invoice["storage_path"]:
            raise HTTPException(409, "The original invoice file is unavailable")
        if not repository.start_retry(invoice_id):
            raise HTTPException(409, "Only failed extractions can be retried. Refresh the invoice to see its status.")
    finally:
        repository.close()

    background_tasks.add_task(
        _process_invoice_upload,
        invoice_id,
        invoice["source_filename"],
        None,
        invoice["uploaded_by"],
        invoice["source_sha256"],
        payload.model_provider,
        storage_path=invoice["storage_path"],
    )
    return {"invoice_id": invoice_id, "processing_status": "processing"}


def _validated_invoice_data(invoice_data: dict) -> dict:
    from document_processing.invoice.schema import InvoiceFields

    return InvoiceFields.model_validate(invoice_data).model_dump(mode="json")


@app.patch("/api/invoices/{invoice_id}")
def save_invoice_review(
    invoice_id: str,
    request: Request,
    payload: InvoiceReviewRequest,
    user: dict = Depends(require_permission("upload_documents")),
):
    _require_same_origin(request)
    from core.database.invoice_repository import InvoiceRepository

    try:
        invoice_data = _validated_invoice_data(payload.invoice_data)
    except Exception as error:
        raise HTTPException(422, "Invoice fields do not match invoice.v1") from error
    repository = InvoiceRepository()
    try:
        invoice = _invoice_for_user(repository, invoice_id, user)
        if invoice["processing_status"] != "review_required":
            raise HTTPException(409, "Only pending invoices can be edited")
        try:
            repository.save_review(invoice_id, invoice_data, user["sub"])
        except ValueError as error:
            raise HTTPException(409, str(error)) from error
        return {"invoice_id": invoice_id, "processing_status": "review_required", "invoice_data": invoice_data}
    finally:
        repository.close()


@app.post("/api/invoices/{invoice_id}/approve")
def approve_invoice_review(
    invoice_id: str,
    request: Request,
    payload: InvoiceReviewRequest,
    user: dict = Depends(require_permission("manage_knowledge")),
):
    _require_same_origin(request)
    from core.database.invoice_repository import InvoiceRepository

    try:
        invoice_data = _validated_invoice_data(payload.invoice_data)
    except Exception as error:
        raise HTTPException(422, "Invoice fields do not match invoice.v1") from error
    repository = InvoiceRepository()
    try:
        invoice = _invoice_for_user(repository, invoice_id, user)
        if invoice["processing_status"] != "review_required":
            raise HTTPException(409, "Only pending invoices can be approved")
        try:
            item_count = repository.approve(
                invoice_id, invoice_data=invoice_data, reviewer=user["sub"],
            )
        except (ValueError, LookupError) as error:
            raise HTTPException(422, str(error)) from error
        return {"invoice_id": invoice_id, "processing_status": "approved", "item_count": item_count}
    finally:
        repository.close()


@app.post("/api/invoices/{invoice_id}/reject")
def reject_invoice_review(
    invoice_id: str,
    request: Request,
    user: dict = Depends(require_permission("manage_knowledge")),
):
    _require_same_origin(request)
    from core.database.invoice_repository import InvoiceRepository

    repository = InvoiceRepository()
    try:
        invoice = _invoice_for_user(repository, invoice_id, user)
        if invoice["processing_status"] != "review_required":
            raise HTTPException(409, "Only pending invoices can be rejected")
        try:
            repository.reject(invoice_id, reviewer=user["sub"])
        except ValueError as error:
            raise HTTPException(409, str(error)) from error
        return {"invoice_id": invoice_id, "processing_status": "rejected"}
    finally:
        repository.close()


@app.delete("/api/invoices/{invoice_id}")
def delete_invoice(
    invoice_id: str,
    request: Request,
    user: dict = Depends(require_permission("manage_knowledge")),
):
    _require_same_origin(request)
    from core.database.invoice_repository import InvoiceRepository

    repository = InvoiceRepository()
    try:
        invoice = repository.get_invoice(invoice_id, include_evidence=False)
        if invoice is None:
            raise HTTPException(404, "Invoice not found")
        if invoice["processing_status"] == "processing":
            raise HTTPException(409, "Wait for extraction to finish before deleting this invoice")
        repository.delete(invoice_id)
    finally:
        repository.close()
    if invoice.get("storage_path"):
        try:
            storage, bucket = _storage_client()
            storage.storage.from_(bucket).remove([invoice["storage_path"]])
        except Exception:  # the record is gone; a leftover private file must not fail the request
            logger.exception("Could not remove the source file of invoice %s", invoice_id)
    return {"invoice_id": invoice_id, "deleted": True}


@app.get("/api/invoices/{invoice_id}/source")
def invoice_source(
    invoice_id: str,
    user: dict = Depends(require_permission("upload_documents")),
):
    from core.database.invoice_repository import InvoiceRepository

    repository = InvoiceRepository()
    try:
        invoice = repository.get_invoice_source(invoice_id)
        if invoice is None or (
            user.get("role") != "admin" and invoice["uploaded_by"] != user.get("sub")
        ):
            raise HTTPException(404, "Invoice not found")
        storage_path = invoice.get("storage_path")
        filename = str(invoice.get("source_filename") or invoice_id)
        source_format = str(invoice.get("source_format") or "").lower()
    finally:
        repository.close()
    if not storage_path:
        raise HTTPException(404, "Invoice source file is unavailable")
    storage, bucket = _storage_client()
    try:
        content = storage.storage.from_(bucket).download(storage_path)
    except Exception as error:
        logger.exception("Could not open invoice source %s", invoice_id)
        raise HTTPException(502, "The stored invoice file could not be opened") from error
    media_type = {
        "pdf": "application/pdf", "png": "image/png", "jpg": "image/jpeg",
        "jpeg": "image/jpeg", "tif": "image/tiff", "tiff": "image/tiff",
    }.get(source_format, "application/octet-stream")
    safe_filename = quote(re.sub(r"[\r\n/\\]+", " ", filename)[:160], safe="")
    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f"inline; filename*=UTF-8''{safe_filename}",
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@app.post("/api/admin/processing/{document_id}/retry-embedding")
def retry_document_embedding(
    document_id: str,
    request: Request,
    user: dict = Depends(require_permission("manage_knowledge")),
):
    """Embed retained parser output again without rerunning OCR or changing access scope."""
    from core.database.parser_chunks_repository import ParserChunksRepository

    _require_same_origin(request)
    document_repository = None
    parsed_repository = None
    try:
        document_repository = DocumentRepository()
        document = next((item for item in document_repository.list_knowledge_documents()
                         if item["document_id"] == document_id), None)
        if document is None:
            raise HTTPException(404, "Knowledge document not found")
        if document.get("source_type") != "user_upload" or document.get("processing_status") != "failed":
            raise HTTPException(409, "Only failed user uploads can retry embedding")
        if document.get("has_pending_pdf_job"):
            raise HTTPException(409, "Resume this PDF from the Upload page to continue processing")

        parsed_repository = ParserChunksRepository()
        parsed_chunks = parsed_repository.get_document(document_id, company=CORPUS_COMPANY)
        if not parsed_chunks:
            raise HTTPException(409, "No saved parser output is available; upload the source again")

        filename = Path(str((parsed_chunks[0].get("metadata") or {}).get("filename") or "")).name
        if not filename:
            raise HTTPException(409, "The saved parser output has no source filename")
        allowed_roles = list(document.get("allowed_roles") or [])
        if not allowed_roles:
            raise HTTPException(409, "Assign at least one reader role before retrying embedding")

        document_repository.update_processing_status(document_id, "processing")
        from core.embeddings.embedding_service import EmbeddingService, titled
        from core.tokenization.token_counter import TokenCounter
        from core.tokenization.embedding_chunker import build_embedding_chunks
        from core.database.document_chunks_repository import DocumentChunkRepository

        from core.embeddings.reembedding import index_lock

        with index_lock:
            embedding_service = EmbeddingService(search_settings.embedding_model())
            token_counter = TokenCounter(embedding_service.model_name)
            bounded_chunks = build_embedding_chunks(
                parsed_chunks,
                token_counter,
                embedding_service.max_sequence_length,
                embedding_service.model_name,
                fill=True, **search_settings.chunk_options(),
            )
            for chunk in bounded_chunks:
                chunk["metadata"].update({
                    "document_id": document_id,
                    "allowed_roles": allowed_roles,
                })
            if not bounded_chunks:
                raise ValueError("Saved parser output contains no embeddable text")

            from core.database.connection_limit import close_database_connection, connect_database
            from core.embeddings.headings import heading_of, saved_sections

            connection = connect_database(autocommit=True)
            try:
                sections = saved_sections(connection, document_id).get(document_id, [])
            finally:
                close_database_connection(connection)
            vectors = embedding_service.embed_documents(
                [titled(document.get("title"), chunk["text"], heading_of(chunk["text"], sections)) for chunk in bounded_chunks])
            if len(vectors) != len(bounded_chunks):
                raise ValueError("Embedding provider returned a different number of vectors than passages")
            chunk_repository = DocumentChunkRepository()
            try:
                chunk_repository.replace_document(document_id, [
                    (filename, index, chunk["text"], chunk["metadata"], vector)
                    for index, (chunk, vector) in enumerate(zip(bounded_chunks, vectors, strict=True))
                ])
            finally:
                chunk_repository.close()

        document_repository.update_processing_status(document_id, "ready")
        return {
            "document_id": document_id,
            "processing_status": "ready",
            "parser_chunk_count": len(parsed_chunks),
            "indexed_chunk_count": len(bounded_chunks),
            "embedding_model": embedding_service.model_name,
        }
    except HTTPException:
        raise
    except Exception as error:
        if document_repository is not None:
            try:
                document_repository.update_processing_status(document_id, "failed")
            except Exception:
                logger.exception("Could not record failed embedding retry for %s", document_id)
        logger.exception("Embedding retry failed for %s", document_id)
        raise HTTPException(503, "Embedding retry failed; the saved OCR and parser output were retained") from error
    finally:
        if parsed_repository is not None:
            parsed_repository.close()
        if document_repository is not None:
            document_repository.close()


@app.get("/api/admin/processing/{document_id}/chunks")
def inspect_processed_chunks(
    document_id: str, offset: int = 0, limit: int = 25,
    stage: Literal["parser", "indexed"] = "parser",
    source_chunk_id: int | None = None,
    user: dict = Depends(require_permission("process_documents")),
):
    from core.database.parser_chunks_repository import ParserChunksRepository

    repository = None
    try:
        chunks = []
        if stage == "parser":
            repository = ParserChunksRepository()
            chunks = repository.get_document(
                document_id, limit=limit, offset=offset, company=CORPUS_COMPANY,
            )
        actual_stage = stage
        if not chunks:
            from core.database.document_chunks_repository import DocumentChunkRepository

            indexed_repository = DocumentChunkRepository()
            try:
                if source_chunk_id is not None:
                    chunk = indexed_repository.get_document_chunk(
                        source_chunk_id, document_id, company=CORPUS_COMPANY,
                    )
                    chunks = [chunk] if chunk else []
                else:
                    chunks = indexed_repository.get_document_chunks(
                        document_id, limit=limit, offset=offset, company=CORPUS_COMPANY,
                    )
            finally:
                indexed_repository.close()
            actual_stage = "indexed"
        if not chunks:
            raise HTTPException(404, "No parsed or indexed chunks found for this corpus document")
        return {"document_id": document_id, "offset": offset, "limit": limit,
                "stage": actual_stage, "chunks": chunks}
    except ValueError as error:
        raise HTTPException(422, str(error)) from error
    finally:
        if repository is not None:
            repository.close()


def _uploaded_source_response(document_id: str, user: dict) -> Response:
    repository = DocumentRepository()
    try:
        source = repository.uploaded_source(
            document_id,
            company=CORPUS_COMPANY,
            role=user["role"], username=user["sub"],
        )
        policy = None if source else repository.accessible_synthetic_policy_source(
            document_id, company=CORPUS_COMPANY, role=user["role"],
        )
    finally:
        repository.close()
    if policy is not None:
        return _synthetic_policy_file_response(document_id)
    if source is None:
        raise HTTPException(404, "Uploaded source not found in the active company corpus")
    return _stored_source_response(document_id, source)


def _stored_source_response(document_id: str, source: dict, *, preview_pdf: bool = False) -> Response:
    extension = str(source["format"] or "").casefold()
    storage, bucket = _storage_client()
    try:
        content = storage.storage.from_(bucket).download(source["storage_path"])
    except Exception as error:
        logger.exception("Could not open uploaded source %s", document_id)
        raise HTTPException(502, "The stored source file could not be opened") from error

    if preview_pdf:
        if len(content) > 50 * 1024 * 1024:
            raise HTTPException(413, "Document exceeds 50 MiB")
        try:
            processing_url = os.getenv("DOCUMENT_PROCESSING_URL", "").strip()
            if processing_url:
                preview = post_internal_service(processing_url, "/docx-preview", {
                    "filename": "document.docx",
                    "content": base64.b64encode(content).decode("ascii"),
                }, timeout=70)
                content = base64.b64decode(preview["pdf"], validate=True)
            else:
                from document_processing.legacy_office import render_docx_preview

                content = render_docx_preview(content)
        except (RuntimeError, ValueError, TypeError, KeyError) as error:
            logger.exception("Could not render DOCX preview for %s", document_id)
            raise HTTPException(502, "The DOCX preview could not be rendered") from error
        extension = "pdf"

    media_type = MEDIA_TYPES.get(f".{extension}", "application/octet-stream")
    disposition = "attachment" if extension == "svg" else "inline"
    title = re.sub(r"[\r\n/\\]+", " ", str(source["title"] or document_id)).strip()
    filename = quote(f"{title[:120]}.{extension}", safe="")
    return Response(
        content=content,
        media_type=media_type,
        headers={
            "Content-Disposition": f"{disposition}; filename*=UTF-8''{filename}",
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


@app.get("/api/documents/{document_id}/source")
def open_authorized_uploaded_source(
    document_id: str,
    user: dict = Depends(require_permission("view_corpus")),
):
    """Stream an uploaded source only when its document RBAC allows the caller."""
    return _uploaded_source_response(document_id, user)


@app.get("/api/admin/processing/{document_id}/source")
def open_uploaded_source(
    document_id: str,
    user: dict = Depends(require_permission("process_documents")),
):
    """Processing-owner review route for the source inspector."""
    return _uploaded_source_response(document_id, user)


@app.get("/api/admin/access-matrix")
def access_matrix(user: dict = Depends(require_permission("manage_access"))):
    return {
        "current_user": user["sub"],
        "permissions": sorted(PERMISSION_CATALOG),
        "roles": [
            {"role": role, "permissions": sorted(permissions)}
            for role, permissions in get_role_permission_matrix().items()
        ],
    }


@app.put("/api/admin/access-matrix")
def update_access_matrix(
    request: AccessMatrixUpdate,
    http_request: Request,
    user: dict = Depends(require_permission("manage_access")),
):
    _require_same_origin(http_request)
    requested: dict[str, set[str]] = {}
    for assignment in request.roles:
        if assignment.role not in ROLE_PERMISSIONS or assignment.role in requested:
            raise HTTPException(422, "Choose each known role exactly once")
        if assignment.permissions - PERMISSION_CATALOG:
            raise HTTPException(422, "Choose only supported workspace permissions")
        requested[assignment.role] = assignment.permissions
    if set(requested) != set(ROLE_PERMISSIONS):
        raise HTTPException(422, "Include every workspace role exactly once")
    if "manage_access" not in requested["admin"]:
        raise HTTPException(422, "The admin role must retain access management")

    from core.database.connection_limit import close_database_connection, connect_database

    connection = None
    try:
        connection = connect_database()
        rows = [
            (role, permission)
            for role, permissions in requested.items()
            for permission in permissions
        ]
        with connection.transaction():
            with connection.cursor() as cursor:
                cursor.execute("DELETE FROM private.role_permission_grants")
                cursor.executemany(
                    "INSERT INTO private.role_permission_grants (role, permission) VALUES (%s, %s)",
                    rows,
                )
        return {
            "updated": True,
            "roles": [
                {"role": role, "permissions": sorted(permissions)}
                for role, permissions in requested.items()
            ],
        }
    except HTTPException:
        raise
    except Exception as error:
        logger.exception("Could not update role permission grants for %s", user["sub"])
        raise HTTPException(503, "Role permissions could not be saved") from error
    finally:
        if connection is not None:
            close_database_connection(connection)


@app.get("/api/admin/answer-feedback")
def answer_feedback_snapshot(user: dict = Depends(require_permission("view_agent_monitoring"))):
    from core.database.answer_feedback_repository import AnswerFeedbackRepository

    repository = None
    try:
        repository = AnswerFeedbackRepository()
        return repository.snapshot()
    except Exception as error:
        logger.exception("Could not load answer feedback")
        raise HTTPException(503, "Answer feedback is unavailable") from error
    finally:
        if repository is not None:
            repository.close()


def _require_admin(user: dict = Depends(require_permission("view_agent_monitoring"))) -> dict:
    if user["role"] != "admin":
        raise HTTPException(403, "Only an administrator can change the system settings")
    return user


@app.get("/api/admin/search-settings")
def read_search_settings(user: dict = Depends(_require_admin)):
    return {"values": search_settings.load(), "defaults": search_settings.defaults(), "limits": search_settings.LIMITS}


@app.put("/api/admin/search-settings")
def write_search_settings(values: dict, user: dict = Depends(_require_admin)):
    try:
        # Chunking changes only together with the stored chunks, through /api/admin/re-chunk.
        current = search_settings.load()
        return {"values": search_settings.save({**current, **values, "chunk_size": current["chunk_size"],
                                                "chunk_overlap": current["chunk_overlap"]})}
    except ValueError as error:
        raise HTTPException(422, str(error)) from None


@app.get("/api/admin/report-settings")
def read_report_settings(user: dict = Depends(_require_admin)):
    return search_settings.report_state()


@app.put("/api/admin/report-settings")
def use_report_settings(background: BackgroundTasks, user: dict = Depends(_require_admin)):
    search_settings.save_report()
    if os.getenv("RERANKER_URL"):
        background.add_task(_warm_reranker, search_settings.REPORT["reranker"])
    return search_settings.report_state()


@app.get("/api/admin/answer-instruction")
def read_answer_instruction(user: dict = Depends(_require_admin)):
    return {"text": search_settings.instruction(), "default": search_settings.DEFAULT_INSTRUCTION,
            "max_chars": search_settings.INSTRUCTION_MAX_CHARS, "chars_per_token": search_settings.CHARS_PER_TOKEN}


@app.put("/api/admin/answer-instruction")
def write_answer_instruction(body: dict, user: dict = Depends(_require_admin)):
    try:
        return {"text": search_settings.save_instruction(body.get("text"))}
    except ValueError as error:
        raise HTTPException(422, str(error)) from None


def _guardrail_state() -> dict:
    from core.agents import guardrails
    model, backup = guardrails.models()
    return {"enabled": search_settings.guardrails_enabled(), "model": model, "backup_model": backup, "locked": os.getenv("GUARDRAILS_ENABLED", "1") == "0",
            "instruction": guardrails.policy().strip(), "default_instruction": guardrails.POLICY.strip(),
            "max_chars": search_settings.INSTRUCTION_MAX_CHARS}


@app.get("/api/admin/guardrails")
def read_guardrails(user: dict = Depends(_require_admin)):
    return _guardrail_state()


@app.put("/api/admin/guardrails")
def write_guardrails(body: dict, user: dict = Depends(_require_admin)):
    from core.agents import guardrails
    try:
        if "instruction" in body:
            search_settings.save_guardrail_policy(body["instruction"], guardrails.POLICY)
        if "enabled" in body or "instruction" not in body:
            search_settings.save_guardrails(body.get("enabled"))
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    return _guardrail_state()


@app.post("/api/admin/guardrails/check")
async def try_guardrails(body: dict, user: dict = Depends(_require_admin)):
    """What the layer would decide, without asking any agent. Works while it is switched off."""
    from core.agents import guardrails
    question = body.get("question")
    if not isinstance(question, str) or not 1 <= len(question.strip()) <= 2000:
        raise HTTPException(422, "The question must have from 1 to 2000 characters")
    draft = body.get("instruction")
    if draft is not None and (not isinstance(draft, str) or len(draft) > search_settings.INSTRUCTION_MAX_CHARS):
        raise HTTPException(422, f"The instruction can be at most {search_settings.INSTRUCTION_MAX_CHARS} characters")
    started = time.monotonic()
    category, source = await guardrails.inspect(question.strip(), (draft or "").strip() or None)
    return {"category": category, "source": source, "elapsed_ms": round((time.monotonic() - started) * 1000),
            "reply": guardrails.refusal(category, question) if category else None}


@app.get("/api/admin/llm-usage")
def llm_usage(user: dict = Depends(require_permission("view_agent_monitoring"))):
    from core.agents.knowledge.rag_service import MAX_CONTEXT_CHARS
    from core.llm import usage_log

    return {**usage_log.snapshot(), "model": search_settings.answer_model(),
            "default_model": os.getenv("GROQ_MODEL", "qwen/qwen3.8-27b"),
            "models": search_settings.ANSWER_MODELS if user["role"] == "admin" else [],
            "temperature": search_settings.generation().get("temperature", 0),
            "max_output_tokens": search_settings.generation().get("max_output_tokens", 1000),
            "top_p": search_settings.generation().get("top_p", 1),
            "reasoning_effort": search_settings.generation().get("reasoning_effort", ""),
            "max_context_tokens": search_settings.generation().get(
                "max_context_tokens", round(MAX_CONTEXT_CHARS / search_settings.CHARS_PER_TOKEN)),
            "session_token_limit": search_settings.session_token_limit()}


@app.put("/api/admin/answer-model")
def write_answer_model(body: dict, user: dict = Depends(_require_admin)):
    try:
        return {"model": search_settings.save_answer_model(body.get("model", ""))}
    except ValueError as error:
        raise HTTPException(422, str(error)) from None


def _local_model_state() -> dict:
    from core.llm import key_store
    url, running = os.getenv("LOCAL_LLM_URL", ""), False
    if url:
        try:  # /health does not wake a model that left the memory because nobody asked
            with urlopen(url.rstrip("/").removesuffix("/v1") + "/health", timeout=2) as response:
                running = response.status == 200
        except OSError:
            pass
    return {"installed": bool(url), "running": running, "model": os.getenv("LOCAL_LLM_MODEL", ""),
            "mode": search_settings.local_model(), "has_keys": bool(key_store.server_keys() or key_store.web_keys())}


@app.get("/api/admin/local-model")
def read_local_model(user: dict = Depends(_require_admin)):
    return _local_model_state()


@app.put("/api/admin/local-model")
def write_local_model(body: dict, user: dict = Depends(_require_admin)):
    try:
        search_settings.save_local_model(body.get("mode"))
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    return _local_model_state()


@app.get("/api/admin/groq-keys")
def read_groq_keys(user: dict = Depends(_require_admin)):
    from core.llm import key_store

    return key_store.public_list()


@app.post("/api/admin/groq-keys")
def add_groq_key(body: dict, user: dict = Depends(_require_admin)):
    from core.llm import key_store

    try:
        key_store.add(body.get("label"), body.get("key"))
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    return key_store.public_list()


@app.put("/api/admin/groq-keys/{key_id}")
def update_groq_key(key_id: str, body: dict, user: dict = Depends(_require_admin)):
    from core.llm import key_store

    try:
        key_store.update(key_id, body.get("label"), body.get("key"))
    except LookupError as error:
        raise HTTPException(404, str(error)) from None
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    return key_store.public_list()


@app.delete("/api/admin/groq-keys/{key_id}")
def delete_groq_key(key_id: str, user: dict = Depends(_require_admin)):
    from core.llm import key_store

    try:
        key_store.remove(key_id)
    except LookupError as error:
        raise HTTPException(404, str(error)) from None
    return key_store.public_list()


@app.get("/api/admin/server")
def read_server(user: dict = Depends(_require_admin)):
    from core.services.server_status import snapshot
    return snapshot()


@app.get("/api/admin/reranker")
def read_reranker(user: dict = Depends(_require_admin)):
    from core.retrieval.reranker import CHAT_PASSAGES, SWITCHABLE
    return {"model": search_settings.reranker() or os.getenv("RERANKER_MODEL", "mminilm"),
            "models": [{"id": name, "label": label, "max_passages": CHAT_PASSAGES.get(name)}
                       for name, label in SWITCHABLE.items()]}


def _warm_reranker(name: str) -> None:
    # Load the model now, so the first question does not wait for it.
    try:
        post_internal_service(os.environ["RERANKER_URL"], "/rerank", {"query": "a", "texts": ["a"], "model_name": name})
    except RuntimeError:
        logging.getLogger(__name__).warning("The reranker did not load %s ahead of the first question", name)


@app.put("/api/admin/reranker")
def write_reranker(body: dict, background: BackgroundTasks, user: dict = Depends(_require_admin)):
    try:
        search_settings.save_reranker(body.get("model"))
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    if os.getenv("RERANKER_URL"):
        background.add_task(_warm_reranker, body["model"])
    return body


@app.get("/api/admin/question-rewrite")
def read_question_rewrite(user: dict = Depends(_require_admin)):
    return {"enabled": search_settings.rewrite_question(), "model": search_settings.rewrite_model(),
            "default_model": os.getenv("GROQ_MODEL", "qwen/qwen3.8-27b"), "models": search_settings.ANSWER_MODELS,
            "instruction": search_settings.rewrite_instruction(),
            "default_instruction": search_settings.REWRITE_INSTRUCTION,
            "max_chars": search_settings.INSTRUCTION_MAX_CHARS,
            "glossary": search_settings.glossary(), "glossary_max_chars": search_settings.GLOSSARY_MAX_CHARS}


@app.put("/api/admin/question-rewrite")
def write_question_rewrite(body: dict, user: dict = Depends(_require_admin)):
    try:
        search_settings.save_rewrite(body)
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    return read_question_rewrite(user)


@app.post("/api/admin/explain-answer")
def explain_answer(body: ExplainRequest, request: Request, user: dict = Depends(_require_admin)):
    """Ask the answer model why it replied that way to a trial question. Nothing is stored."""
    from core.agents.knowledge.explanation import explain
    from core.llm.groq_provider import GroqProvider

    _require_same_origin(request)
    try:
        llm = GroqProvider(model=search_settings.answer_model() or None)
        try:
            return explain(llm, body)
        finally:
            llm.close()
    except Exception as error:
        logger.warning("Could not explain an answer: %s", type(error).__name__)
        raise HTTPException(503, "The model could not explain this answer. Try again in a minute.") from error


@app.get("/api/admin/vector-database")
def read_vector_database(offset: int = Query(default=0, ge=0), user: dict = Depends(_require_admin)):
    from core.embeddings import reembedding
    from core.embeddings.settings import embedding_models

    job = reembedding.status()  # before the page, so a finished job never comes with old vectors
    try:
        page = reembedding.page(offset, reembedding.BATCH)
    except Exception as error:
        logger.exception("Could not read the vector database")
        raise HTTPException(503, "The vector database could not be read") from error
    return {**page, "job": job, "model": search_settings.embedding_model(),
            "embedded_at": search_settings.embedded_at(),
            "models": [{"id": model, "label": label} for model, label in embedding_models().items()]}


@app.post("/api/admin/re-embed", status_code=202)
def reembed_all(body: dict, request: Request, user: dict = Depends(_require_admin)):
    """Embed every indexed passage again; searches keep the old vectors until all new ones are ready."""
    from core.embeddings import reembedding
    from core.embeddings.settings import embedding_models

    _require_same_origin(request)
    if body.get("model") not in embedding_models():
        raise HTTPException(422, "Unknown embedding model")
    try:
        reembedding.start(body["model"])
    except RuntimeError as error:
        raise HTTPException(409, str(error)) from None
    return reembedding.status()


@app.get("/api/admin/chunk-lengths")
def read_chunk_lengths(user: dict = Depends(_require_admin)):
    from core.embeddings import reembedding

    try:
        return reembedding.chunk_lengths()
    except Exception as error:
        logger.exception("Could not measure the saved text")
        raise HTTPException(503, "The saved text could not be read") from error


@app.post("/api/admin/re-chunk", status_code=202)
def rechunk_all(body: dict, request: Request, user: dict = Depends(_require_admin)):
    """Cut every document's saved text again and embed it; searches keep the old chunks until all are ready."""
    from core.embeddings import reembedding

    _require_same_origin(request)
    try:
        values = search_settings.validate({**search_settings.load(), "chunk_size": body.get("chunk_size"),
                                           "chunk_overlap": body.get("chunk_overlap")})
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    try:
        reembedding.start(search_settings.embedding_model(), (values["chunk_size"], values["chunk_overlap"]))
    except RuntimeError as error:
        raise HTTPException(409, str(error)) from None
    return reembedding.status()


@app.get("/api/admin/ocr-engine")
def read_ocr_engine(user: dict = Depends(_require_admin)):
    return {"engine": search_settings.ocr_engine() or os.getenv("DOCUMENT_PROCESSING_OCR_ENGINE", "vietocr")}


@app.put("/api/admin/ocr-engine")
def write_ocr_engine(body: dict, user: dict = Depends(_require_admin)):
    try:
        search_settings.save_ocr_engine(body.get("engine"))
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    return body


@app.put("/api/admin/answer-generation")
def write_answer_generation(body: dict, user: dict = Depends(_require_admin)):
    try:
        search_settings.save_generation(body.get("temperature"), body.get("max_output_tokens"), body.get("top_p", 1),
                                        body.get("reasoning_effort", ""), body.get("max_context_tokens", 0),
                                        body.get("session_token_limit", 0))
    except ValueError as error:
        raise HTTPException(422, str(error)) from None
    return body


@app.get("/api/admin/retrieval-log")
def retrieval_log_entries(user: dict = Depends(require_permission("view_agent_monitoring"))):
    from core.retrieval import retrieval_log

    return {"entries": retrieval_log.entries()}


@app.get("/api/admin/agent-monitoring")
def agent_monitoring(user: dict = Depends(require_permission("view_agent_monitoring"))):
    from core.database.agent_run_repository import AgentRunRepository

    repository = None
    try:
        repository = AgentRunRepository()
        return repository.monitoring_snapshot()
    except Exception as error:
        logger.exception("Could not load agent monitoring")
        raise HTTPException(503, "Agent monitoring data is unavailable") from error
    finally:
        if repository is not None:
            repository.close()
