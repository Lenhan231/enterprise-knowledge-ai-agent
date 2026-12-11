#!/usr/bin/env python3
"""Write the dev (or train) part of split.json in the same 4-file layout as the test set, for score.py.

  python artifacts/zalo-legal/eval/dev_data.py split.json /tmp/zalo-dev            # dev, 240 questions
  python artifacts/zalo-legal/eval/dev_data.py split.json /tmp/zalo-train --part train
Same pinned GreenNode revision and the same corpus text (title + text) as artifacts/trunglam/rq1/tools/zalo.py.
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "trunglam" / "rq1" / "tools"))
from zalo import REPO, REVISION, convert  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("split", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--part", choices=["dev", "train"], default="dev")
    args = ap.parse_args()
    from huggingface_hub import snapshot_download

    keep = set(json.loads(args.split.read_text(encoding="utf-8"))[args.part])
    src = Path(snapshot_download(REPO, repo_type="dataset", revision=REVISION,
                                 allow_patterns=["corpus.jsonl", "queries.jsonl", "qrels/train.jsonl"]))
    # convert() reads <dir>/qrels/test.jsonl: give it a folder whose "test" qrels are the chosen train-side questions.
    tmp = args.out / "_source"
    (tmp / "qrels").mkdir(parents=True, exist_ok=True)
    for name in ("corpus.jsonl", "queries.jsonl"):
        if not (tmp / name).exists():
            (tmp / name).symlink_to(src / name)
    rows = [l for l in (src / "qrels/train.jsonl").read_text(encoding="utf-8").splitlines() if l]
    (tmp / "qrels/test.jsonl").write_text("".join(l + "\n" for l in rows if json.loads(l)["query-id"] in keep), encoding="utf-8")
    convert(tmp, args.out)
    print(args.part, len(keep), "questions ->", args.out)


if __name__ == "__main__":
    main()
