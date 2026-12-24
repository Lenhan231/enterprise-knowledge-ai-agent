"""Why a trial question got its answer, for administrators: the model's own account, checked against the store."""

import json
import re
import unicodedata

from pydantic import BaseModel, Field

from core.database.connection_limit import connect_database
from core.prompts.Knowledge import EXPLAIN_PROMPT


class ReadPassage(BaseModel):
    source_id: str = Field(max_length=8)
    content: str = Field(max_length=20_000)


class ExplainRequest(BaseModel):
    question: str = Field(min_length=1, max_length=4000)
    searched: list[str] = Field(default_factory=list, max_length=3)
    reply: str = Field(min_length=1, max_length=20_000)
    passages: list[ReadPassage] = Field(min_length=1, max_length=50)


class _Closest(BaseModel):
    source: str
    note: str


class _Explanation(BaseModel):
    reason: str = Field(min_length=1)
    names: list[str] = Field(default_factory=list)
    closest: list[_Closest] = Field(default_factory=list)


def _plain(text: str) -> str:
    return unicodedata.normalize("NFC", text).casefold()


def _count_chunks(names: list[str]) -> dict:
    """How many stored chunks contain each name, ignoring case."""
    with connect_database(autocommit=True) as connection:
        total = connection.execute("SELECT count(*) FROM public.document_chunks").fetchone()[0]
        return {"total": total, "names": [{"name": name, "chunks": connection.execute(
            "SELECT count(*) FROM public.document_chunks WHERE content ILIKE %s",
            ("%" + re.sub(r"([\\%_])", r"\\\1", name) + "%",)).fetchone()[0]} for name in names]}


def explain(llm, request: ExplainRequest, count=_count_chunks) -> dict:
    passages = "\n\n".join(f"[{passage.source_id}] {passage.content}" for passage in request.passages)
    raw = llm.generate(f"{EXPLAIN_PROMPT}\nCâu hỏi: {json.dumps(request.question, ensure_ascii=False)}\n"
                       f"Câu đã tìm: {json.dumps(request.searched, ensure_ascii=False)}\n\nCác đoạn:\n{passages}\n\n"
                       f"Câu trả lời: {json.dumps(request.reply, ensure_ascii=False)}", max_output_tokens=1000)
    told = _Explanation.model_validate_json(raw[raw.find("{"):raw.rfind("}") + 1])
    # Only names that are really in the question are counted, and only passages that were really read are shown.
    asked = _plain(" ".join([request.question, *request.searched]))
    names = {_plain(name): name.strip() for name in told.names if len(name.strip()) > 1 and _plain(name.strip()) in asked}
    read = {passage.source_id for passage in request.passages}
    return {"reason": told.reason, "closest": [item.model_dump() for item in told.closest if item.source in read][:3],
            "store": count(list(names.values())[:5]) if names else {"total": 0, "names": []}}
