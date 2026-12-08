import unittest
from rq2.eval.scores import aggregate_judge, score

class ScoreTests(unittest.TestCase):
    def test_fake_records(self):
        gold = [{"id": "example-001", "answerable": True, "evidence_ids": ["fake-a"]},
                {"id": "example-002", "answerable": False, "evidence_ids": []}]
        predictions = [{"id": "example-001", "model": "base", "cited_ids": ["fake-a"], "refused": False},
                       {"id": "example-002", "model": "base", "cited_ids": [], "refused": True}]
        self.assertEqual(score(predictions, gold)["base"],
                         {"citation_accuracy": 1.0, "refusal_accuracy": 1.0})
        predictions[0]["cited_ids"].append("fake-wrong")
        self.assertEqual(score(predictions, gold)["base"]["citation_accuracy"], 0.0)
        self.assertEqual(aggregate_judge([{"id": "example-001", "model": "base", "criterion": "fake", "score": 2}]),
                         {("base", "fake"): 2.0})
