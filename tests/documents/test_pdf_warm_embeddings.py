from unittest.mock import MagicMock, patch

from app import main


def test_warm_embeds_only_closed_articles_and_skips_cached_text():
    chunks = [{"text": "a", "metadata": {"article_title": "Điều 1"}},
              {"text": "b", "metadata": {"article_title": "Điều 2"}},
              {"text": "c", "metadata": {"article_title": "Điều 3"}}]
    service = MagicMock(model_name="m", max_sequence_length=508)
    service.embed_documents.side_effect = lambda texts: [[float(len(t))] for t in texts]
    main._EMBED_CACHE.clear()
    with patch("core.chunking.processor.ChunkingProcessor") as processor, \
         patch("core.embeddings.embedding_service.EmbeddingService", return_value=service), \
         patch("core.tokenization.token_counter.TokenCounter"), \
         patch("core.tokenization.embedding_chunker.build_embedding_chunks", return_value=chunks):
        processor.return_value.process.return_value = {"chunks": chunks}
        job = {"document_id": "D", "title": "Quy chế", "parser_config": {}}
        main._warm_embeddings(job, {})
        assert set(main._EMBED_CACHE["D", "m"]) == {"a", "b"}  # the open last article stays out
        service.embed_documents.assert_called_once_with(["Quy chế | a", "Quy chế | b"])
        main._warm_embeddings(job, {})
        assert service.embed_documents.call_count == 1  # second pass finds everything cached
    main._EMBED_CACHE.clear()
