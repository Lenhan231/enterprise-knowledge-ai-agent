import unittest
from artifacts.trunglam.rq2.eval.scores import aggregate_judge, score
from artifacts.trunglam.rq2.runner.generate import judge_text
from artifacts.trunglam.rq2.runner.sft import EXPECTED_FILES, chat_messages, manifest_files_ok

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

    def test_manifest_files(self):
        files = {**EXPECTED_FILES, "extra.txt": "fake-extra"}
        self.assertTrue(manifest_files_ok({"files": files}))
        files["train.jsonl"] = "wrong-hash"
        self.assertFalse(manifest_files_ok({"files": files}))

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
        from artifacts.trunglam.rq2.data.clean_schema import apply_edits
        row = {"question": "Cũ?", "answer": "Cũ. [S4] [S3]"}
        apply_edits(row, {"question": "", "answer": "Mới."})
        self.assertEqual(row, {"question": "Cũ?", "answer": "Mới. [S4] [S3]"})
        apply_edits(row, {"question": "Mới?", "answer": ""})
        self.assertEqual(row, {"question": "Mới?", "answer": "Mới. [S4] [S3]"})
