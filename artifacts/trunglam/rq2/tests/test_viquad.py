import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import mock

import run
from config import INSUFFICIENT_ANSWER, VIQUAD_N_ANSWERABLE, VIQUAD_N_UNANSWERABLE
from evaluation.viquad_score import best_scores, compare, normalize, per_question, summary
from methods.common import chat_messages
from tools.viquad import load_rows, sample_ids, to_rows


def frame(n_ans=400, n_unans=80):
    rows = [{"id": f"a{i:04d}", "title": "T", "context": "c", "question": "q", "is_impossible": False,
             "answers": {"text": ["x"], "answer_start": [0]}} for i in range(n_ans)]
    return rows + [{"id": f"u{i:04d}", "title": "T", "context": "c", "question": "q", "is_impossible": True,
                    "answers": {"text": [], "answer_start": []}} for i in range(n_unans)]


class SamplingTests(unittest.TestCase):
    def test_deterministic_and_counts(self):
        rows = frame()
        ids = sample_ids(rows)
        self.assertEqual(ids, sample_ids(list(reversed(rows))))
        self.assertEqual(ids, sorted(ids))
        self.assertEqual(sum(i.startswith("a") for i in ids), VIQUAD_N_ANSWERABLE)
        self.assertEqual(sum(i.startswith("u") for i in ids), VIQUAD_N_UNANSWERABLE)

    def test_to_rows_renders_through_prompt_builder(self):
        rows = frame(2, 1)
        rows[0].update(title="Hà Nội", context="Hà Nội là thủ đô.", question="Thủ đô là gì?", answers={"text": ["Hà Nội", "thủ đô"], "answer_start": [0, 1]})
        built = to_rows(rows, ["a0000", "u0000"])
        self.assertEqual(built[0]["answer"], "Hà Nội")
        self.assertEqual(built[0]["gold_texts"], ["Hà Nội", "thủ đô"])
        self.assertEqual(built[1]["answer"], INSUFFICIENT_ANSWER)
        self.assertFalse(built[1]["answerable"])
        self.assertEqual(built[0]["context"][0]["chunk_id"], "viquad-a0000")
        with TemporaryDirectory() as tmp:
            import json
            path = Path(tmp) / "r.jsonl"
            path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in built), encoding="utf-8")
            gen = load_rows(path)
        prompt = chat_messages(gen[0]["system"], gen[0]["user"], "llama")[0]["content"]
        self.assertIn("Nguồn:\n[S1]\nTài liệu: Hà Nội\nMã tài liệu: không rõ\nĐoạn: 0\nĐộ tương đồng: ", prompt)
        self.assertIn("Nội dung: Hà Nội là thủ đô.\n\nCâu hỏi:\nThủ đô là gì?", prompt)
        self.assertEqual(gen[0]["supplied_chunk_ids"], ["viquad-a0000"])

    def test_missing_id_fails(self):
        with self.assertRaises(ValueError):
            to_rows(frame(2, 1), ["nope"])


class ScoreTests(unittest.TestCase):
    def test_normalization_keeps_diacritics(self):
        self.assertEqual(normalize("  Việt   Nam, “Đà-Nẵng”! "), "việt nam đà nẵng")
        self.assertEqual(normalize("Vie\u0302\u0323t"), normalize("Việt"))
        self.assertNotEqual(normalize("ma"), normalize("má"))

    def test_em_f1_recall(self):
        self.assertEqual(best_scores("Hà Nội.", ["hà nội"]), (1.0, 1.0, 1.0))
        em, f1, rec = best_scores("thành phố Hà Nội", ["Hà Nội", "Huế"])
        self.assertEqual((em, rec), (0.0, 1.0))
        self.assertAlmostEqual(f1, 2 * 2 / (4 + 2))
        em, f1, rec = best_scores("Hà Nội là thủ đô của nước Việt Nam", ["thủ đô Việt Nam"])
        self.assertEqual((em, rec), (0.0, 1.0))
        self.assertEqual(best_scores("Huế", ["Hà Nội"]), (0.0, 0.0, 0.0))

    def test_refusal_accounting(self):
        rows = [{"id": "a", "answerable": True, "gold_texts": ["Hà Nội"]},
                {"id": "b", "answerable": True, "gold_texts": ["Huế"]},
                {"id": "u", "answerable": False, "gold_texts": []}]
        def pred(i, ans, cited=()):
            return {"id": i, "answer": ans, "judge_answer": ans, "cited_ids": list(cited)}
        per = per_question([pred("a", "Hà Nội", ["viquad-a"]), pred("b", INSUFFICIENT_ANSWER), pred("u", INSUFFICIENT_ANSWER)], rows)
        s = summary(per)
        self.assertEqual((s["EM"], s["F1"], s["recall"]), (0.5, 0.5, 0.5))
        self.assertEqual((s["false_refusal_rate"], s["correct_refusal_rate"]), (0.5, 1.0))
        better = per_question([pred("a", "Hà Nội"), pred("b", "Huế"), pred("u", "Hà Nội")], rows)
        self.assertEqual(summary(better)["correct_refusal_rate"], 0.0)
        self.assertIn("false_refusal", compare(per, better))
        with self.assertRaises(ValueError):
            per_question([pred("a", "x")], rows)


class CliTests(unittest.TestCase):
    def test_generate_accepts_rows(self):
        calls = []
        argv = ["run.py", "generate", "--model", "base", "--rows", "r.jsonl", "--out", "o"]
        with mock.patch.object(sys, "argv", argv), mock.patch.dict(sys.modules, {"methods.generate": mock.Mock(generate=lambda *a: calls.append(a))}):
            run.main()
        self.assertEqual(calls[0][1], None)
        self.assertEqual(str(calls[0][5]), "r.jsonl")
        with mock.patch.object(sys, "argv", ["run.py", "generate", "--model", "base", "--out", "o"]), self.assertRaises(SystemExit):
            run.main()


if __name__ == "__main__":
    unittest.main()
