from core.retrieval.retrieval import RetrievalRequest, RetrievedChunk
from core.retrieval.retrieval_service import RetrievalService


def chunk(i, parent, score=0.5):
    meta = {"document_id": "d", **({"article_title": parent} if parent else {})}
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
    def rerank(self, query, chunks, top_k, maxp=False):
        assert top_k == len(chunks) == 4 and maxp
        scores = {0: 1.0, 1: 3.0, 2: 5.0, 3: 2.0}
        ranked = sorted(chunks, key=lambda c: -scores[c.chunk_index])
        return [c.model_copy(update={"retrieval_score": scores[c.chunk_index]}) for c in ranked], {}


def test_dense_rerank_keeps_best_passage_per_article():
    service = RetrievalService(repository=Repo(), embedding_service=Embedder(), reranker=Reranker())
    response = service.retrieve(RetrievalRequest(query="q", top_k=2), method="dense_rerank")
    assert [r.location.chunk_index for r in response.results] == [2, 1]


def test_trace_lists_every_passage_in_search_order_with_its_rerank_score():
    service = RetrievalService(repository=Repo(), embedding_service=Embedder(), reranker=Reranker())
    request = RetrievalRequest(query="q", top_k=2)
    trace = service.retrieve(request, method="dense_rerank", trace=True).retrieval_details["trace"]
    assert trace["vector"] == [0.0]
    ranks = {p["chunk_index"]: (p["similarity"], p["score"]) for p in trace["passages"]}
    assert ranks == {0: (0.5, 1.0), 1: (0.5, 3.0), 2: (0.5, 5.0), 3: (0.5, 2.0)}
    assert "trace" not in service.retrieve(request, method="dense_rerank").retrieval_details


def test_maxp_windows_overlap_by_half_and_take_the_best_window():
    from core.retrieval.reranker import maxp_pairs, maxp_scores

    class Tok:
        def __call__(self, text, add_special_tokens=False):
            return {"input_ids": text.split()}

        def decode(self, ids):
            return " ".join(ids)

    long_text = " ".join(f"w{i}" for i in range(100))
    pairs, owner = maxp_pairs(Tok(), 44, "q1 q2", ["short text", long_text])  # budget = 44 - 2 - 4 = 38, half 19
    assert owner[0] == 0 and set(owner[1:]) == {1}
    windows = [p[1].split() for p in pairs[1:]]
    assert all(len(w) <= 38 for w in windows) and windows[1][0] == "w19" and windows[-1][-1] == "w99"
    assert maxp_scores(owner, [1.0] + list(range(len(owner) - 1)), 2) == [1.0, float(len(owner) - 2)]
