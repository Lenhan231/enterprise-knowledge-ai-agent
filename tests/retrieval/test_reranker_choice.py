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
