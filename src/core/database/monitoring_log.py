"""Keeps the monitoring lists across restarts, in public.monitoring_log.

Only the deployed backend (BACKEND_ONLY=1) saves, so tests and local runs never write to the shared database.
Writes happen on a background thread: a slow or missing database must never delay or stop an answer.
"""

import logging
import os
import uuid
from concurrent.futures import ThreadPoolExecutor

from psycopg.types.json import Jsonb

from core.database.connection_limit import close_database_connection, connect_database

logger = logging.getLogger(__name__)
_RUN = uuid.uuid4().hex  # this process: its own entries are already in memory and are not read back
_writer = ThreadPoolExecutor(max_workers=1, thread_name_prefix="monitoring-log")


def enabled() -> bool:
    return os.getenv("BACKEND_ONLY") == "1" and bool(os.getenv("DATABASE_URL"))


def _execute(statements) -> list:
    connection = connect_database(os.environ["DATABASE_URL"])
    try:
        with connection.transaction(), connection.cursor() as cursor:
            cursor.execute("""CREATE TABLE IF NOT EXISTS public.monitoring_log
                              (id text PRIMARY KEY, run text NOT NULL, kind text NOT NULL,
                               at timestamptz NOT NULL DEFAULT now(), data jsonb NOT NULL)""")
            cursor.execute("ALTER TABLE public.monitoring_log ENABLE ROW LEVEL SECURITY")  # server connection only
            for sql, parameters in statements:
                cursor.execute(sql, parameters)
            return cursor.fetchall() if cursor.description else []
    finally:
        close_database_connection(connection)


def _write(entry_id: str, kind: str, data: dict) -> None:
    try:
        _execute([("""INSERT INTO public.monitoring_log (id, run, kind, data) VALUES (%s, %s, %s, %s)
                      ON CONFLICT (id) DO UPDATE SET data = EXCLUDED.data""", (entry_id, _RUN, kind, Jsonb(data)))])
    except Exception as error:
        logger.warning("Could not save a %s entry: %s", kind, type(error).__name__)


def save(entry_id: str, kind: str, data: dict) -> None:
    if enabled():
        _writer.submit(_write, entry_id, kind, dict(data))


def earlier(kind: str, limit: int) -> list[dict]:
    """Entries from before this process started, newest first."""
    rows = _execute([("""SELECT data FROM public.monitoring_log WHERE kind = %s AND run <> %s
                         ORDER BY at DESC LIMIT %s""", (kind, _RUN, limit))])
    return [row["data"] if isinstance(row, dict) else row[0] for row in rows]


def earlier_token_totals() -> list[dict]:
    rows = _execute([("""SELECT jsonb_build_object('model', data->>'model', 'calls', count(*),
                                'input_tokens', sum((data->>'input_tokens')::bigint),
                                'output_tokens', sum((data->>'output_tokens')::bigint))
                         FROM public.monitoring_log WHERE kind = 'llm_call' AND run <> %s
                         GROUP BY data->>'model'""", (_RUN,))])
    return [row["jsonb_build_object"] if isinstance(row, dict) else row[0] for row in rows]


def keep_newest(kind: str, count: int) -> None:
    _execute([("""DELETE FROM public.monitoring_log WHERE kind = %s AND id NOT IN
                  (SELECT id FROM public.monitoring_log WHERE kind = %s ORDER BY at DESC LIMIT %s)""",
               (kind, kind, count))])
