"""Chunking and search depth an administrator can change for the whole system."""

from __future__ import annotations

import logging
import os
import re
import time

from psycopg.types.json import Jsonb

from core.database.connection_limit import close_database_connection, connect_database
from core.embeddings.settings import DEFAULT_EMBEDDING_MODEL, embedding_models
from core.prompts.Knowledge import DEFAULT_INSTRUCTION
from core.prompts.knowledge_search import REWRITE_INSTRUCTION

_log = logging.getLogger(__name__)
# name: (lowest, highest)
LIMITS = {"chunk_size": (64, 512), "chunk_overlap": (0, 448), "embedding_top": (5, 50), "rerank_top": (0, 10),
          "direct_top": (1, 10),  # rerank_top 0 turns the reranker off; direct_top is used then
          "bm25_share": (10, 90)}  # percent, used while hybrid is on; the embedding gets the rest
INSTRUCTION_MAX_CHARS = 4000
GLOSSARY_MAX_CHARS = 2000
CHARS_PER_TOKEN = 2.4  # Vietnamese text, measured on a real prompt: 14,801 characters were 6,177 Groq tokens
# Chat models this deployment can answer with (Groq).
ANSWER_MODELS = ("qwen/qwen3.8-27b", "openai/gpt-oss-120b", "openai/gpt-oss-20b")
_cache: tuple[float, dict] | None = None


def defaults() -> dict:
    # The benchmarked configuration: 512-token windows every 256 tokens, 30 articles reranked.
    return {"chunk_size": 512, "chunk_overlap": 256, "embedding_top": 30,
            "rerank_top": int(os.getenv("KNOWLEDGE_TOP_K", "5")), "direct_top": int(os.getenv("KNOWLEDGE_TOP_K", "5")),
            "hybrid": False, "bm25_share": 50}


def validate(values: dict) -> dict:
    for name, (low, high) in LIMITS.items():
        if type(values.get(name)) is not int or not low <= values[name] <= high:
            raise ValueError(f"{name} must be a whole number from {low} to {high}")
    if values["chunk_overlap"] > values["chunk_size"] - 32:
        raise ValueError("chunk_overlap must be at least 32 tokens smaller than chunk_size")
    if type(values.get("hybrid")) is not bool:
        raise ValueError("hybrid must be true or false")
    return {name: values[name] for name in (*LIMITS, "hybrid")}


# The setup the project report recommends for our server (Sections VI.6.4 and VI.6.7): the small pair, rewritten questions
# and BM25. Both lists count the same there (artifacts/zalo-legal/rq5/run_candidates.py, "equal weights").
REPORT = {"chunk_size": 512, "chunk_overlap": 256, "embedding_model": "/models/zalo-legal-e5small/s42", "ocr_engine": "vietocr",
          "rewrite_question": True, "embedding_top": 30, "hybrid": True, "bm25_share": 50, "reranker": "mminilm-zalo",
          "rerank_top": 6, "model": "qwen/qwen3.8-27b"}
REPORT_SLOW = ("chunk_size", "chunk_overlap", "embedding_model")  # every stored passage must be made again


def report_state() -> dict:
    """Each value the report names, next to the one in use."""
    used = {**load(), "embedding_model": embedding_model(), "ocr_engine": ocr_engine() or os.getenv("DOCUMENT_PROCESSING_OCR_ENGINE", "vietocr"),
            "rewrite_question": rewrite_question(), "reranker": reranker() or os.getenv("RERANKER_MODEL", "mminilm"),
            "model": os.environ["LOCAL_LLM_MODEL"] if os.getenv("LOCAL_LLM_MODEL") and os.getenv("LOCAL_LLM_URL") and local_model() == "always"
            else answer_model() or os.getenv("GROQ_MODEL", "qwen/qwen3.8-27b")}
    return {"settings": [{"name": name, "used": used[name], "report": value, "slow": name in REPORT_SLOW}
                         for name, value in REPORT.items()]}


