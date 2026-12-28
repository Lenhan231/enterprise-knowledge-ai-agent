from contextlib import nullcontext
import pytest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from core.agents.knowledge.rag_service import RAGService
from core.database import search_settings
from core.embeddings import reembedding
from core.embeddings.settings import AITEAM_MODEL, DIMENSIONS, E5_MODEL, E5_SMALL_LEGAL_MODEL, E5_SMALL_MODEL, embedding_models
from core.retrieval import retrieval_log


class FakeDatabase:
    """Two passages, and a third that is indexed while the first pass runs."""

    def __init__(self, left=0, size=1):
        self.reads, self.left, self.updates, self.size, self.schema = 0, left, [], size, []

    def execute(self, sql, parameters=()):
        if "atttypmod" in sql:
            return SimpleNamespace(fetchone=lambda: (self.size,))
        if sql.startswith(("DROP", "ALTER", "CREATE")):
            self.schema.append((len(self.updates), " ".join(sql.split())))
        if "SELECT c.id, c.content" in sql:
            self.reads += 1
            rows = [(1, "a", None, "d1"), (2, "b", None, "d1"), (3, "Lương c", "[TEST] Quy chế", "d2")][:1 + self.reads]
            return SimpleNamespace(fetchall=lambda: rows)
        if "document_processing_outputs" in sql:
            element = {"text": "Lương c", "metadata": {"format": "DOCX", "section_path": ["II. Chi", "2. Lương"]}}
            return SimpleNamespace(fetchall=lambda: [("d2", [element])])
        if sql.startswith("UPDATE"):
            self.updates.append(parameters)
        return self

    def fetchone(self):
        return (self.left,)

    def transaction(self):
        return nullcontext()

    def cursor(self):
        return nullcontext(self)


def run(database, embed):
    service = SimpleNamespace(embed_documents=embed)
    with patch.object(reembedding, "connect_database", return_value=database), \
         patch.object(reembedding, "close_database_connection"), \
         patch.object(reembedding, "EmbeddingService", return_value=service), \
         patch.object(reembedding.time, "sleep"), \
         patch.dict(DIMENSIONS, {"new": 1}), \
         patch.object(search_settings, "save_embedding_model") as save:
        reembedding._state.update(running=True, done=0, total=0, model="new", error="", chunks=None)
        reembedding._run("new")
    return save


def test_every_passage_is_switched_together_with_the_model():
    database, seen = FakeDatabase(), []
    save = run(database, lambda texts: seen.extend(texts) or [[float(ord(text[-1]))] for text in texts])
    assert seen == ["a", "b", "Quy chế | II. Chi > 2. Lương | Lương c"]  # its document's name, without the tag, and heading
    assert [parameters[1] for parameters in database.updates] == [[1, 2, 3]]  # passage 3 came during the run
    assert database.updates[0][2] == ["[97.0]", "[98.0]", "[99.0]"]
    save.assert_called_once()
    assert reembedding.status() == {"running": False, "done": 3, "total": 3, "model": "new", "error": "",
                                    "chunks": None}


def test_a_model_of_another_size_resizes_the_column_around_the_update():
    database = FakeDatabase()
    run(database, lambda texts: [[1.0] for _ in texts])
    assert not database.schema  # the same size: nothing to change
    database = FakeDatabase(size=384)
    save = run(database, lambda texts: [[1.0] for _ in texts])
    assert [(after, sql.split(" ON ")[0]) for after, sql in database.schema] == [
        (0, "DROP INDEX IF EXISTS public.document_chunks_embedding_hnsw_idx"),
        (0, "ALTER TABLE public.document_chunks ALTER COLUMN embedding TYPE vector"),
        (1, "ALTER TABLE public.document_chunks ALTER COLUMN embedding TYPE vector(1)"),
        (1, "CREATE INDEX document_chunks_embedding_hnsw_idx")]
    save.assert_called_once()


def test_a_failure_leaves_the_old_vectors_and_model():
    database = FakeDatabase()
    save = run(database, MagicMock(side_effect=RuntimeError("service down")))
    assert not database.updates and not save.called
    assert reembedding.status()["error"] and not reembedding.status()["running"]
    save = run(FakeDatabase(left=1), lambda texts: [[1.0] for _ in texts])  # another server indexed with the old model
    assert not save.called and reembedding.status()["error"]


