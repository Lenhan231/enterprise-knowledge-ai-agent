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
import small_g  # noqa: E402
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


def add_copy(root: Path, of="law+0", new="law+9z"):
    """An unlabeled article with exactly the text of `of` (as the 715 identical-text groups of ../dups.py)."""
    docs = C.jsonl(root / "corpus.jsonl")
    docs.append({**next(d for d in docs if d["_id"] == of), "_id": new})
    (root / "corpus.jsonl").write_text("".join(json.dumps(d, ensure_ascii=False) + "\n" for d in docs), encoding="utf-8")
    return root


class GoldCopies(unittest.TestCase):
    def test_mine_never_takes_a_gold_copy(self):
        import numpy as np
        from unittest import mock
        with tempfile.TemporaryDirectory() as d:
            root = add_copy(fake_root(Path(d) / "src"))
            data = C.load(root)
            ids = [x["_id"] for x in data["docs"]]
            # the copy is q0's best non-gold candidate and under the margin, so only the copy rule can keep it out
            dv = np.full((len(ids), 2), 0.1, dtype=np.float32)
            dv[ids.index("law+0")] = dv[ids.index("law+1")] = (1.0, 0.0)
            dv[ids.index("law+9z")] = (0.5, 0.0)
            qv = np.tile(np.array([1.0, 0.0], dtype=np.float32), (len(data["queries"]), 1))
            with mock.patch.object(mine.C, "load_model", return_value=None), \
                    mock.patch.object(mine.C, "corpus_embeddings", return_value=(dv, None)), \
                    mock.patch.object(mine.C, "encode", return_value=qv):
                stats = mine.run({"name": "x", "revision": "r", "qp": ""}, root, Path(d) / "o" / "neg.jsonl", None, "cpu")
            rows = C.jsonl(Path(d) / "o" / "neg.jsonl")
            self.assertFalse(any("law+9z" in r["negative_ids"] for r in rows if r["query_id"] == "q0"))
            self.assertTrue(all(len(r["negative_ids"]) == C.N_NEG for r in rows))
            self.assertEqual((stats["gold_copies_excluded"], stats["questions_with_gold_copy_in_pool"]), (1, 1))
            # for other questions the copy is an ordinary article and may be a negative
            self.assertTrue(any("law+9z" in r["negative_ids"] for r in rows if r["query_id"] != "q0"))

    def test_collapsed_scoring_reported_next_to_raw(self):
        with tempfile.TemporaryDirectory() as d:
            root = add_copy(fake_root(Path(d) / "src"), of="law+2")
            # q2 (gold law+2) ranks the unlabeled copy first: a miss as is, a hit once copies count as one article
            run = Path(d) / "run.jsonl"
            ranked = {"q0": ["law+0", "law+1"], "q1": ["law+1"], "q2": ["law+9z", "law+2"], "q3": ["law+3"]}
            evaluate.write_run(run, ranked, {q: {c: 1.0 - i / 10 for i, c in enumerate(r)} for q, r in ranked.items()})
            raw = evaluate.score(root, run, None, Path(d) / "raw.json")
            col = evaluate.score(root, run, None, Path(d) / "col.json", collapse=True)
            self.assertEqual((raw["collapse_duplicates"], col["collapse_duplicates"]), (False, True))
            self.assertAlmostEqual(raw["run"]["hit@1"], 0.75)
            self.assertAlmostEqual(col["run"]["hit@1"], 1.0)
            self.assertGreater(col["run"]["ndcg@10"], raw["run"]["ndcg@10"])


    def test_dev_eval_writes_both_tables_and_split_latency(self):
        import numpy as np
        from unittest import mock
        import latency
        with tempfile.TemporaryDirectory() as d:
            root = add_copy(fake_root(Path(d) / "src"), of="law+2")
            data = C.load(root)
            (Path(d) / "split.json").write_text(json.dumps({"dev": [q["query_id"] for q in data["queries"]], "train": []}))
            ids = [x["_id"] for x in data["docs"]]
            dv = np.eye(len(ids), dtype=np.float32)
            qv = np.stack([dv[ids.index(g)] for g in ("law+0", "law+1", "law+9z", "law+3")])  # q2 finds only the copy
            ev = evaluate.DevEval({"name": "x", "revision": "r", "qp": ""}, "x", root, Path(d) / "split.json",
                                  Path(d) / "o", "cpu", None, None)
            with mock.patch.object(C, "corpus_embeddings", return_value=(dv, None)), \
                    mock.patch.object(C, "encode", return_value=qv):
                ev("base", None, None)
            m = ev.summary()
            self.assertLess(m["table"]["base"]["dense"]["hit@1"], m["table_collapsed"]["base"]["dense"]["hit@1"])
            self.assertTrue({"query_encode_ms_per_query", "top100_search_ms_per_query"} <= m["cost"]["base"].keys())
            with mock.patch.object(C, "encode", side_effect=lambda m, t, p: qv[:1]):
                enc, search = latency.time_questions(None, {"qp": ""}, ["a"] * 5, dv, "cpu")
            self.assertEqual((len(enc), len(search)), (2, 2))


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


