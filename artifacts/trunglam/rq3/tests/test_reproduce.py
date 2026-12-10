"""Rebuild the published files and compare bytes. Inputs are not in the repo; each test skips without its variables:
RQ3_PREDICTIONS (RQ1 predictions.jsonl), RQ3_CORPUS (dataset v7 corpus.jsonl), RQ3_RQ2_DATA (RQ2 clean package),
RQ3_EVIDENCE (the public trunglam-rq3-evidence dataset)."""
import contextlib
import hashlib
import io
import os
import tempfile
import unittest
from pathlib import Path

import config
from evaluation import compare_rq2
from tools import build_context, build_gen_input, build_judge_cases, build_sheets


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def paths(*names):
    values = [os.environ.get(n) for n in names]
    if not all(v and Path(v).exists() for v in values):
        raise unittest.SkipTest("set " + ", ".join(names))
    return [Path(v) for v in values]


class ReproduceTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.out = Path(tmp.name)

    def run_tool(self, module, *argv):
        with contextlib.redirect_stdout(io.StringIO()):
            module.main([str(a) for a in argv])

    def test_context(self):
        predictions, data = paths("RQ3_PREDICTIONS", "RQ3_RQ2_DATA")
        self.run_tool(build_context, "--predictions", predictions, "--validation-dir", data, "--out", self.out)
        self.assertEqual(sha(self.out / "rq3-context.jsonl"), config.CONTEXT_SHA256)

    def test_gen_input(self):
        corpus, data, evidence = paths("RQ3_CORPUS", "RQ3_RQ2_DATA", "RQ3_EVIDENCE")
        self.run_tool(build_gen_input, "--context", evidence / "context/rq3-context.jsonl", "--corpus", corpus,
                      "--validation-dir", data, "--out", self.out)
        for name, digest in (("test.jsonl", "5ef310765bf306dca0259b0139a45b1d2af0befa7e5d424cf09cd061e47fdf49"),
                             ("test.metadata.jsonl", "8d0f8690fa2f3e8c9d9b5e3484ce8f96a7ed2b64155b04b4cae30799304b389a"),
                             ("manifest.json", "17bfb68193b5841b963ccba0de9e45d12dfa1b95cc95a2711205af31cb177705")):
            self.assertEqual(sha(self.out / name), digest, name)

    def test_judge_cases(self):
        data, evidence = paths("RQ3_RQ2_DATA", "RQ3_EVIDENCE")
        self.run_tool(build_judge_cases, "--answers", evidence / "answers", "--validation-dir", data, "--out", self.out)
        for name in config.JUDGE_SETS:
            self.assertEqual(sha(self.out / name / "judge_cases.json"), sha(evidence / "judge" / name / "judge_cases.json"), name)

    def test_sheet_keys(self):
        data, evidence = paths("RQ3_RQ2_DATA", "RQ3_EVIDENCE")
        judge, answers = evidence / "judge", sorted((evidence / "answers").glob("rq3-*.jsonl"))
        self.run_tool(build_sheets, "--judges", judge / "rq3-qwen", judge / "rq3-llama",
                      "--cases", judge / "rq3-qwen/judge_cases.json", judge / "rq3-llama/judge_cases.json",
                      "--answers", *answers, "--out", self.out / "rq3")
        self.run_tool(build_sheets, "--judges", judge / "rq2-ft44", "--cases", judge / "rq2-ft44/judge_cases.json",
                      "--metadata", data / "validation.metadata.jsonl", "--prefix", "V", "--out", self.out / "ft44")
        for run, name in (("rq3", "rq3"), ("ft44", "rq2-ft44")):
            self.assertEqual(sha(self.out / run / "key-PRIVATE.tsv"), sha(evidence / "human" / f"{name}-key.tsv"), name)
            self.assertEqual(sha(self.out / run / "routed.json"), sha(judge / f"{name}-routed.json"), name)

    def test_compare(self):
        data, evidence = paths("RQ3_RQ2_DATA", "RQ3_EVIDENCE")
        self.run_tool(compare_rq2, "--scores", evidence / "scores", "--context", evidence / "context/rq3-context.jsonl",
                      "--validation-dir", data, "--out", self.out)
        for name in ("rq3-vs-rq2.txt", "rq3-vs-rq2-seed44.txt"):
            self.assertEqual(sha(self.out / name), sha(evidence / "scores" / name), name)


if __name__ == "__main__":
    unittest.main()
