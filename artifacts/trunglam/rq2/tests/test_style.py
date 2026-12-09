import unittest

from config import INSUFFICIENT_ANSWER
from evaluation.style_metrics import measure


class StyleMetricsTest(unittest.TestCase):
    def test_copy_share_and_refusals_skipped(self):
        samples = {"a": {"context": [{"text": "Tài liệu: x\nNội dung: một hai ba bốn năm"}]},
                   "b": {"context": [{"text": "Nội dung: khác"}]}}
        result = measure({"a": "một hai ba bốn sáu [S1]", "b": INSUFFICIENT_ANSWER}, samples)
        self.assertEqual(result["n"], 1)
        self.assertEqual(result["mean_words"], 5)
        self.assertAlmostEqual(result["copy_4gram"], 0.5)
        self.assertEqual(result["six_words_or_fewer"], 1)


if __name__ == "__main__":
    unittest.main()