class Pair(unittest.TestCase):
    def test_negatives_do_not_depend_on_training_seed(self):
        import inspect
        import random

        import numpy as np
        from unittest import mock
        self.assertNotIn("seed", inspect.signature(mine.run).parameters)
        with tempfile.TemporaryDirectory() as d:
            root = fake_root(Path(d) / "src", n_docs=6)
            data = C.load(root)
            dv = np.ones((len(data["docs"]), 2), dtype=np.float32)  # all ties at the margin: every negative is random fill
            qv = np.ones((len(data["queries"]), 2), dtype=np.float32)
            outs = []
            for s in (43, 44):
                random.seed(s), np.random.seed(s)
                with mock.patch.object(mine.C, "load_model"), \
                        mock.patch.object(mine.C, "corpus_embeddings", return_value=(dv, None)), \
                        mock.patch.object(mine.C, "encode", return_value=qv):
                    stats = mine.run({"name": "x", "revision": "r", "qp": ""}, root, Path(d) / f"{s}" / "n.jsonl", None, "cpu")
                outs.append((Path(d) / f"{s}" / "n.jsonl").read_text())
            self.assertGreater(stats["filled_random"], 0)
            self.assertEqual(outs[0], outs[1])

    def test_cells_run_together_and_failure_is_reported(self):
        with tempfile.TemporaryDirectory() as d:
            ok = f"import time, pathlib; time.sleep(0.5); pathlib.Path({d!r}, 'ok').write_text('x')"
            failed = pipeline.run_cells({"a": ([sys.executable, "-c", ok], None),
                                         "b": ([sys.executable, "-c", "raise SystemExit(3)"], None)})
            self.assertEqual(failed, ["b"])
            self.assertTrue((Path(d) / "ok").exists())  # the other cell finished and kept its output

    def test_pair_mode_preps_once_then_two_cells_one_gpu_each(self):
        from unittest import mock
        with tempfile.TemporaryDirectory() as d:
            w = Path(d) / "w"
            for part in ("dev", "train"):
                fake_root(w / part)
            (w / "split.json").write_text("{}")
            argv = ["pipeline.py", "--models", "aiteam", "--lr", "1e-5", "--skip-top", "0", "--seeds", "43", "44",
                    "--work", str(w), "--out", str(Path(d) / "out")]
            with mock.patch.object(sys, "argv", argv), mock.patch.object(pipeline, "sh") as sh, \
                    mock.patch.object(pipeline, "run_cells", return_value=[]) as cells:
                pipeline.main()
            self.assertEqual([Path(c.args[0]).name for c in sh.call_args_list], ["mine.py", "evaluate.py"])
            run = cells.call_args.args[0]
            self.assertEqual(list(run), ["s43", "s44"])
            self.assertEqual([env["CUDA_VISIBLE_DEVICES"] for _, env in run.values()], ["0", "1"])
            cmds = [list(map(str, cmd)) for cmd, _ in run.values()]
            for cmd, seed in zip(cmds, ("43", "44")):
                self.assertEqual(cmd[cmd.index("--seed") + 1], seed)
                self.assertEqual(cmd[cmd.index("--mini-batch") + 1], "2")  # DataParallel seed 42: chunk 4 = 2 per GPU
                self.assertIn("--no-latency", cmd)
                self.assertNotIn("--smoke", cmd)
            self.assertEqual({c[c.index("--negatives") + 1] for c in cmds}, {str(w / "mine-aiteam-skip0" / "negatives.jsonl")})
            with mock.patch.object(sys, "argv", argv), mock.patch.object(pipeline, "sh"), \
                    mock.patch.object(pipeline, "run_cells", return_value=["s44"]):
                with self.assertRaises(SystemExit) as e:
                    pipeline.main()
            self.assertIn("s44", str(e.exception.code))  # non-zero exit: the kernel fails visibly


