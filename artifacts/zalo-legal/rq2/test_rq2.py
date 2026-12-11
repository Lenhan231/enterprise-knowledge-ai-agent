"""Small offline checks on fake data (CPU, no model download). Run: python -m unittest test_rq2.py"""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402
import evaluate  # noqa: E402
import mine  # noqa: E402
import pipeline  # noqa: E402
import train  # noqa: E402


def fake_root(root: Path, n_docs=10, n_queries=4):
    root.mkdir(parents=True, exist_ok=True)
    docs = [{"_id": f"law+{i}", "title": f"Điều {i}", "text": f"Điều {i} nội dung {i}", "metadata": {"source_page_id": "law"}}
            for i in range(n_docs)]
    gold = {f"q{j}": [f"law+{j}"] + ([f"law+{j + 1}"] if j == 0 else []) for j in range(n_queries)}
    w = lambda name, rows: (root / name).write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8")
    w("corpus.jsonl", docs)
    w("queries.jsonl", [{"query_id": q, "text": f"câu {q}", "source_set": "zalo", "evidence_size": len(g)} for q, g in gold.items()])
    w("evidence_bundles.jsonl", [{"query_id": q, "sufficient_evidence_sets": [g]} for q, g in gold.items()])
    (root / "qrels.tsv").write_text("query_id\tcorpus_id\tscore\n" + "".join(f"{q}\t{d}\t1\n" for q, g in gold.items() for d in g),
                                    encoding="utf-8")
    return root


class Pick(unittest.TestCase):
    def test_interleave_skip_positive_and_margin(self):
        sim = {"a": 0.5, "b": 0.99, "c": 0.4, "d": 0.3, "e": 0.2, "p": 0.9}.get
        negs, dropped = mine.pick(["p", "b", "a", "e"], ["a", "c", "d"], ["p"], sim, pos_sim=0.9, n=4, margin=0.95)
        # dense p (positive) skipped, bm25 a kept, dense b dropped (0.99 > 0.855), bm25 c, dense a (repeat), bm25 d, dense e
        self.assertEqual(negs, ["a", "c", "d", "e"])
        self.assertEqual(dropped, 1)

    def test_short_pool(self):
        negs, _ = mine.pick(["x"], [], ["p"], lambda c: 0.1, pos_sim=0.9, n=4)
        self.assertEqual(negs, ["x"])

    def test_margin_boundary_kept(self):
        negs, dropped = mine.pick(["x"], [], ["p"], lambda c: 0.95 * 0.8, pos_sim=0.8, n=1)
        self.assertEqual((negs, dropped), (["x"], 0))


class Rows(unittest.TestCase):
    def test_build_rows_prefixes(self):
        docs = [{"_id": "a", "text": "A"}, {"_id": "b", "text": "B"}, {"_id": "c", "text": "C"}, {"_id": "d", "text": "D"},
                {"_id": "e", "text": "E"}]
        cfg = {"qp": "query: ", "dp": "passage: "}
        rows = train.build_rows([{"query_id": "q", "positive_id": "a", "negative_ids": ["b", "c", "d", "e"]}], docs,
                                [{"query_id": "q", "text": "Q"}], cfg)
        self.assertEqual(rows["anchor"], ["query: Q"])
        self.assertEqual(rows["positive"], ["passage: A"])
        self.assertEqual([rows[f"negative_{i}"][0] for i in range(1, 5)], ["passage: B", "passage: C", "passage: D", "passage: E"])

    def test_positive_among_negatives_rejected(self):
        docs = [{"_id": x, "text": x} for x in "abcde"]
        with self.assertRaises(AssertionError):
            train.build_rows([{"query_id": "q", "positive_id": "a", "negative_ids": ["a", "c", "d", "e"]}], docs,
                             [{"query_id": "q", "text": "Q"}], {"qp": "", "dp": ""})


class Select(unittest.TestCase):
    def test_tie_takes_earlier_epoch(self):
        r = lambda n: {"dense": {"run": {"full_evidence_questions": n}}}
        self.assertEqual(evaluate.select({"ep1": r(5), "ep2": r(7), "ep3": r(7)}, ["ep1", "ep2", "ep3"]), "ep2")


class Data(unittest.TestCase):
    def test_subset_loads_and_keeps_gold(self):
        with tempfile.TemporaryDirectory() as d:
            src = fake_root(Path(d) / "src")
            pipeline.subset(src, Path(d) / "dst", n_queries=2, n_docs=1)
            data = C.load(Path(d) / "dst")
            self.assertEqual([q["query_id"] for q in data["queries"]], ["q0", "q1"])
            self.assertEqual({x["_id"] for x in data["docs"]}, {"law+0", "law+1", "law+2"})

    def test_bm25_cut_to_positive_and_keep(self):
        with tempfile.TemporaryDirectory() as d:
            data = C.load(fake_root(Path(d) / "src"))
            ranked, pos = C.bm25(data["docs"], data["queries"], Path(d) / "c" / "b.pkl", keep=3)
            self.assertTrue(all(len(r) == min(pos[q], 3) for q, r in ranked.items()))
            self.assertEqual(C.bm25([], [], Path(d) / "c" / "b.pkl"), (ranked, pos))  # read back from cache

    def test_eval_refuses_non_dev(self):
        with tempfile.TemporaryDirectory() as d:
            root = fake_root(Path(d) / "src")
            (Path(d) / "split.json").write_text(json.dumps({"dev": ["q0"], "train": []}))
            with self.assertRaises(AssertionError):
                evaluate.run(C.MODELS["e5base"], "e5base", root, Path(d) / "split.json", Path(d) / "o", [], "cpu", None, None)

    def test_fixed_settings(self):
        self.assertEqual((C.EPOCHS, C.BATCH, C.N_NEG, C.MARGIN, C.SEED, C.MAX_LEN), (3, 32, 4, 0.95, 42, 512))
        self.assertEqual({k: v["revision"] for k, v in C.MODELS.items()},
                         {k: C.Z.DENSE[k]["revision"] for k in ("bgem3", "aiteam", "e5base")})
        self.assertEqual(C.MODELS["e5base"]["qp"], "query: ")


if __name__ == "__main__":
    unittest.main()
