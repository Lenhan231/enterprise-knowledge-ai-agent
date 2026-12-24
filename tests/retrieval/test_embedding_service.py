import builtins
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from langchain_core.embeddings import Embeddings


REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT / "src"))

from core.embeddings import EmbeddingService
from core.embeddings.embedding_service import _load_backend


class FakeEmbeddings(Embeddings):
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[float(len(text))] for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return [float(len(text))]


class EmbeddingServiceTest(unittest.TestCase):
    def setUp(self):
        _load_backend.cache_clear()
        self.addCleanup(_load_backend.cache_clear)
        self.service = EmbeddingService(model_name="fake-model", backend=FakeEmbeddings())

    def test_embed_documents_delegates_as_a_batch(self):
        self.assertEqual(self.service.embed_documents(["a", "abcd"]), [[1.0], [4.0]])

    def test_embed_query_delegates_one_query(self):
        self.assertEqual(self.service.embed_query("apple"), [5.0])

    def test_default_backend_is_shared_across_request_scoped_services(self):
        with patch("langchain_huggingface.HuggingFaceEmbeddings") as constructor:
            first = EmbeddingService(model_name="cache-test-model", backend_name="local")
            second = EmbeddingService(model_name="cache-test-model", backend_name="local")

        self.assertIs(first._backend, second._backend)
        constructor.assert_called_once_with(model_name="cache-test-model")

    def test_hosted_backend_uses_feature_extraction_without_local_model(self):
        _load_backend.cache_clear()
        original_import = builtins.__import__

        def reject_local_backend_import(name, *args, **kwargs):
            if name == "langchain_huggingface":
                raise AssertionError("Hosted backend must not import local model dependencies")
            return original_import(name, *args, **kwargs)

        with patch("core.embeddings.embedding_service.InferenceClient") as client_type, \
             patch("builtins.__import__", side_effect=reject_local_backend_import), \
             patch.dict("os.environ", {"HUGGINGFACE_API_KEY": "test-token"}):
            client = client_type.return_value
            client.feature_extraction.side_effect = [[0.1, 0.2], [[0.3, 0.4], [0.5, 0.6]]]
            service = EmbeddingService(model_name="test-model", backend_name="huggingface_inference")

            self.assertEqual(service.embed_query("query"), [0.1, 0.2])
            self.assertEqual(service.embed_documents(["a", "b"]), [[0.3, 0.4], [0.5, 0.6]])

        client_type.assert_called_once_with(model="test-model", token="test-token")


if __name__ == "__main__":
    unittest.main()


def test_zalo_e5_small_uses_e5_prefixes_and_384_dimensions():
    import numpy as np
    from core.embeddings.embedding_service import EmbeddingService
    from core.embeddings.settings import E5_SMALL_LEGAL_MODEL

    seen = []

    class Backend:
        def embed_documents(self, texts):
            seen.extend(texts)
            return [[3.0, 4.0] + [0.0] * 382 for _ in texts]

        def embed_query(self, text):
            seen.append(text)
            return [3.0, 4.0] + [0.0] * 382

    service = EmbeddingService(E5_SMALL_LEGAL_MODEL, backend=Backend())
    assert service.max_sequence_length == 508
    vectors = service.embed_documents(["a"])
    assert seen == ["passage: a"] and len(vectors[0]) == 384
    assert abs(float(np.linalg.norm(vectors[0])) - 1.0) < 1e-6
    query = service.embed_query("q")
    assert np.allclose(query[:2], [0.6, 0.8]) and seen[-1] == "query: q"


def test_aiteam_takes_no_prefix_and_gives_1024_dimensions():
    from unittest.mock import MagicMock
    from core.embeddings.embedding_service import EmbeddingService
    from core.embeddings.settings import AITEAM_MODEL

    backend = MagicMock()
    backend.embed_documents.return_value = [[1.0] * 1024]
    backend.embed_query.return_value = [1.0] * 1024
    service = EmbeddingService(AITEAM_MODEL, backend=backend)
    assert service.max_sequence_length == 508
    assert len(service.embed_documents(["a"])[0]) == 1024 and len(service.embed_query("q")) == 1024
    backend.embed_documents.assert_called_once_with(["a"])
    backend.embed_query.assert_called_once_with("q")


def test_article_windows_follow_rq2_size_stride_and_flush_end():
    from core.tokenization.embedding_chunker import rq2_windows

    class Tok:
        def __call__(self, text, **kwargs):
            offsets, pos = [], 0
            for word in text.split(" "):
                offsets.append((pos, pos + len(word)))
                pos += len(word) + 1
            return {"offset_mapping": offsets, "input_ids": [0] * len(offsets)}

    class Counter:
        tokenizer = Tok()

    text = " ".join(f"w{i}" for i in range(30))
    windows = rq2_windows(Counter(), text, size=10, stride=4)
    assert [w.split()[0] for w in windows] == ["w0", "w4", "w8", "w12", "w16", "w20"]
    assert windows[-1].split()[-1] == "w29" and all(len(w.split()) == 10 for w in windows)
    assert rq2_windows(Counter(), "a b c", size=10) == ["a b c"]


def test_a_cpu_model_is_converted_to_float32():
    from types import SimpleNamespace
    from unittest.mock import MagicMock, patch

    from core.embeddings import embedding_service

    for device, calls in (("cpu", 1), ("cuda:0", 0)):
        encoder = MagicMock(device=device)
        encoder.__getitem__.return_value.auto_model.config.max_position_embeddings = 514
        with patch("langchain_huggingface.HuggingFaceEmbeddings", return_value=SimpleNamespace(_client=encoder)):
            embedding_service._load_backend.__wrapped__("any/model", "local")
        assert encoder.float.call_count == calls