def save_report() -> None:
    """All of them in one write, except those that need new passages or vectors."""
    _merge({**{name: value for name, value in REPORT.items() if name not in REPORT_SLOW},
            "local_model": "backup" if local_model() == "always" else local_model()})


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


def _saved() -> dict:
    """The stored row, cached briefly; empty when nothing is saved or the database cannot be read."""
    global _cache
    if _cache and time.monotonic() - _cache[0] < 30:
        return _cache[1]
    saved = {}
    if os.getenv("DATABASE_URL"):
        try:
            row = _query("SELECT settings FROM public.search_settings")
            if row:
                saved = row["settings"] if isinstance(row, dict) else row[0]
        except Exception as error:
            _log.warning("Using default settings: %s", type(error).__name__)
    _cache = (time.monotonic(), saved)
    return saved


_MERGE = """INSERT INTO public.search_settings (settings) VALUES (%s)
            ON CONFLICT (id) DO UPDATE SET settings = search_settings.settings || EXCLUDED.settings"""


def forget() -> None:
    """Read the stored row again on the next use."""
    global _cache
    _cache = None


def _merge(changes: dict) -> None:
    _query(_MERGE, (Jsonb(changes),))
    forget()


def load() -> dict:
    """Saved numbers, or the defaults."""
    try:
        return validate({**defaults(), **_saved()})
    except ValueError:
        return defaults()


def save(values: dict) -> dict:
    values = validate(values)
    _merge(values)
    return values


def instruction() -> str:
    """The rules the answer model follows: the administrator's text, or the built-in one."""
    return _saved().get("instruction") or DEFAULT_INSTRUCTION


def save_instruction(text: str) -> str:
    """Empty text restores the built-in instruction."""
    if not isinstance(text, str) or len(text) > INSTRUCTION_MAX_CHARS:
        raise ValueError(f"The instruction can be at most {INSTRUCTION_MAX_CHARS} characters")
    text = text.strip()
    _merge({"instruction": "" if text == DEFAULT_INSTRUCTION else text})
    return text or DEFAULT_INSTRUCTION


def answer_model() -> str:
    """The model an administrator picked for answers; empty means the server's configured one."""
    model = _saved().get("model", "")
    return model if model in ANSWER_MODELS else ""


def save_answer_model(model: str) -> str:
    if model and model not in ANSWER_MODELS:
        raise ValueError("Unknown answer model")
    _merge({"model": model})
    return model


# When the open-weight model on this server answers chat questions although there is a Groq key.
LOCAL_MODES = ("off", "backup", "always")


def local_model() -> str:
    saved = _saved().get("local_model")
    return saved if saved in LOCAL_MODES else "backup"


def save_local_model(mode) -> str:
    if mode not in LOCAL_MODES:
        raise ValueError("Choose off, backup or always")
    _merge({"local_model": mode})
    return mode


REASONING_EFFORTS = ("low", "medium", "high")


def generation() -> dict:
    """Answer sampling an administrator saved; only the values that differ from the built-in ones."""
    saved, options = _saved(), {}
    if type(saved.get("temperature")) in (int, float) and saved["temperature"]:
        options["temperature"] = float(saved["temperature"])
    if type(saved.get("max_output_tokens")) is int and saved["max_output_tokens"] != 1000:
        options["max_output_tokens"] = saved["max_output_tokens"]
    if type(saved.get("top_p")) in (int, float) and saved["top_p"] != 1:
        options["top_p"] = float(saved["top_p"])
    if saved.get("reasoning_effort") in REASONING_EFFORTS:
        options["reasoning_effort"] = saved["reasoning_effort"]
    if type(saved.get("max_context_tokens")) is int and saved["max_context_tokens"]:
        options["max_context_tokens"] = saved["max_context_tokens"]
    return options


