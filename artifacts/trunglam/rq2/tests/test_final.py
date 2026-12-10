import tempfile
import unittest
from pathlib import Path

import config
from evaluation import final_scores as fs

C = fs.CRITERIA
REFUSE = config.INSUFFICIENT_ANSWER


def row(**kw):
    return {c: kw.get(c, 2) for c in C}


class FinalScoresTest(unittest.TestCase):
    def setUp(self):
        self.routed = {"a:s1": {"scores": row(clarity="human")}, "a:s2": {"scores": row()}, "a:s3": {"scores": row()}}
        self.gemma = {i: row(clarity=1) for i in self.routed}
        self.cases = {"a:s1": {"cand": "ok"}, "a:s2": {"cand": REFUSE}, "a:s3": {"cand": REFUSE}}
        self.meta = {"s1": {"answerable": True}, "s2": {"answerable": True}, "s3": {"answerable": False}}

    def test_gemma_fallback_and_wrong_refusal(self):
        out = fs.final_scores(self.routed, self.cases, self.gemma, self.meta)
        self.assertEqual(out["a:s1"]["clarity"], 1)
        self.assertEqual((out["a:s2"]["factual_accuracy"], out["a:s2"]["completeness"], out["a:s2"]["clarity"]), (0, 0, 2))
        self.assertEqual(out["a:s3"], row())

    def test_human_override(self):
        out = fs.final_scores(self.routed, self.cases, self.gemma, self.meta, {"a:s1": row(relevance=0)})
        self.assertEqual(out["a:s1"], row(relevance=0))

    def test_merge_sheets_median(self):
        with tempfile.TemporaryDirectory() as d:
            def tsv(name, lines):
                p = Path(d) / name
                p.write_text("\n".join("\t".join(x) for x in lines) + "\n", encoding="utf-8")
                return p
            head = ["reviewer", "case_id", *C, "note"]
            sheets = [tsv(f"{r}.tsv", [head, [r, "T01", str(v), "2", "2", "2", ""]]) for r, v in zip("xyz", (0, 2, 1))]
            key = tsv("key.tsv", [["code", "case_id"], ["T01", "a:s1"]])
            self.assertEqual(fs.merge_sheets(sheets, key)["a:s1"]["factual_accuracy"], 1)
            bad = tsv("bad.tsv", [head, ["w", "T02", "1", "1", "1", "1", ""]])
            with self.assertRaises(ValueError):
                fs.merge_sheets([*sheets[:2], bad], key)


if __name__ == "__main__":
    unittest.main()
