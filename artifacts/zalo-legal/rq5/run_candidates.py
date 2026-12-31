"""run_retrieval.py with another number of candidates, and optionally BM25 in the first stage.

  python run_candidates.py <embedding|hybrid> <candidates> <the options of run_retrieval.py>

hybrid, fixed before any of its scores was seen (31 December 2026): the top 100 of the embedding and the top 100 of BM25 (k1 1.2,
b 0.75, the application's stop words) are joined by reciprocal rank fusion (k 60, equal weights); reranking is unchanged."""
import math, os, re, sys
from collections import Counter
DEPTH, K = 100, 60

class BM25:
    def __init__(self, texts):
        self.tf = [Counter(re.findall(r"\w+", t.casefold())) for t in texts]
        self.n = [sum(c.values()) for c in self.tf]
    def rank(self, terms, allowed, depth):
        """Best first, among the allowed chunks only; statistics use the same chunks, as in the application."""
        terms = set(terms); size = len(allowed); mean = sum(self.n[i] for i in allowed) / size
        df = {t: sum(t in self.tf[i] for i in allowed) for t in terms}
        score = {}
        for i in allowed:
            s = sum(math.log(1 + (size - df[t] + .5) / (df[t] + .5)) * f * 2.2 / (f + 1.2 * (.25 + .75 * self.n[i] / mean))
                    for t in terms if (f := self.tf[i].get(t)))
            if s: score[i] = s
        return sorted(score, key=lambda i: (-score[i], i))[:depth]

def rrf(*lists):
    score = Counter()
    for ranked in lists:
        for place, i in enumerate(ranked, 1): score[i] += 1 / (K + place)
    return sorted(score, key=lambda i: (-score[i], i))

if __name__ == "__main__":
    b = BM25(["xe máy vượt đèn đỏ", "xe ô tô vượt đèn đỏ bị phạt", "nghỉ phép năm"])
    assert b.rank(["máy", "đỏ"], [0, 1, 2], 9) == [0, 1] and b.rank(["máy"], [1, 2], 9) == [] and rrf([1, 2], [2, 3])[0] == 2
    import run_retrieval
    first, run_retrieval.TOP = sys.argv.pop(1), int(sys.argv.pop(1))
    assert first in ("embedding", "hybrid")
    if first == "hybrid":
        src = sys.argv[sys.argv.index("--src") + 1]; sys.path.insert(0, src)
        os.environ.update(DATABASE_URL="", RERANKER_URL="", EMBEDDINGS_URL="", EMBEDDING_BACKEND="local", KNOWLEDGE_CONTEXT_RADIUS="0",
                          RERANKER_MODEL="mminilm", HF_HUB_OFFLINE="1", TOKENIZERS_PARALLELISM="false")
        from core.retrieval import retrieval_service
        from core.retrieval.methods.common import lexical_tsquery
        class Hybrid:
            bm = {}
            def __init__(self, table): self.table = table
            def similarity_search(self, vector, limit, query=None, method="dense", company=None, roles=None):
                every = self.table.similarity_search(vector, 10**6, query=query, method=method, company=company, roles=roles)
                key = tuple(roles)
                by = {(c.metadata["document_id"], c.chunk_index): c for c in every}
                if key not in Hybrid.bm:
                    names = sorted(by); Hybrid.bm[key] = (names, BM25([by[n].content for n in names]))
                names, bm = Hybrid.bm[key]
                order = {n: i for i, n in enumerate(names)}
                dense = [order[c.metadata["document_id"], c.chunk_index] for c in every[:DEPTH]]
                return [by[names[i]] for i in rrf(dense, bm.rank(lexical_tsquery(query).split(" | "), range(len(names)), DEPTH))[:limit]]
        plain = retrieval_service.RetrievalService.__init__
        def init(self, *a, repository=None, **k): plain(self, *a, repository=Hybrid(repository), **k)
        retrieval_service.RetrievalService.__init__ = init
    run_retrieval.main()
