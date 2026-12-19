"""Chunking and search depth an administrator can change for the whole system."""

from __future__ import annotations

import logging
import os
import time

from psycopg.types.json import Jsonb

from core.database.connection_limit import close_database_connection, connect_database

_log = logging.getLogger(__name__)
# name: (lowest, highest)
LIMITS = {"chunk_size": (64, 512), "chunk_overlap": (0, 448), "embedding_top": (5, 50), "rerank_top": (1, 10)}
_cache: tuple[float, dict] | None = None


def defaults() -> dict:
    # The benchmarked configuration: 512-token windows every 256 tokens, 30 articles reranked.
    return {"chunk_size": 512, "chunk_overlap": 256, "embedding_top": 30,
            "rerank_top": int(os.getenv("KNOWLEDGE_TOP_K", "5"))}


def validate(values: dict) -> dict:
    for name, (low, high) in LIMITS.items():
        if type(values.get(name)) is not int or not low <= values[name] <= high:
            raise ValueError(f"{name} must be a whole number from {low} to {high}")
    if values["chunk_overlap"] > values["chunk_size"] - 32:
        raise ValueError("chunk_overlap must be at least 32 tokens smaller than chunk_size")
    return {name: values[name] for name in LIMITS}


def _query(sql: str, parameters=()):
    connection = connect_database(os.environ["DATABASE_URL"])
    try:
        with connection.transaction(), connection.cursor() as cursor:
            cursor.execute("""CREATE TABLE IF NOT EXISTS public.search_settings
                              (id boolean PRIMARY KEY DEFAULT true CHECK (id), settings jsonb NOT NULL)""")
            cursor.execute("ALTER TABLE public.search_settings ENABLE ROW LEVEL SECURITY")  # server connection only
            cursor.execute(sql, parameters)
            return cursor.fetchone() if cursor.description else None
    finally:
        close_database_connection(connection)


def load() -> dict:
    """Saved settings, or the defaults when none are saved or the database cannot be read."""
    global _cache
    if _cache and time.monotonic() - _cache[0] < 30:
        return dict(_cache[1])
    values = defaults()
    if os.getenv("DATABASE_URL"):
        try:
            row = _query("SELECT settings FROM public.search_settings")
            if row:
                saved = row["settings"] if isinstance(row, dict) else row[0]
                values = validate({**values, **saved})
        except Exception as error:
            _log.warning("Using default search settings: %s", type(error).__name__)
    _cache = (time.monotonic(), values)
    return dict(values)


def save(values: dict) -> dict:
    global _cache
    values = validate(values)
    _query("""INSERT INTO public.search_settings (settings) VALUES (%s)
              ON CONFLICT (id) DO UPDATE SET settings = EXCLUDED.settings""", (Jsonb(values),))
    _cache = (time.monotonic(), values)
    return dict(values)


def chunk_options() -> dict:
    """Arguments for build_embedding_chunks; empty while the benchmarked values are in use."""
    values, standard = load(), defaults()
    return {name: values[name] for name in ("chunk_size", "chunk_overlap")
            if (values["chunk_size"], values["chunk_overlap"]) != (standard["chunk_size"], standard["chunk_overlap"])}
