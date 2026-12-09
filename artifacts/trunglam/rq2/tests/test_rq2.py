import unittest
import hashlib

import sys
from unittest import mock

from config import MODELS, MODEL_KEY, PRODUCT_PROMPT_SHA256, SYSTEM_PROMPT, model_spec
from evaluation.scores import aggregate_judge, length_report, score
from methods.common import chat_messages, fewshot_examples, fewshot_messages, judge_text, template_batch
import run
from evaluation.stats import bootstrap_ci, compare, sign_test
from evaluation.tiered import CRITERIA, HUMAN, decide, pick_sample, pilot_report, route
from tools.data import apply_edits, load, sha

class ScoreTests(unittest.TestCase):
    def test_fake_records(self):
        gold = [{"sample_id": "example-001", "answerable": True, "gold_evidence_ids": ["fake-a"]},
                {"id": "example-002", "answerable": False, "evidence_ids": []}]
        predictions = [{"id": "example-001", "model": "base", "cited_ids": ["fake-a"], "refused": False},
                       {"id": "example-002", "model": "base", "cited_ids": [], "refused": True}]
        self.assertEqual(score(predictions, gold)["base"],
                         {"citation_accuracy": 1.0, "refusal_rate_insufficient": 1.0,
                          "false_refusal_rate_answerable": 0.0})
        predictions[0]["cited_ids"].append("fake-wrong")
        self.assertEqual(score(predictions, gold)["base"]["citation_accuracy"], 0.0)
        predictions[0]["refused"] = True
        self.assertEqual(score(predictions, gold)["base"]["false_refusal_rate_answerable"], 1.0)
        self.assertEqual(aggregate_judge([{"id": "example-001", "model": "base", "criterion": "fake", "score": 2}]),
                         {("base", "fake"): 2.0})

    def test_prompt_matches_production_hash(self):
        self.assertEqual(hashlib.sha256(SYSTEM_PROMPT.encode()).hexdigest(), PRODUCT_PROMPT_SHA256)

    def test_judge_text_drops_markers(self):
        self.assertEqual(judge_text("Bảo hành 12 tháng [S1].\n- Miễn phí 【nguồn: s2】"),
                         "Bảo hành 12 tháng.\n- Miễn phí")

    def test_prompt_is_filled_like_production(self):
        messages = chat_messages("Nguồn:\n{context}\n\nCâu hỏi:\n{question}\n\nTrả lời bằng tiếng Việt:\n",
                                 "Nguồn:\n[S1]\n{a}\n\nCâu hỏi:\nHỏi?\n\nTrả lời bằng tiếng Việt:")
        self.assertEqual([m["role"] for m in messages], ["user"])
        self.assertEqual(messages[0]["content"][0]["text"],
                         "Nguồn:\n[S1]\n{a}\n\nCâu hỏi:\nHỏi?\n\nTrả lời bằng tiếng Việt:\n")

    def test_edit_keeps_citation_markers(self):
        row = {"question": "Cũ?", "answer": "Cũ. [S4] [S3]"}
        apply_edits(row, {"question": "", "answer": "Mới."})
        self.assertEqual(row, {"question": "Cũ?", "answer": "Mới. [S4] [S3]"})
        apply_edits(row, {"question": "Mới?", "answer": ""})
        self.assertEqual(row, {"question": "Mới?", "answer": "Mới. [S4] [S3]"})

    def test_tiered_table_from_judge_selection(self):
        # rows of the table in JUDGE_SELECTION.md, one criterion at a time
        self.assertEqual(decide("relevance", [2, 1, 2]), 2)
        self.assertEqual(decide("factual_accuracy", [2, 0, 2]), HUMAN)
        self.assertEqual(decide("completeness", [0, 1, 2]), HUMAN)
        self.assertEqual(decide("clarity", [None, 1, 1]), 1)
        self.assertEqual(decide("clarity", [None, 1, 2]), HUMAN)

    def test_tiered_routing(self):
        top = {c: 2 for c in CRITERIA}
        self.assertEqual(route(top)["calls"], 1)
        self.assertFalse(route(top)["referred"])
        self.assertTrue(route(top, sampled=True)["referred"])
        weak = {**top, "factual_accuracy": 0}
        result = route(weak, {**top, "factual_accuracy": 0}, {**top, "factual_accuracy": 1})
        self.assertEqual(result["scores"]["factual_accuracy"], 0)
        self.assertFalse(result["referred"])
        self.assertTrue(route(weak, weak, top)["referred"])  # 0 against 2 on accuracy always goes to a person
        self.assertTrue(route(top | {"clarity": 1}, top | {"clarity": 2}, top | {"clarity": 0})["referred"])
        self.assertTrue(route(None, top, top)["gemma_invalid"])

    def test_sample_is_reproducible(self):
        ids = [f"x{i}" for i in range(10)]
        self.assertEqual(pick_sample(ids, 0.2, 42), pick_sample(reversed(ids), 0.2, 42))
        self.assertEqual(len(pick_sample(ids, 0.2, 42)), 2)

    def test_pilot_report_counts_leaked_serious_errors(self):
        top = {c: 2 for c in CRITERIA}
        routed = {"a": route(top), "b": route(top | {"factual_accuracy": 1}, top, top), "c": route(top, sampled=True)}
        report = pilot_report(routed, {"a": 0, "b": 2, "c": 0})
        self.assertEqual((report["human_zero"], report["tiered_leaked"], report["gemma_only_leaked"]), (2, 1, 2))
        self.assertEqual((report["referred"], report["judge_calls"], report["gemma_only_calls"]), (1, 5, 3))

    def test_length_report_uses_text_without_markers(self):
        rows = [{"model": "base", "answer": "abcd [S1]", "judge_answer": "abcd"}, {"model": "base", "answer": "ab"}]
        self.assertEqual(length_report(rows), {"base": 3.0})

    def test_sign_test_and_ci(self):
        self.assertEqual(sign_test([1, 1, 1, 1, 1]), (5, 0, 0.0625))
        self.assertEqual(sign_test([0, 0]), (0, 0, 1.0))
        low, high = bootstrap_ci([1, 1, 1, 1, 1, 1])
        self.assertEqual((low, high), (1.0, 1.0))
        self.assertIsNone(bootstrap_ci([1]))

    def test_compare_slices(self):
        gold = {"q1": {"answerable": True, "gold_evidence_ids": ["a"]},
                "q2": {"answerable": False, "gold_evidence_ids": []},
                "tl3k-v2-boundary-001": {"answerable": False, "gold_evidence_ids": []}}
        rows = [{"id": i, "model": m, "criterion": c, "score": 2 if m == "finetuned" else 1}
                for i in gold for m in ("base", "finetuned") for c in ("factual_accuracy", "relevance", "completeness", "clarity")]
        result = {(r["criterion"], r["slice"]): r for r in compare(rows, gold)}
        self.assertEqual(result[("clarity", "all")]["n"], 3)
        self.assertEqual(result[("clarity", "refusal")]["n"], 2)
        self.assertEqual(result[("clarity", "boundary")]["mean_diff"], 1.0)
        self.assertEqual(result[("clarity", "1 evidence chunk")]["wins"], 1)



