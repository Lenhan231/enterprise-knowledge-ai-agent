import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

from evaluation import tiered
from evaluation.judge_validation import judge_pilot as jp  # noqa: F401  (imports judge_eval50 via sys.path)

TOP = {c: 2 for c in tiered.CRITERIA}


def line(cid, scores):
    row = {"id": cid, "model": "m", "valid": scores is not None, "raw": "x",
           **{c: (scores[c] if scores else None) for c in tiered.CRITERIA}}
    return json.dumps(row)


def write_judges(d, gemma, ministral, llama):
    for key, data in (("gemma", gemma), ("ministral", ministral), ("llama", llama)):
        (Path(d) / tiered.MODEL_FILES[key]).write_text("\n".join(line(i, s) for i, s in data.items()) + "\n")


class PilotTests(unittest.TestCase):
    def test_parser_reuse_and_row(self):
        raw = '```json\n{"factual_accuracy":2,"relevance":1,"completeness":0,"clarity":2}\n```'
        row = jp.result_row("a", "m", raw)
        self.assertEqual((row["valid"], row["relevance"], row["completeness"]), (True, 1, 0))
        bad = jp.result_row("b", "m", '{"factual_accuracy":2,"extra":1}')
        self.assertEqual((bad["valid"], bad["factual_accuracy"], bad["raw"]), (False, None, '{"factual_accuracy":2,"extra":1}'))
        self.assertEqual(set(jp.JUDGES), {"gemma", "ministral", "llama"})
        self.assertEqual(json.loads(jp.request_text({"id": "a", "q": "Q", "gold": "G", "cand": "C"})),
                         {"question": "Q", "reference": "G", "candidate": "C"})

    def test_route_from_files(self):
        weak = TOP | {"factual_accuracy": 0}
        with tempfile.TemporaryDirectory() as d:
            write_judges(d, {"a": TOP, "b": weak, "c": None}, {"b": weak, "c": TOP}, {"b": TOP | {"factual_accuracy": 1}, "c": TOP})
            routed = tiered.route_from_files(d, rate=1.0, seed=1)
        self.assertEqual(routed["a"]["calls"], 1)
        self.assertTrue(routed["a"]["referred"])  # sampled at rate 1.0
        self.assertEqual((routed["b"]["stage"], routed["b"]["scores"]["factual_accuracy"], routed["b"]["referred"]), ("tiered", 0, False))
        self.assertTrue(routed["c"]["gemma_invalid"])
        self.assertEqual(routed["c"]["scores"], TOP)

    def test_cli_agreement(self):
        weak = TOP | {"factual_accuracy": 0}
        with tempfile.TemporaryDirectory() as d:
            write_judges(d, {"a": TOP, "b": weak}, {"b": weak}, {"b": weak})
            tsv = Path(d) / "h.tsv"
            tsv.write_text("case_id\tfactual_accuracy\trelevance\tcompleteness\tclarity\n"
                           "a\t2\t2\t2\t2\nb\t0\t2\tHUMAN-DECIDE\t1\n")
            buf = io.StringIO()
            with redirect_stdout(buf):
                result = tiered.main(["--judges", d, "--human", str(tsv)])
        self.assertEqual(result["gemma_alone"]["completeness"], {"agree": 1, "of": 1})
        self.assertEqual(result["gemma_alone"]["clarity"], {"agree": 1, "of": 2})
        self.assertEqual(result["tiered_final"]["factual_accuracy"], {"agree": 2, "of": 2})
        self.assertEqual(result["report"]["human_zero"], 1)
        self.assertIn("pilot_report", buf.getvalue())
