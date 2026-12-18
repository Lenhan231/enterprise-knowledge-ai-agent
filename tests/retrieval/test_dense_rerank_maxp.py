from core.retrieval.retrieval import RetrievalRequest, RetrievedChunk
from core.retrieval.retrieval_service import RetrievalService


def chunk(i, parent, score=0.5):
    meta = {"document_id": "d", **({"parent_id": parent} if parent else {})}
    return RetrievedChunk(document_name="d.pdf", chunk_index=i, content=f"c{i}", metadata=meta, retrieval_score=score)


class Repo:
    def similarity_search(self, embedding, top_k, **kwargs):
        assert kwargs["method"] == "dense" and top_k == 100
        return [chunk(0, "article-1"), chunk(1, "article-2"), chunk(2, "article-1"), chunk(3, None)]


class Embedder:
    model_name = "m"

    def embed_query(self, text):
        return [0.0]


class Reranker:
    def rerank(self, query, chunks, top_k):
        assert top_k == len(chunks) == 4
        scores = {0: 1.0, 1: 3.0, 2: 5.0, 3: 2.0}
        ranked = sorted(chunks, key=lambda c: -scores[c.chunk_index])
        return [c.model_copy(update={"retrieval_score": scores[c.chunk_index]}) for c in ranked], {}


def test_dense_rerank_keeps_best_passage_per_article():
    service = RetrievalService(repository=Repo(), embedding_service=Embedder(), reranker=Reranker())
    response = service.retrieve(RetrievalRequest(query="q", top_k=2), method="dense_rerank")
    assert [r.location.chunk_index for r in response.results] == [2, 1]