class ModelTests(unittest.TestCase):
    def test_model_spec(self):
        self.assertEqual(MODEL_KEY, "qwen3.5-2b")
        self.assertEqual(model_spec("qwen3.5-2b")["family"], "qwen3.5")
        self.assertEqual(model_spec("llama-3.2-3b"), {
            "repo": "unsloth/Llama-3.2-3B-Instruct",
            "revision": "006f5dcd1393c3add266de40994ba96225e9689d", "family": "llama"})
        for spec in MODELS.values():
            self.assertEqual(set(spec), {"repo", "revision", "family"})

    def test_cli_accepts_model_key_and_seed(self):
        calls = []
        argv = ["run.py", "--model-key", "llama-3.2-3b", "train", "--data-dir", "d", "--out-dir", "o", "--seed", "7"]
        with mock.patch.object(sys, "argv", argv), mock.patch.dict(sys.modules, {"methods.sft": mock.Mock(train=lambda *a: calls.append(a))}):
            run.main()
        self.assertEqual([c[2:] for c in calls], [("llama-3.2-3b", 7)])
        with mock.patch.object(sys, "argv", ["run.py", "train", "--data-dir", "d", "--out-dir", "o"]), \
                mock.patch.dict(sys.modules, {"methods.sft": mock.Mock(train=lambda *a: calls.append(a))}):
            run.main()
        self.assertEqual(calls[-1][2:], ("qwen3.5-2b", 42))

    def test_chat_format_per_family(self):
        system = "Nguồn:\n{context}\n\nCâu hỏi:\n{question}\n\nTrả lời bằng tiếng Việt:\n"
        user = "Nguồn:\n[S1]\nA\n\nCâu hỏi:\nHỏi?\n\nTrả lời bằng tiếng Việt:"
        qwen = chat_messages(system, user, "qwen3.5")
        llama = chat_messages(system, user, "llama")
        self.assertEqual(llama[0]["content"], qwen[0]["content"][0]["text"])
        self.assertIsInstance(llama[0]["content"], str)
        self.assertEqual(qwen[0]["content"][0]["type"], "text")

        class Fake:
            def apply_chat_template(self, messages, **kwargs):
                return kwargs
        self.assertNotIn("enable_thinking", template_batch(Fake(), llama, True, "llama"))
        self.assertNotIn("processor_kwargs", template_batch(Fake(), llama, True, "llama"))
        self.assertFalse(template_batch(Fake(), qwen, True, "qwen3.5")["enable_thinking"])