def save_generation(temperature, max_output_tokens, top_p=1, reasoning_effort="", max_context_tokens=0,
                    session_token_limit=0) -> None:
    if type(temperature) not in (int, float) or not 0 <= temperature <= 1:
        raise ValueError("Temperature must be from 0 to 1")
    if type(max_output_tokens) is not int or not 200 <= max_output_tokens <= 4096:
        raise ValueError("Answer length must be from 200 to 4096 tokens")
    if type(top_p) not in (int, float) or not 0.1 <= top_p <= 1:
        raise ValueError("Top-p must be from 0.1 to 1")
    if reasoning_effort not in ("", *REASONING_EFFORTS):
        raise ValueError("Unknown reasoning effort")
    # 0 keeps the server's own limit.
    if type(max_context_tokens) is not int or not (max_context_tokens == 0 or 500 <= max_context_tokens <= 20000):
        raise ValueError("The input limit must be 0 (server default) or from 500 to 20000 tokens")
    if type(session_token_limit) is not int or not 0 <= session_token_limit <= 1_000_000:
        raise ValueError("The session limit must be 0 (no limit) or up to 1000000 tokens")
    _merge({"session_token_limit": session_token_limit, "temperature": temperature, "max_output_tokens": max_output_tokens, "top_p": top_p,
            "reasoning_effort": reasoning_effort, "max_context_tokens": max_context_tokens})


def session_token_limit() -> int:
    """Input plus output tokens one chat session may use; 0 means no limit."""
    value = _saved().get("session_token_limit", 0)
    return value if type(value) is int and value > 0 else 0


def guardrails_enabled() -> bool:
    """On unless an administrator switched it off. GUARDRAILS_ENABLED=0 on the server wins over the page."""
    return os.getenv("GUARDRAILS_ENABLED", "1") != "0" and _saved().get("guardrails") is not False


def save_guardrails(enabled) -> None:
    if type(enabled) is not bool:
        raise ValueError("enabled must be true or false")
    _merge({"guardrails": enabled})


def guardrail_policy() -> str:
    """What the moderation model must block, as the administrator wrote it; empty means the built-in text."""
    return _saved().get("guardrail_policy") or ""


def save_guardrail_policy(text, default: str) -> None:
    """Empty text restores the built-in policy."""
    if not isinstance(text, str) or len(text) > INSTRUCTION_MAX_CHARS:
        raise ValueError(f"The instruction can be at most {INSTRUCTION_MAX_CHARS} characters")
    _merge({"guardrail_policy": "" if text.strip() == default.strip() else text.strip()})


def groq_keys(fresh: bool = False) -> list[dict]:
    """Encrypted entries of core.llm.key_store. fresh reads the database and raises when it cannot, so an edit
    never starts from a wrongly empty list."""
    if not fresh:
        return _saved().get("groq_keys", [])
    row = _query("SELECT settings FROM public.search_settings")
    return ((row["settings"] if isinstance(row, dict) else row[0]) if row else {}).get("groq_keys", [])


def save_groq_keys(entries: list[dict]) -> None:
    _merge({"groq_keys": entries})


def embedding_model() -> str:
    """The model the stored vectors were made with; questions must be embedded with the same one."""
    saved = _saved().get("embedding_model")
    return saved if saved in embedding_models() else DEFAULT_EMBEDDING_MODEL


def embedded_at() -> str:
    return _saved().get("embedded_at") or ""


def save_embedding_model(cursor, model: str, at: str) -> None:
    """In the caller's transaction, so the model and the vectors change together. Call forget() after it commits."""
    cursor.execute(_MERGE, (Jsonb({"embedding_model": model, "embedded_at": at}),))


def save_chunking(cursor, size: int, overlap: int, at: str) -> None:
    """In the caller's transaction, so the setting and the chunks change together. Call forget() after it commits."""
    cursor.execute(_MERGE, (Jsonb({"chunk_size": size, "chunk_overlap": overlap, "embedded_at": at}),))


def reranker() -> str:
    """The reranker an administrator chose; empty keeps the one the reranker service started with."""
    saved = _saved().get("reranker")
    return saved if saved in RERANKERS else ""


def answer_seconds(default: float) -> float:
    """How long one answer may take: 10 minutes with the AITeam reranker, which needs 7 to 15 s for each of 30 passages."""
    return max(default, 600.0) if reranker() == "aiteamrr" else default


