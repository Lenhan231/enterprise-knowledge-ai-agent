from unittest.mock import MagicMock, patch

import numpy as np
import pytest

from core.database import search_settings
from core.retrieval import reranker
from core.services import runtime


def test_saved_choice_is_validated():
    assert search_settings.RERANKERS == tuple(reranker.SWITCHABLE)
    for saved, expected in (("mminilm", "mminilm"), ("bge", ""), (None, "")):
        with patch.object(search_settings, "_saved", return_value={"reranker": saved}):
            assert search_settings.reranker() == expected
    with pytest.raises(ValueError):
        search_settings.save_reranker("bge")


def test_service_scores_with_the_requested_model(monkeypatch):
    monkeypatch.setenv("SERVICE_KIND", "reranker")
    started, other = MagicMock(), MagicMock()
    started.predict.return_value, other.predict.return_value = np.array([1.0]), np.array([2.0])
    monkeypatch.setattr(runtime.app.state, "encoder", started, raising=False)
    with patch.object(reranker, "_load_model", return_value=other) as load:
        assert runtime.rerank(runtime.Texts(texts=["a"], query="q"))["scores"] == [1.0]
        load.assert_not_called()
        result = runtime.rerank(runtime.Texts(texts=["a"], query="q", model_name="mminilm"))
        assert result["scores"] == [2.0] and result["model"] == reranker.MODELS["mminilm"][0]
        with pytest.raises(runtime.HTTPException):
            runtime.rerank(runtime.Texts(texts=["a"], query="q", model_name="nope"))


def test_team_model_loads_its_seed_folder_from_hugging_face(monkeypatch):
    monkeypatch.setenv("RERANKER_ALLOW_DOWNLOAD", "1")
    repository, revision, _ = reranker.MODELS["mminilm-zalo"]
    reranker._load_model.cache_clear()
    with patch("huggingface_hub.snapshot_download", return_value="/cache/x") as download, \
         patch("sentence_transformers.CrossEncoder") as encoder:
        reranker._load_model("mminilm-zalo")
    reranker._load_model.cache_clear()
    download.assert_called_once_with(repository, revision=revision, allow_patterns=["s42/*"], local_files_only=False)
    assert encoder.call_args.args == ("/cache/x/s42",) and encoder.call_args.kwargs["revision"] is None


def test_slow_reranker_reads_only_the_first_passages():
    from core.retrieval.retrieval import RetrievalRequest, RetrievedChunk
    from core.retrieval.retrieval_service import RetrievalService
    chunks = [RetrievedChunk(document_name=f"{i}.pdf", chunk_index=i, content=f"text {i}", metadata={"document_id": f"d{i}"},
                             retrieval_score=1 - i / 100) for i in range(12)]
    for name, expected in (("aiteamrr", 5), ("mminilm", 12)):
        repository, model, embeddings = MagicMock(), MagicMock(), MagicMock()
        repository.similarity_search.return_value = chunks
        model.rerank.side_effect = lambda query, found, top_k, **options: (found, {})
        embeddings.embed_query.return_value = [0.1]
        with patch.object(search_settings, "reranker", return_value=name):
            RetrievalService(repository=repository, embedding_service=embeddings, reranker=model).retrieve(
                RetrievalRequest(query="q", top_k=5), method="dense_rerank")
        assert len(model.rerank.call_args.args[1]) == expected
        assert model.rerank.call_args.kwargs["model_name"] == name


def test_choosing_a_reranker_loads_it_ahead_of_the_first_question(monkeypatch):
    from app import main
    monkeypatch.setenv("RERANKER_URL", "http://reranker")
    background = main.BackgroundTasks()
    with patch.object(search_settings, "save_reranker") as save, patch.object(main, "post_internal_service") as post:
        main.write_reranker({"model": "aiteamrr"}, background, {})
        save.assert_called_once_with("aiteamrr")
        background.tasks[0].func(*background.tasks[0].args)
    assert post.call_args.args[2]["model_name"] == "aiteamrr"
