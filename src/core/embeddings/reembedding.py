"""Compute every indexed passage's vector again, with another model or after cutting the saved text into other
chunks, then switch the whole system to the result at once."""

import logging
import os
import re
import threading
import time
from datetime import datetime, timezone

import numpy as np
from psycopg.types.json import Jsonb

from core.database import search_settings
from core.database.connection_limit import close_database_connection, connect_database
from core.embeddings.embedding_service import EmbeddingService, titled
from core.embeddings.headings import heading_of, saved_sections
from core.embeddings.settings import DIMENSIONS

_log = logging.getLogger(__name__)
BATCH = 4
# Held while a document is embedded and indexed, and while the new vectors are switched in, so that no document
# can be indexed with the previous model after the switch.
index_lock = threading.Lock()
# shortcut: progress and new vectors live in this one API process; a restart drops the run and keeps the old
# vectors. Move them to a table if API workers are added or the store passes about 100,000 passages.
_state = {"running": False, "done": 0, "total": 0, "model": "", "error": "", "chunks": None}
_vectors: dict[int, np.ndarray] = {}
_start_lock = threading.Lock()


def status() -> dict:
    return dict(_state)


def start(model: str, chunks: tuple[int, int] | None = None) -> None:
    """Embed again with `model`; with `chunks` (size, overlap) cut every document again first."""
    with _start_lock:
        if _state["running"]:
            raise RuntimeError(("Re-chunking" if _state["chunks"] else "Re-embedding") + " is already running")
        _vectors.clear()
        _state.update(running=True, done=0, total=0, model=model, error="", chunks=chunks)
    threading.Thread(target=_run, args=(model, chunks), daemon=True).start()


def _run(model: str, chunks: tuple[int, int] | None = None) -> None:
    connection = None
    try:
        connection = connect_database(autocommit=True)
        service = EmbeddingService(model)
        if chunks:
            _rechunk(connection, service, *chunks)
            return
        _embed_missing(connection, service)
        with index_lock:
            _embed_missing(connection, service)  # passages indexed while the first pass ran
            _switch(connection, model)
    except Exception:
        _log.exception("Re-embedding with %s stopped; the previous vectors stay in use", model)
        _state["error"] = ("Re-chunking stopped. Search still uses the previous chunks." if chunks
                           else "Re-embedding stopped. Search still uses the previous vectors.")
    finally:
        if connection is not None:
            close_database_connection(connection)
        _vectors.clear()
        _state["running"] = False


def _embed_missing(connection, service) -> None:
    rows = connection.execute("""SELECT c.id, c.content, d.title, c.metadata->>'document_id' FROM public.document_chunks c
                                 LEFT JOIN public.documents d ON d.document_id = c.metadata->>'document_id'
                                 ORDER BY c.metadata->>'document_id', c.chunk_index""").fetchall()
    _state["total"] = len(rows)
    missing = [row for row in rows if row[0] not in _vectors]
    sections = saved_sections(connection) if missing else {}
    for start_at in range(0, len(missing), BATCH):
        batch = missing[start_at:start_at + BATCH]
        texts = [titled(title, content, heading_of(content, sections.get(document_id, [])))
                 for _, content, title, document_id in batch]
        for vector, (chunk_id, *_) in zip(_embed(service, texts), batch, strict=True):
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
        stored = cursor.execute("""SELECT atttypmod FROM pg_attribute WHERE attname = 'embedding'
                                   AND attrelid = 'public.document_chunks'::regclass""").fetchone()[0]
        size = DIMENSIONS.get(model, stored)
        resize = size != stored
        if resize:  # the index needs a fixed size, and the column has to hold both sizes during the update
            cursor.execute("DROP INDEX IF EXISTS public.document_chunks_embedding_hnsw_idx")
            cursor.execute("ALTER TABLE public.document_chunks ALTER COLUMN embedding TYPE vector")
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
        if resize:
            cursor.execute(f"ALTER TABLE public.document_chunks ALTER COLUMN embedding TYPE vector({size})")
            cursor.execute("""CREATE INDEX document_chunks_embedding_hnsw_idx
                              ON public.document_chunks USING hnsw (embedding vector_cosine_ops)""")
        search_settings.save_embedding_model(cursor, model, datetime.now(timezone.utc).isoformat())
    search_settings.forget()


def _saved_texts(connection) -> list[tuple[str, str, str | None, list[dict]]]:
    """Every indexed document: its id, file name, title and the text kept from parsing (empty when none was kept)."""
    documents = connection.execute("""SELECT c.metadata->>'document_id', max(c.document_name), max(d.title)
                                      FROM public.document_chunks c
                                      LEFT JOIN public.documents d ON d.document_id = c.metadata->>'document_id'
                                      GROUP BY 1 ORDER BY 1""").fetchall()
    return [(document_id, name, title, [{"text": text, "metadata": metadata} for text, metadata in connection.execute(
        """SELECT content, metadata FROM public.document_parser_chunks
           WHERE document_id = %s ORDER BY chunk_index""", (document_id,)).fetchall()])
            for document_id, name, title in documents]