def test_only_known_models_are_offered():
    with patch("core.embeddings.settings.DEFAULT_EMBEDDING_MODEL", E5_SMALL_LEGAL_MODEL):
        assert set(embedding_models()) == {E5_SMALL_LEGAL_MODEL, E5_SMALL_MODEL, AITEAM_MODEL}
        with patch.object(search_settings, "_saved", return_value={"embedding_model": E5_SMALL_MODEL}):
            assert search_settings.embedding_model() == E5_SMALL_MODEL
    with patch("core.embeddings.settings.DEFAULT_EMBEDDING_MODEL", E5_MODEL), \
         patch.object(search_settings, "_saved", return_value={"embedding_model": E5_SMALL_MODEL}):
        assert search_settings.embedding_model() == search_settings.DEFAULT_EMBEDDING_MODEL


def test_new_endpoints_require_sign_in():
    from app.main import app

    client = TestClient(app)
    assert client.get("/api/admin/vector-database").status_code == 401
    assert client.post("/api/admin/re-embed", json={"model": E5_SMALL_MODEL}).status_code == 401
    assert client.put("/api/admin/question-rewrite", json={"enabled": True}).status_code == 401


def test_rewrite_switch_changes_the_search_text_and_logs_the_typed_one():
    service = RAGService.__new__(RAGService)
    service.llm = MagicMock()
    service.llm.generate.return_value = '{"questions": ["Lan không được nghỉ phép phải không?"]}'
    retrieval_log.typed_question.set(None)
    with patch.object(search_settings, "_saved", return_value={}):
        assert service._search_questions("lan k dc nghỉ phép hả") == ["lan k dc nghỉ phép hả"]
        assert retrieval_log.typed_question.get() is None
    with patch.object(search_settings, "_saved", return_value={"rewrite_question": True}):
        assert service._search_questions("lan k dc nghỉ phép hả") == ["Lan không được nghỉ phép phải không?"]
        assert retrieval_log.typed_question.get() == "lan k dc nghỉ phép hả"
        assert service.llm.generate.call_args.args[0].endswith('"lan k dc nghỉ phép hả"')
        service.llm.generate.return_value = "not json"
        assert service._search_questions("q k") == ["q k"]
    retrieval_log.typed_question.set(None)


def test_supabase_link_only_for_a_supabase_project(monkeypatch):
    monkeypatch.setenv("SUPABASE_URL", "https://abc123.supabase.co")
    assert reembedding._supabase_table(42) == "https://supabase.com/dashboard/project/abc123/editor/42"
    monkeypatch.setenv("SUPABASE_URL", "http://localhost:54321")
    assert reembedding._supabase_table(42) == ""


def test_rewrite_uses_the_chosen_model_and_instruction_but_keeps_the_format():
    service = RAGService.__new__(RAGService)
    service.llm = MagicMock(model_name="qwen/qwen3.8-27b")
    saved = {"rewrite_question": True, "rewrite_model": "openai/gpt-oss-20b", "rewrite_instruction": "Viết lại cho rõ."}
    with patch.object(search_settings, "_saved", return_value=saved), \
            patch("core.agents.knowledge.rag_service.GroqProvider") as provider:
        provider.return_value.generate.return_value = '{"questions": ["Câu rõ?"]}'
        assert service._search_questions("cau ro k") == ["Câu rõ?"]
        assert provider.call_args.kwargs["model"] == "openai/gpt-oss-20b"
        prompt = provider.return_value.generate.call_args.args[0]
        assert prompt.startswith("Viết lại cho rõ.") and '{"questions": ["..."]}' in prompt
        service.llm.generate.assert_not_called()


def test_saving_the_rewrite_step_changes_only_what_was_sent():
    with patch.object(search_settings, "_merge") as merge:
        search_settings.save_rewrite({"model": "openai/gpt-oss-20b"})
        search_settings.save_rewrite({"instruction": search_settings.REWRITE_INSTRUCTION})
        assert [call.args[0] for call in merge.call_args_list] == [
            {"rewrite_model": "openai/gpt-oss-20b"}, {"rewrite_instruction": ""}]
        for bad in ({}, {"enabled": 1}, {"model": "gpt-x"}, {"model": None}, {"instruction": None},
                    {"instruction": "x" * 4001}):
            with pytest.raises(ValueError):
                search_settings.save_rewrite(bad)
        assert merge.call_count == 2
