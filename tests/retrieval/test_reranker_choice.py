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
                             retrieval_score=1 - i / 100) for i in range(40)]
    for name, options, expected in (("aiteamrr", {}, 3), ("aiteamrr", {"candidates": 30}, 30), ("aiteamrr", {"candidates": 50}, 30),
                                    ("mminilm", {}, 30), ("mminilm", {"candidates": 50}, 40)):
        repository, model, embeddings = MagicMock(), MagicMock(), MagicMock()
        repository.similarity_search.return_value = chunks
        model.rerank.side_effect = lambda query, found, top_k, **options: (found, {})
        embeddings.embed_query.return_value = [0.1]
        with patch.object(search_settings, "reranker", return_value=name):
            RetrievalService(repository=repository, embedding_service=embeddings, reranker=model).retrieve(
                RetrievalRequest(query="q", top_k=5), method="dense_rerank", **options)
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


def test_only_the_slow_reranker_lengthens_the_wait():
    for name, expected in (("aiteamrr", 600), ("mminilm-zalo", 60), ("", 60)):
        with patch.object(search_settings, "reranker", return_value=name):
            assert search_settings.answer_seconds(60) == expected


def test_chat_asks_for_the_saved_number_of_passages_only_with_the_slow_reranker():
    import asyncio
    from core.agents.knowledge.agent import KnowledgeAgent
    from core.models.agents import AgentRequest, VerifiedIdentity
    request = AgentRequest(question="q", identity=VerifiedIdentity(
        subject="u", permissions=frozenset({"documents:read"}), document_roles={"admin"}))
    for name, expected in (("aiteamrr", 30), ("mminilm-zalo", None)):
        rag = MagicMock()
        rag.generate_answer.return_value = MagicMock(answer="a", source_ids=[], contexts=[], insufficient_context=False,
                                                     searched_question=None)
        with patch.object(search_settings, "reranker", return_value=name), \
             patch.object(search_settings, "load", return_value=search_settings.defaults()):
            asyncio.run(KnowledgeAgent(rag).run(request))
        assert rag.generate_answer.call_args.kwargs.get("candidates") == expected


def test_a_slow_answer_sends_a_sign_of_life(monkeypatch):
    import asyncio
    from app import agents

    async def slow(*_):
        await asyncio.sleep(0.05)
        return {"answer": "done"}

    real = asyncio.wait_for
    monkeypatch.setattr(agents, "agent_chat", slow)
    monkeypatch.setattr(agents.asyncio, "wait_for", lambda waiting, _seconds: real(waiting, 0.01))

    async def read():
        response = await agents.agent_chat_stream(agents.AgentChatRequest(question="q"), MagicMock(), {})
        return [part async for part in response.body_iterator]

    parts = asyncio.run(read())
    assert ": still working\n\n" in parts and parts[-1].startswith("event: result")


def test_a_batch_per_core_gives_the_scores_of_one_batch_after_another(tmp_path, monkeypatch):
    torch = pytest.importorskip("torch")
    from sentence_transformers import CrossEncoder
    from transformers import BertConfig, BertForSequenceClassification, BertTokenizerFast
    words = ["[PAD]", "[UNK]", "[CLS]", "[SEP]", "[MASK]", *"abcdefgh"]
    (tmp_path / "vocab.txt").write_text("\n".join(words))
    BertTokenizerFast(str(tmp_path / "vocab.txt")).save_pretrained(tmp_path / "model")
    torch.manual_seed(0)
    BertForSequenceClassification(BertConfig(
        vocab_size=len(words), hidden_size=16, num_hidden_layers=1, num_attention_heads=2, intermediate_size=16,
        num_labels=1)).save_pretrained(tmp_path / "model")
    encoder = CrossEncoder(str(tmp_path / "model"), max_length=32, device="cpu")
    threads = torch.get_num_threads()
    try:
        for cores, count in (("3", 11), ("3", 1), ("1", 5)):
            monkeypatch.setenv("OMP_NUM_THREADS", cores)
            pairs = [("a b", " ".join("abcdefgh"[(n * k) % 8] for k in range(1, n + 2))) for n in range(count)]
            expected = encoder.predict(pairs, batch_size=4, show_progress_bar=False, activation_fn=torch.nn.Identity())
            assert reranker.predict(encoder, pairs) == pytest.approx(list(map(float, expected)), abs=1e-5)
    finally:
        torch.set_num_threads(threads)