def fake_train(n=20):
    system = "Nguồn:\n{context}\n\nCâu hỏi:\n{question}\n\nTrả lời bằng tiếng Việt:\n"
    return [{"sample_id": f"t{i:02d}", "answerable": i % 4 != 0, "system": system,
             "user": "Nguồn:\n[S1]\n" + "x" * (10 * i + 5) + f"\n\nCâu hỏi:\nQ{i}?\n\nTrả lời bằng tiếng Việt:",
             "target": f"Đáp án {i} [S1]"} for i in range(n)]


class FewshotTests(unittest.TestCase):
    def test_selection_deterministic_train_only_mix(self):
        rows = fake_train()
        picked = fewshot_examples(rows)
        self.assertEqual([r["sample_id"] for r in picked], [r["sample_id"] for r in fewshot_examples(list(reversed(rows)))])
        self.assertEqual([r["answerable"] for r in picked], [True, True, False])
        self.assertTrue(all(r in rows for r in picked))
        # shortest half of each pool: answerable ids 1..19 minus multiples of 4 (15 rows -> 7 shortest)
        self.assertTrue(all(int(r["sample_id"][1:]) <= 10 for r in picked[:2]))

    def test_message_shape_both_families(self):
        rows = fake_train()
        picked, real = fewshot_examples(rows), rows[1]
        for family in ("qwen3.5", "llama"):
            messages = fewshot_messages(picked, real, family)
            self.assertEqual([m["role"] for m in messages], ["user", "assistant"] * 3 + ["user"])
            self.assertEqual(messages[1]["content"], picked[0]["target"])
            self.assertIsInstance(messages[1]["content"], str)
            self.assertEqual(messages[-1], chat_messages(real["system"], real["user"], family)[0])
            self.assertEqual(messages[0], chat_messages(picked[0]["system"], picked[0]["user"], family)[0])

    def test_cli_accepts_fewshot(self):
        calls = []
        argv = ["run.py", "generate", "--model", "fewshot", "--data-dir", "d", "--out", "o"]
        with mock.patch.object(sys, "argv", argv), mock.patch.dict(sys.modules, {"methods.generate": mock.Mock(generate=lambda *a: calls.append(a))}):
            run.main()
        self.assertEqual(calls[0][0], "fewshot")


class TestPackageTests(unittest.TestCase):
    def test_load_uses_given_pin(self):
        import json, tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            row = {"id": "t1", "question": "q", "context": [{"chunk_id": "c1", "text": "x"}], "answer": "a"}
            meta = {"id": "t1", "split": "test", "answerable": True, "gold_evidence_ids": ["c1"]}
            files = {}
            for name, item in (("test.jsonl", row), ("test.metadata.jsonl", meta)):
                data = (json.dumps(item) + "\n").encode()
                (root / name).write_bytes(data)
                files[name] = sha(data)
            (root / "manifest.json").write_text(json.dumps({"split_counts": {"test.jsonl": 1}, "files": files}))
            pin = sha((root / "manifest.json").read_bytes())
            self.assertEqual(load(root, pin)["test.jsonl"][0]["sample_id"], "t1")
            with self.assertRaises(ValueError):
                load(root)  # default pin is the validation package


if __name__ == "__main__":
    unittest.main()
