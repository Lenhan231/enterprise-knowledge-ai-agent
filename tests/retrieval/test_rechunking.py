import re
from contextlib import nullcontext
from math import ceil
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from core.database import search_settings
from core.embeddings import reembedding
from core.tokenization.embedding_chunker import build_embedding_chunks, filled_length


class Words:
    """A tokenizer where every word is one token."""
    model_name = "words"

    def __init__(self, *_):
        self.tokenizer = self

    def __call__(self, text, **_):
        offsets = [match.span() for match in re.finditer(r"\S+", text)]
        return {"input_ids": offsets, "offset_mapping": offsets}

    def num_special_tokens_to_add(self, pair=False):
        return 2

    def count(self, text):
        return len(text.split())


BLOCKS = [{"text": " ".join(f"w{page}_{i}" for i in range(330)), "metadata": {"page_number": page}} for page in (1, 2, 3)]


class Database:
    def __init__(self, blocks=BLOCKS, left=0):
        self.blocks, self.left, self.inserted, self.deleted = blocks, left, [], []

    def execute(self, sql, parameters=()):
        if "GROUP BY 1" in sql:
            self.rows = [("D", "file.pdf", "Quy chế"), ("GONE", "gone.pdf", None)]
        elif "document_parser_chunks" in sql:
            self.rows = [(block["text"], block["metadata"]) for block in self.blocks]
        elif "document_processing_outputs" in sql:
            self.rows = []  # no Word file
        elif "FOR UPDATE" in sql:
            self.rows = [("D", ["admin", "employee"])]  # GONE was deleted during the run
        elif sql.startswith("DELETE"):
            self.deleted.append(parameters[0])
        elif "count(*)" in sql:
            self.rows = [(self.left,)]
        return self

    def executemany(self, sql, rows):
        self.inserted += rows

    def fetchall(self):
        return self.rows

    def fetchone(self):
        return self.rows[0]

    def transaction(self):
        return nullcontext()

    def cursor(self):
        return nullcontext(self)


def run(database, embed=lambda texts: [[float(len(text))] for text in texts]):
    service = SimpleNamespace(embed_documents=embed, model_name="words", max_sequence_length=508)
    with patch.object(reembedding, "connect_database", return_value=database), \
         patch.object(reembedding, "close_database_connection"), \
         patch.object(reembedding, "EmbeddingService", return_value=service), \
         patch.object(reembedding.time, "sleep"), \
         patch("core.tokenization.token_counter.TokenCounter", Words), \
         patch.object(search_settings, "save_chunking") as save:
        reembedding._state.update(running=True, done=0, total=0, model="words", error="", chunks=(256, 128))
        reembedding._run("words", (256, 128))
    return save


def test_saved_text_is_cut_again_with_current_readers_and_the_setting_changes_with_it():
    database = Database()
    save = run(database)
    assert reembedding.status()["error"] == "" and not reembedding.status()["running"]
    assert [row[1] for row in database.inserted] == list(range(len(database.inserted)))
    name, _, text, metadata, vector = database.inserted[0]
    assert name == "file.pdf" and len(text.split()) == 256 and vector == f"[{float(len('Quy chế | ' + text))}]"
    assert metadata.obj["allowed_roles"] == ["admin", "employee"] and metadata.obj["document_id"] == "D"
    assert database.deleted == [["D"]]
    assert save.call_args.args[1:3] == (256, 128)


@pytest.mark.parametrize("database, embed", [
    (Database(blocks=[]), None),
    (Database(), MagicMock(side_effect=RuntimeError("service down"))),
])
def test_nothing_is_replaced_when_text_is_missing_or_embedding_fails(database, embed):
    save = run(database, embed)
    assert not database.deleted and not database.inserted and not save.called
    assert "previous chunks" in reembedding.status()["error"]


def test_passages_of_an_unknown_document_stop_the_switch():
    assert not run(Database(left=1)).called and reembedding.status()["error"]


@pytest.mark.parametrize("size, overlap", [(512, 256), (448, 224), (512, 0), (64, 32), (256, 224)])
def test_the_page_can_count_chunks_from_the_length(size, overlap):
    length, longest = filled_length(BLOCKS, Words(), 508, "words")
    window = min(size, longest)
    expected = 1 if length <= window else ceil((length - window) / min(window, size - overlap)) + 1
    assert len(build_embedding_chunks(BLOCKS, Words(), 508, "words", size, overlap, fill=True)) == expected


def test_only_an_administrator_rechunks_and_saving_search_keeps_the_chunking():
    from app.main import _require_admin, app
    client = TestClient(app)
    assert client.post("/api/admin/re-chunk", json={}).status_code == 401
    assert client.get("/api/admin/chunk-lengths").status_code == 401
    app.dependency_overrides[_require_admin] = lambda: {"sub": "a", "role": "admin"}
    try:
        with patch.object(search_settings, "_saved", return_value={"chunk_size": 448, "chunk_overlap": 224}), \
             patch.object(search_settings, "_merge") as merge, patch.object(reembedding, "start") as start:
            old = {**search_settings.defaults(), "embedding_top": 20}
            assert client.put("/api/admin/search-settings", json=old).status_code == 200
            assert merge.call_args.args[0]["chunk_size"] == 448 and merge.call_args.args[0]["embedding_top"] == 20
            assert client.post("/api/admin/re-chunk", json={"chunk_size": 100, "chunk_overlap": 90}).status_code == 422
            assert not start.called
            assert client.post("/api/admin/re-chunk", json={"chunk_size": 256, "chunk_overlap": 128}).status_code == 202
            assert start.call_args.args[1] == (256, 128)
    finally:
        app.dependency_overrides.clear()
