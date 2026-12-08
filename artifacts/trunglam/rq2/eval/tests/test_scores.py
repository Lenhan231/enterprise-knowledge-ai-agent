import unittest
from artifacts.trunglam.rq2.eval.scores import aggregate_judge, score
from artifacts.trunglam.rq2.runner.sft import EXPECTED_FILES, manifest_files_ok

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
