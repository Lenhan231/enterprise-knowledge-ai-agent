"""python3 test_rq5.py"""
from label_page import merge
from pool import pool, shared_questions
from score import bootstrap, clusters, from_evidence, majority, question_metrics
from voyage import Reranker

m = question_metrics(["a", "x", "b"], {"a", "b"}, [["a"], ["b", "c"]])
assert m["hit@1"] == m["fe@5"] == m["recall@30"] == 1 and abs(m["ndcg@10"] - 1.5 / (1 + 1 / 1.5849625007)) < 1e-9
m = question_metrics(["x", "a", "y", "z", "w", "b"], {"a", "b"}, [["a"], ["b"]])
assert m["hit@1"] == m["fe@5"] == 0 and m["recall@30"] == 1  # b is sixth: one quote is missing from the top 5
row = lambda *v: {"question_id": "q", "passage_id": "p", **{f"rater_{i + 1}": x for i, x in enumerate(v)}}
assert majority([row("1", "1", "0")]) == {"q": {"p"}} and majority([row("0", "", "")]) == {"q": set()}
for bad in (row("", "", ""), row("1", "0", ""), row("2", "", "")):
    try:
        majority([bad])
    except SystemExit:
        continue
    raise AssertionError(bad)
assert from_evidence({"q": [["a", "b"], ["b", "c"]]}) == {"q": {"a", "b", "c"}}
assert len(set(clusters([{"doc_ids": "A"}, {"doc_ids": "A;B"}, {"doc_ids": "B"}, {"doc_ids": "C"}]))) == 2
low, high = bootstrap([0, 1] * 50, list(range(100)))
assert 0.35 < low < 0.5 < high < 0.65
run = {"q": {"ranked": [[f"c{i}", 1] for i in range(30)]}}
got = pool([{"question_id": "q"}], [run, run], {"q": [["c0", "gold"]]})
assert sorted(c for _, c in got) == sorted([f"c{i}" for i in range(10)] + ["gold"])
assert pool([{"question_id": "q"}], [run], {}, known={("q", f"c{i}") for i in range(9)}) == [("q", "c9")]
qs = [{"question_id": f"{t}{i}", "type": t} for t, n in (("fact", 40), ("procedure", 15), ("table", 15), ("multi", 15)) for i in range(n)]
assert len(shared_questions(qs)) == 30 and shared_questions(qs) == shared_questions(qs)
pair = {"question_id": "q", "passage_id": "p", "rater_1": "", "rater_2": "", "rater_3": ""}
label = lambda v: [{"question_id": "q", "passage_id": "p", "label": v}]
assert merge([dict(pair)], [label("1"), label("0"), []])[0] == {**pair, "rater_1": "1", "rater_2": "0"}
for files in ([label("2"), [], []], [[{"question_id": "q", "passage_id": "?", "label": "1"}], [], []]):
    try:
        merge([dict(pair)], files)
    except SystemExit:
        continue
    raise AssertionError(files)


class FakeVoyage:  # the score of a passage is its length, so splitting a call must not change the order
    def post(self, path, body):
        return {"data": [{"index": i, "relevance_score": len(d)} for i, d in enumerate(body["documents"])][::-1]}, 5.0


class Passage:
    def __init__(self, content):
        self.content = content

    def model_copy(self, update):
        return self.content, update["retrieval_score"]


for size in (2, 1000):
    reranker = Reranker(FakeVoyage(), "rerank-3", size)
    ranked, details = reranker.rerank("q", [Passage("x" * n) for n in (2, 5, 1, 4, 3)], 5)
    assert [score for _, score in ranked] == [5, 4, 3, 2, 1] and all(len(text) == score for text, score in ranked)
    assert details["reranker_latency_ms"] == (15 if size == 2 else 5) and reranker.count == 5
print("ok")