def chunk_lengths() -> dict:
    """Token length of every indexed document, so the page can show how many chunks a setting gives."""
    from core.tokenization.embedding_chunker import filled_length
    from core.tokenization.token_counter import TokenCounter

    service = EmbeddingService(search_settings.embedding_model())
    connection = connect_database(autocommit=True)
    try:
        texts = [blocks for _, _, _, blocks in _saved_texts(connection)]
    finally:
        close_database_connection(connection)
    counter = TokenCounter(service.model_name)
    lengths = [filled_length(blocks, counter, service.max_sequence_length, service.model_name) for blocks in texts if blocks]
    return {"lengths": [length for length, _ in lengths], "window": lengths[0][1] if lengths else 0,
            "without_text": sum(not blocks for blocks in texts)}


def _rechunk(connection, service, size: int, overlap: int) -> None:
    from core.tokenization.embedding_chunker import build_embedding_chunks
    from core.tokenization.token_counter import TokenCounter

    counter = TokenCounter(service.model_name)
    vectors: dict[str, list[float]] = {}

    def cut_and_embed():
        documents, sections = [], saved_sections(connection)
        for document_id, name, title, blocks in _saved_texts(connection):
            chunks = build_embedding_chunks(blocks, counter, service.max_sequence_length, service.model_name,
                                            chunk_size=size, chunk_overlap=overlap, fill=True)
            if not chunks:
                raise RuntimeError(f"No saved text for {document_id}")
            for chunk in chunks:
                chunk["embedded"] = titled(title, chunk["text"], heading_of(chunk["text"], sections.get(document_id, [])))
            documents.append((document_id, name, chunks))
        texts = [chunk["embedded"] for _, _, chunks in documents for chunk in chunks]
        missing = [text for text in dict.fromkeys(texts) if text not in vectors]
        _state.update(total=len(texts), done=len(texts) - len(missing))
        for start_at in range(0, len(missing), BATCH):
            batch = missing[start_at:start_at + BATCH]
            vectors.update(zip(batch, _embed(service, batch), strict=True))
            _state["done"] += len(batch)
        return documents

    cut_and_embed()
    with index_lock:
        # Again for documents added or removed during the first pass; everything already embedded is reused.
        _replace_chunks(connection, cut_and_embed(), vectors, size, overlap)


def _replace_chunks(connection, documents, vectors, size: int, overlap: int) -> None:
    with connection.transaction(), connection.cursor() as cursor:
        cursor.execute("SELECT document_id, allowed_roles FROM public.documents WHERE document_id = ANY(%s) FOR UPDATE",
                       ([document_id for document_id, _, _ in documents],))
        roles = dict(cursor.fetchall())  # a document deleted meanwhile is missing here and stays deleted
        cursor.execute("DELETE FROM public.document_chunks WHERE metadata->>'document_id' = ANY(%s)", (list(roles),))
        for document_id, name, chunks in documents:
            if document_id not in roles:
                continue
            cursor.executemany(
                """INSERT INTO public.document_chunks (document_name, chunk_index, content, metadata, embedding)
                   VALUES (%s, %s, %s, %s, %s::vector)""",
                [(name, index, chunk["text"],
                  Jsonb({**chunk["metadata"], "document_id": document_id, "allowed_roles": roles[document_id]}),
                  "[" + ",".join(map(str, vectors[chunk["embedded"]])) + "]") for index, chunk in enumerate(chunks)])
        cursor.execute("SELECT count(*) FROM public.document_chunks WHERE (metadata->>'document_id' = ANY(%s)) IS NOT TRUE",
                       (list(roles),))
        if left := cursor.fetchone()[0]:
            raise RuntimeError(f"{left} passages belong to documents this run did not cut")
        search_settings.save_chunking(cursor, size, overlap, datetime.now(timezone.utc).isoformat())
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
                      left(c.content, 240), (c.embedding::real[])[1:16], c.status IS DISTINCT FROM 'disabled',
                      vector_dims(c.embedding)
               FROM public.document_chunks c LEFT JOIN public.documents d ON d.document_id = c.metadata->>'document_id'
               ORDER BY c.metadata->>'document_id', c.chunk_index LIMIT %s OFFSET %s""", (limit, offset)).fetchall()
    finally:
        close_database_connection(connection)
    chunks = []
    for chunk_id, document_id, title, index, text, vector, enabled, _ in rows:
        new = _vectors.get(chunk_id)
        chunks.append({"document_id": document_id, "title": title, "chunk_index": index, "text": text,
                       "enabled": enabled, "is_new": new is not None,
                       "vector": [round(float(x), 3) for x in (vector if new is None else new[:16])]})
    return {"total": total, "documents": documents, "offset": offset, "chunks": chunks,
            "dimensions": rows[0][-1] if rows else 0,
            "supabase_url": _supabase_table(table_id)}