def save_reranker(name: str) -> None:
    if name not in RERANKERS:
        raise ValueError("Unknown reranker model")
    _merge({"reranker": name})


def rewrite_question() -> bool:
    """Whether the search plan also turns chat spelling into standard Vietnamese. Off unless switched on."""
    return _saved().get("rewrite_question") is True


def rewrite_instruction() -> str:
    return _saved().get("rewrite_instruction") or REWRITE_INSTRUCTION


def glossary() -> str:
    """One "term = meaning" per line, as the administrator wrote it."""
    return _saved().get("glossary") or ""


def with_glossary(question: str) -> str:
    """Write each term's meaning after it, so the search text has the words the documents use."""
    terms = {}
    for line in glossary().splitlines():
        term, _, meaning = (part.strip() for part in line.partition("="))
        if term and meaning and meaning.casefold() not in question.casefold():
            terms[term.casefold()] = meaning
    # Every known term is matched, longest first: "hard negative" must not also get the meaning of "negative".
    known = sorted({line.partition("=")[0].strip() for line in glossary().splitlines()} - {""}, key=len, reverse=True)
    if not terms:
        return question

    def explain(match):
        meaning = terms.pop(match[0].casefold(), None)  # once per question
        return f"{match[0]} ({meaning})" if meaning else match[0]
    return re.sub(rf"(?<!\w)(?:{'|'.join(map(re.escape, known))})(?!\w)", explain, question, flags=re.IGNORECASE)


def rewrite_model() -> str:
    """The model that prepares the search question; empty means the server's configured one."""
    model = _saved().get("rewrite_model", "")
    return model if model in ANSWER_MODELS else ""


def save_rewrite(values: dict) -> None:
    """Any of enabled, model, instruction and glossary; an empty model or instruction restores the default."""
    changes = {}
    if "enabled" in values:
        if type(values["enabled"]) is not bool:
            raise ValueError("enabled must be true or false")
        changes["rewrite_question"] = values["enabled"]
    if "model" in values:
        if values["model"] not in ("", *ANSWER_MODELS):
            raise ValueError("Unknown rewrite model")
        changes["rewrite_model"] = values["model"]
    if "instruction" in values:
        text = values["instruction"]
        if not isinstance(text, str) or len(text) > INSTRUCTION_MAX_CHARS:
            raise ValueError(f"The instruction can be at most {INSTRUCTION_MAX_CHARS} characters")
        text = text.strip()
        changes["rewrite_instruction"] = "" if text == REWRITE_INSTRUCTION else text
    if "glossary" in values:
        text = values["glossary"]
        if not isinstance(text, str) or len(text) > GLOSSARY_MAX_CHARS:
            raise ValueError(f"The glossary can be at most {GLOSSARY_MAX_CHARS} characters")
        for line in filter(str.strip, text.splitlines()):
            term, _, meaning = line.partition("=")
            if not term.strip() or not meaning.strip():
                raise ValueError(f'Write each glossary line as "term = meaning": {line.strip()[:60]}')
        changes["glossary"] = text.strip()
    if not changes:
        raise ValueError("Nothing to save")
    _merge(changes)


# Names in core.retrieval.reranker.SWITCHABLE.
RERANKERS = ("mminilm-zalo", "mminilm", "aiteamrr")
OCR_ENGINES = ("vietocr", "tesseract")


def ocr_engine() -> str:
    """The engine an administrator chose for scanned pages; empty keeps the parser's own setting."""
    value = _saved().get("ocr_engine")
    return value if value in OCR_ENGINES else ""


def save_ocr_engine(engine: str) -> None:
    if engine not in ("", *OCR_ENGINES):
        raise ValueError("Unknown OCR engine")
    _merge({"ocr_engine": engine})


def chunk_options() -> dict:
    """Arguments for build_embedding_chunks; empty while the benchmarked values are in use."""
    values, standard = load(), defaults()
    return {name: values[name] for name in ("chunk_size", "chunk_overlap")
            if (values["chunk_size"], values["chunk_overlap"]) != (standard["chunk_size"], standard["chunk_overlap"])}
