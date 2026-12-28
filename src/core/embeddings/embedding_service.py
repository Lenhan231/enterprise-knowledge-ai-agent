"""Embedding boundary shared by ingestion, chunking, and retrieval."""

from __future__ import annotations

import os
import re
from functools import lru_cache
from threading import Lock

from dotenv import load_dotenv
from langchain_core.embeddings import Embeddings
from huggingface_hub import InferenceClient


load_dotenv()

from core.embeddings.settings import DEFAULT_EMBEDDING_MODEL, DIMENSIONS, E5_STYLE_MODELS, FOLDERS, REVISIONS

EMBEDDING_MAX_SEQUENCE_LENGTH = int(os.getenv("EMBEDDING_MAX_SEQUENCE_LENGTH", "512"))
EMBEDDING_BACKEND = os.getenv("EMBEDDING_BACKEND", "local").strip().lower()
_BACKEND_LOAD_LOCK = Lock()


def titled(title: str | None, text: str, heading: str = "") -> str:
    """What is embedded for a passage: its document's name, its heading, then its text. Only the text is stored and shown.

    A leading tag such as "[TEST]" is a label, not part of the name."""
    name = re.sub(r"^\[[^\]]*\]\s*", "", title or "").strip()
    return " | ".join(part for part in (name, heading, text) if part)


class HuggingFaceInferenceEmbeddings(Embeddings):
    """Use Hugging Face hosted feature extraction without loading model weights locally."""

    def __init__(self, model_name: str) -> None:
        token = os.getenv("HUGGINGFACE_API_KEY")
        if not token:
            raise ValueError("HUGGINGFACE_API_KEY is required for the Hugging Face backend")
        self.client = InferenceClient(model=model_name, token=token)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        vectors = self.client.feature_extraction(texts)
        return [[float(value) for value in vector] for vector in vectors]

    def embed_query(self, text: str) -> list[float]:
        vector = self.client.feature_extraction(text)
        return [float(value) for value in vector]


class RemoteEmbeddings(Embeddings):
    def __init__(self, model_name):
        self.model_name = model_name

    def embed_documents(self, texts):
        from core.services.client import post
        vectors = []
        # The largest model takes about 2.6 s a passage on the server, and a question waits for the batch before it.
        for start in range(0, len(texts), 8):
            batch = texts[start:start + 8]
            result = post(os.environ["EMBEDDINGS_URL"], "/embed", {"texts": batch, "model_name": self.model_name})["vectors"]
            if len(result) != len(batch):
                raise ValueError("Embedding service returned the wrong vector count")
            vectors.extend(result)
        return vectors

    def embed_query(self, text):
        return self.embed_documents([text])[0]


@lru_cache(maxsize=2)
def _load_backend(model_name: str, backend_name: str = EMBEDDING_BACKEND) -> Embeddings:
    if backend_name == "remote":
        return RemoteEmbeddings(model_name)
    if backend_name == "local":
        from langchain_huggingface import HuggingFaceEmbeddings

        token = os.getenv("HUGGINGFACE_API_KEY")
        options = {"model_kwargs": {"token": token}} if token else {}
        if model_name in DIMENSIONS:
            if model_name in REVISIONS:
                options.setdefault("model_kwargs", {})["revision"] = REVISIONS[model_name]
            options["encode_kwargs"] = {"normalize_embeddings": True}
        if model_name in FOLDERS:
            from huggingface_hub import snapshot_download
            repository, revision, folder = FOLDERS[model_name]
            path = snapshot_download(repository, revision=revision, allow_patterns=[f"{folder}/*"])
            model_name = os.path.join(path, folder)
        backend = HuggingFaceEmbeddings(model_name=model_name, **options)
        encoder = backend._client
        architecture_limit = getattr(encoder[0].auto_model.config, "max_position_embeddings", None)
        if EMBEDDING_MAX_SEQUENCE_LENGTH < 1 or (
            isinstance(architecture_limit, int) and EMBEDDING_MAX_SEQUENCE_LENGTH > architecture_limit
        ):
            raise ValueError("Configured embedding sequence length exceeds the model architecture limit")
        encoder.max_seq_length = EMBEDDING_MAX_SEQUENCE_LENGTH
        # A checkpoint saved as float16 runs about 4x slower on a CPU; the vectors are the same in float32.
        if str(getattr(encoder, "device", "")) == "cpu":
            encoder.float()
        return backend
    if backend_name == "huggingface_inference":
        return HuggingFaceInferenceEmbeddings(model_name=model_name)
    raise ValueError(f"Unsupported EMBEDDING_BACKEND: {backend_name}")


def _shared_backend(model_name: str, backend_name: str = EMBEDDING_BACKEND) -> Embeddings:
    # Serialize first load so concurrent requests do not initialize duplicate models.
    with _BACKEND_LOAD_LOCK:
        return _load_backend(model_name, backend_name)


class EmbeddingService(Embeddings):
    """Expose one embedding model through the LangChain Embeddings contract."""

    def __init__(
        self,
        model_name: str = DEFAULT_EMBEDDING_MODEL,
        backend: Embeddings | None = None,
        backend_name: str = EMBEDDING_BACKEND,
    ) -> None:
        self.model_name = model_name
        # The chunker gives these 4 tokens back when it works out the window, so every model here reserves them.
        self.max_sequence_length = EMBEDDING_MAX_SEQUENCE_LENGTH - (4 if model_name in DIMENSIONS else 0)
        self.backend_name = backend_name
        self._backend = backend if backend is not None else _shared_backend(model_name, backend_name)

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        inputs = ["passage: " + text for text in texts] if self.model_name in E5_STYLE_MODELS else texts
        return self._normalize(self._backend.embed_documents(inputs))

    def embed_query(self, text: str) -> list[float]:
        text = "query: " + text if self.model_name in E5_STYLE_MODELS else text
        return self._normalize([self._backend.embed_query(text)])[0]

    def _normalize(self, vectors):
        if self.model_name not in DIMENSIONS:
            return vectors
        import numpy as np
        if not vectors:
            return []
        values = np.asarray(vectors, dtype=np.float32)
        dimension = DIMENSIONS[self.model_name]
        if values.ndim != 2 or values.shape[1] != dimension or not np.isfinite(values).all():
            raise ValueError(f"{self.model_name} requires finite {dimension}-dimensional vectors")
        norms = np.linalg.norm(values, axis=1, keepdims=True)
        if (norms == 0).any():
            raise ValueError("The embedding model returned a zero vector")
        return (values / norms).tolist()
