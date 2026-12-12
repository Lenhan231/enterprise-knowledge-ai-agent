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
import rq1_reference  # noqa: E402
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

    def test_skip_top_drops_first_non_gold_of_each_list(self):
        sim = lambda c: 0.1
        # dense without gold: a b c d; bm25 without gold: x y z -> skip 2 -> dense c d, bm25 z
        negs, _ = mine.pick(["a", "p", "b", "c", "d"], ["x", "y", "p", "z"], ["p"], sim, pos_sim=0.9, n=4, skip=2)
        self.assertEqual(negs, ["c", "z", "d"])
        self.assertEqual(mine.pick(["a", "b"], ["x"], ["p"], sim, pos_sim=0.9, n=4, skip=0)[0], ["a", "x", "b"])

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


def res(ndcg, fe):
    return {"dense": {"run": {"ndcg@10": ndcg, "full_evidence_questions": fe}}}


class Select(unittest.TestCase):
    def test_ndcg_first(self):
        self.assertEqual(evaluate.select({"ep1": res(0.70, 9), "ep2": res(0.71, 5)}, ["ep1", "ep2"]), "ep2")

    def test_tie_ndcg_then_fe_then_earlier(self):
        r = {"ep1": res(0.7, 5), "ep2": res(0.7, 7), "ep3": res(0.7, 7)}
        self.assertEqual(evaluate.select(r, ["ep1", "ep2", "ep3"]), "ep2")


class EarlyStop(unittest.TestCase):
    def test_patience_one(self):
        r = {"ep1": res(0.70, 5), "ep2": res(0.72, 5), "ep3": res(0.71, 9), "ep4": res(0.72, 5)}
        self.assertEqual(train.best_and_stop(r, ["ep1"], 1), ("ep1", False))
        self.assertEqual(train.best_and_stop(r, ["ep1", "ep2"], 1), ("ep2", False))
        self.assertEqual(train.best_and_stop(r, ["ep1", "ep2", "ep3"], 1), ("ep2", True))  # FE gain alone does not count
        self.assertEqual(train.best_and_stop(r, ["ep1", "ep2", "ep3", "ep4"], 2), ("ep2", True))  # equal is no gain

    def test_patience_two_waits(self):
        r = {"ep1": res(0.72, 5), "ep2": res(0.71, 5), "ep3": res(0.73, 5)}
        self.assertEqual(train.best_and_stop(r, ["ep1", "ep2"], 2), ("ep1", False))
        self.assertEqual(train.best_and_stop(r, ["ep1", "ep2", "ep3"], 2), ("ep3", False))


class Reference(unittest.TestCase):
    def test_convert_one_config(self):
        lines = [json.dumps({"config": c, "query_id": q, "top30": [f"{c}{q}"]}) for c in ("aiteam", "hyb_aiteam") for q in "ab"]
        self.assertEqual(rq1_reference.convert(lines, "hyb_aiteam"),
                         [{"query_id": "a", "ranked": ["hyb_aiteama"]}, {"query_id": "b", "ranked": ["hyb_aiteamb"]}])
        with self.assertRaises(SystemExit):
            rq1_reference.convert(lines, "bm25")


class Batch(unittest.TestCase):
    def test_global_batch_fixed(self):
        self.assertEqual([C.per_device_batch(n) for n in (1, 2)], [64, 32])
        with self.assertRaises(AssertionError):
            C.per_device_batch(3)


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
                evaluate.DevEval(C.MODELS["e5base"], "e5base", root, Path(d) / "split.json", Path(d) / "o", "cpu", None, None)

    def test_fixed_settings(self):
        self.assertEqual((C.EPOCHS, C.PATIENCE, C.BATCH, C.WARMUP, C.N_NEG, C.MARGIN, C.SKIP_TOP, C.SEED, C.MAX_LEN),
                         (5, 1, 64, 0.10, 4, 0.95, 0, 42, 512))
        self.assertEqual({k: v["revision"] for k, v in C.MODELS.items()},
                         {k: C.Z.DENSE[k]["revision"] for k in ("bgem3", "aiteam", "e5base")})
        self.assertEqual(C.MODELS["e5base"]["qp"], "query: ")


if __name__ == "__main__":
    unittest.main()
