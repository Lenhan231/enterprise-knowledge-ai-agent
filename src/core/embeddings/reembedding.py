"""Compute every indexed passage's vector again with another model, then switch the whole system to it at once."""

import logging
import os
import re
import threading
import time
from datetime import datetime, timezone

import numpy as np

from core.database import search_settings
from core.database.connection_limit import close_database_connection, connect_database
from core.embeddings.embedding_service import EmbeddingService

_log = logging.getLogger(__name__)
BATCH = 4
# Held while a document is embedded and indexed, and while the new vectors are switched in, so that no document
# can be indexed with the previous model after the switch.
index_lock = threading.Lock()
# shortcut: progress and new vectors live in this one API process; a restart drops the run and keeps the old
# vectors. Move them to a table if API workers are added or the store passes about 100,000 passages.
_state = {"running": False, "done": 0, "total": 0, "model": "", "error": ""}
_vectors: dict[int, np.ndarray] = {}
_start_lock = threading.Lock()


def status() -> dict:
    return dict(_state)


def start(model: str) -> None:
    with _start_lock:
        if _state["running"]:
            raise RuntimeError("Re-embedding is already running")
        _vectors.clear()
        _state.update(running=True, done=0, total=0, model=model, error="")
    threading.Thread(target=_run, args=(model,), daemon=True).start()


def _run(model: str) -> None:
    connection = None
    try:
        connection = connect_database(autocommit=True)
        service = EmbeddingService(model)
        _embed_missing(connection, service)
        with index_lock:
            _embed_missing(connection, service)  # passages indexed while the first pass ran
            _switch(connection, model)
    except Exception:
        _log.exception("Re-embedding with %s stopped; the previous vectors stay in use", model)
        _state["error"] = "Re-embedding stopped. Search still uses the previous vectors."
    finally:
        if connection is not None:
            close_database_connection(connection)
        _vectors.clear()
        _state["running"] = False


def _embed_missing(connection, service) -> None:
    rows = connection.execute("""SELECT id, content FROM public.document_chunks
                                 ORDER BY metadata->>'document_id', chunk_index""").fetchall()
    _state["total"] = len(rows)
    missing = [row for row in rows if row[0] not in _vectors]
    for start_at in range(0, len(missing), BATCH):
        batch = missing[start_at:start_at + BATCH]
        for vector, (chunk_id, _) in zip(_embed(service, [content for _, content in batch]), batch, strict=True):
            _vectors[chunk_id] = np.asarray(vector, dtype=np.float32)
        _state["done"] = len(rows) - len(missing) + start_at + len(batch)


def _embed(service, texts: list[str]) -> list[list[float]]:
    for attempt in range(3):  # the first call may outlast the request while the service downloads the model
        try:
            return service.embed_documents(texts)
        except RuntimeError:
            if attempt == 2:
                raise
            time.sleep(5)


def _switch(connection, model: str) -> None:
    items = list(_vectors.items())
    with connection.transaction(), connection.cursor() as cursor:
        for start_at in range(0, len(items), 200):
            batch = items[start_at:start_at + 200]
            cursor.execute(
                """UPDATE public.document_chunks c
                   SET embedding = v.embedding::vector,
                       metadata = c.metadata || jsonb_build_object('embedding_model', %s::text)
                   FROM unnest(%s::bigint[], %s::text[]) AS v(id, embedding) WHERE c.id = v.id""",
                (model, [chunk_id for chunk_id, _ in batch],
                 ["[" + ",".join(map(str, vector.tolist())) + "]" for _, vector in batch]))
        cursor.execute("""SELECT count(*) FROM public.document_chunks
                          WHERE metadata->>'embedding_model' IS DISTINCT FROM %s""", (model,))
        if left := cursor.fetchone()[0]:
            raise RuntimeError(f"{left} passages were indexed by another server during the switch")
        search_settings.save_embedding_model(cursor, model, datetime.now(timezone.utc).isoformat())
    search_settings.forget()


def _supabase_table(table_id: int) -> str:
    """The passages' table in the Supabase dashboard, which asks for its own sign-in; empty on another host."""
    project = re.fullmatch(r"https://([a-z0-9]+)\.supabase\.co/?", os.getenv("SUPABASE_URL", ""))
    return f"https://supabase.com/dashboard/project/{project[1]}/editor/{table_id}" if project else ""


def page(offset: int, limit: int) -> dict:
    """A few passages with the start of their vectors; the new vector as soon as a running job has it."""
    connection = connect_database(autocommit=True)
    try:
        total, documents, table_id = connection.execute(
            """SELECT count(*), count(DISTINCT metadata->>'document_id'), 'public.document_chunks'::regclass::oid::bigint
               FROM public.document_chunks""").fetchone()
        rows = connection.execute(
            """SELECT c.id, c.metadata->>'document_id', coalesce(d.title, c.document_name), c.chunk_index,
                      left(c.content, 240), (c.embedding::real[])[1:16], c.status IS DISTINCT FROM 'disabled'
               FROM public.document_chunks c LEFT JOIN public.documents d ON d.document_id = c.metadata->>'document_id'
               ORDER BY c.metadata->>'document_id', c.chunk_index LIMIT %s OFFSET %s""", (limit, offset)).fetchall()
    finally:
        close_database_connection(connection)
    chunks = []
    for chunk_id, document_id, title, index, text, vector, enabled in rows:
        new = _vectors.get(chunk_id)
        chunks.append({"document_id": document_id, "title": title, "chunk_index": index, "text": text,
                       "enabled": enabled, "is_new": new is not None,
                       "vector": [round(float(x), 3) for x in (vector if new is None else new[:16])]})
    return {"total": total, "documents": documents, "offset": offset, "chunks": chunks,
            "supabase_url": _supabase_table(table_id)}