class WordTok:
    """Fake tokenizer: one token per word, decode joins with spaces (enough for longdoc_f.windows)."""
    def __init__(self):
        self.vocab = []

    def __call__(self, text, add_special_tokens=True):
        ids = [self.vocab.index(w) if w in self.vocab else self.vocab.append(w) or len(self.vocab) - 1 for w in text.split()]
        return {"input_ids": ids}

    def decode(self, ids):
        return " ".join(self.vocab[i] for i in ids)


class SmallG(unittest.TestCase):
    def test_windows_reuse_longdoc_f_and_cache(self):
        import longdoc_f
        from unittest import mock
        tok = WordTok()
        docs = [{"text": "a b c"}, {"text": " ".join(f"w{i}" for i in range(700))}]
        cfg = {"name": "x/y", "dp": "passage: ", "max_len": 512}
        with tempfile.TemporaryDirectory() as d:
            texts, starts = small_g.article_windows(tok, docs, cfg, Path(d))
            size = 512 - 2 - 1  # one prefix token for the fake tokenizer
            self.assertEqual(texts, [t for x in docs for t in longdoc_f.windows(tok, x["text"], size, small_g.STRIDE)])
            self.assertEqual(list(starts), [0, 1])
            self.assertEqual(len(texts), 3)  # 700 tokens, 509 per window, stride 256: starts 0, 191
            with mock.patch.object(small_g, "windows", side_effect=AssertionError("not cached")):
                self.assertEqual(small_g.article_windows(tok, docs, cfg, Path(d))[0], texts)

    def test_maxp_reduce(self):
        import numpy as np
        rng = np.random.default_rng(0)
        wv, qv, starts = rng.standard_normal((7, 3)), rng.standard_normal((5, 3)), np.array([0, 2, 3])
        got = small_g.maxp(wv, qv, starts, chunk=2)
        s = qv @ wv.T
        self.assertTrue(np.allclose(got, np.stack([s[:, 0:2].max(1), s[:, 2], s[:, 3:].max(1)], 1)))

    def test_gold_window_and_negatives_skip_gold_copies(self):
        import numpy as np
        # articles: 0 gold (windows 0-1), 1 copy of gold (2), 2..9 one window each with falling scores
        starts = np.array([0, 2, 3, 4, 5, 6, 7, 8, 9, 10])
        s = np.array([0.3, 0.8, 0.99, 0.9, 0.85, 0.7, 0.6, 0.5, 0.4, 0.35, 0.2])
        gw, negs = small_g.hard_windows(s, starts, [0], {0, 1}, k=30, n=7)
        self.assertEqual(gw, {0: 1})  # best window of the gold article
        self.assertNotIn(2, negs)  # the identical-text copy is never a negative, even when the teacher ranks it first
        self.assertEqual(negs, [3, 4, 5, 6, 7, 8, 9])
        with self.assertRaises(AssertionError):
            small_g.hard_windows(s, starts, [0], {0, 1}, k=5, n=7)  # only 3 non-gold articles in the top 5

    def test_index_size(self):
        self.assertEqual(small_g.index_size(87214, 1024), {"n_vectors": 87214, "dim": 1024, "fp32_mb": 340.7, "fp16_mb": 170.3})

    def test_label_shape_and_columns(self):
        ex = [{"query_id": "q", "gold": 0, "negs": list(range(1, 8)), "label": [0.9] + [0.5] * 7}]
        cfg = {"qp": "query: ", "dp": "passage: "}
        w = [f"w{i}" for i in range(8)]
        kd = small_g.to_cols(ex, {"q": "Q"}, w, cfg, 7, True)
        self.assertEqual(list(kd), ["anchor", "positive"] + [f"negative_{i}" for i in range(1, 8)] + ["label"])
        self.assertEqual(len(kd["label"][0]), 1 + small_g.N_KD)
        self.assertEqual((kd["anchor"][0], kd["positive"][0], kd["negative_7"][0]), ("query: Q", "passage: w0", "passage: w7"))
        ft = small_g.to_cols(ex, {"q": "Q"}, w, cfg, C.N_NEG, False)
        self.assertEqual(list(ft), ["anchor", "positive"] + [f"negative_{i}" for i in range(1, 5)])
        # the first 2 + 4 columns of the KD rows are exactly the FT rows (MNRL part of c = loss of b)
        self.assertEqual([kd[k] for k in ft], [ft[k] for k in ft])


if __name__ == "__main__":
    unittest.main()
