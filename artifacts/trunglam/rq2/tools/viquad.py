"""Public side check data: sample UIT-ViQuAD 2.0 validation and render it like production chunks.
CLI: python -m tools.viquad PARQUET OUT_DIR [--ids FILE]. Only ids are meant to be committed, never the rows."""
import argparse
import json
import random
from pathlib import Path

from config import INSUFFICIENT_ANSWER, SYSTEM_PROMPT, VIQUAD_N_ANSWERABLE, VIQUAD_N_UNANSWERABLE, VIQUAD_SEED
from tools.data import render_user

SIMILARITY = "12.0000"  # production prints a retrieval score; there is none here, so a fixed typical value is used


def sample_ids(rows):
    """rows: dicts with id and is_impossible. Answerable first, then unanswerable, same seeded rng; sorted result."""
    ordered = sorted(rows, key=lambda r: r["id"])
    rng = random.Random(VIQUAD_SEED)
    picked = []
    for impossible, count in ((False, VIQUAD_N_ANSWERABLE), (True, VIQUAD_N_UNANSWERABLE)):
        pool = [r["id"] for r in ordered if bool(r["is_impossible"]) is impossible]
        if len(pool) < count:
            raise ValueError(f"Not enough rows (impossible={impossible}): {len(pool)} < {count}")
        picked += rng.sample(pool, count)
    return sorted(picked)


def chunk_text(title, context):
    """Same header lines as _format_contexts in production rag_service.py (no page or section for this data)."""
    return (f"Tài liệu: {title}\nMã tài liệu: không rõ\nĐoạn: 0\nĐộ tương đồng: {SIMILARITY}\nNội dung: {context}")


def to_rows(rows, ids):
    by_id = {r["id"]: r for r in rows}
    missing = [i for i in ids if i not in by_id]
    if missing:
        raise ValueError("Ids not in source: " + ", ".join(missing[:5]))
    out = []
    for i in ids:
        r = by_id[i]
        gold = [] if r["is_impossible"] else [str(t) for t in r["answers"]["text"]]
        out.append({"id": i, "question": r["question"], "answerable": not r["is_impossible"],
                    "context": [{"chunk_id": f"viquad-{i}", "text": chunk_text(r["title"], r["context"])}],
                    "answer": gold[0] if gold else INSUFFICIENT_ANSWER, "gold_texts": gold})
    return out


def load_rows(path):
    """viquad-rows.jsonl -> generation rows, rendered by the same render_user and prompt as the clean package."""
    rows = [json.loads(line) for line in Path(path).read_text(encoding="utf-8").splitlines() if line.strip()]
    return [{"sample_id": r["id"], "system": SYSTEM_PROMPT, "user": render_user(r), "target": r["answer"],
             "answerable": r["answerable"], "gold_texts": r["gold_texts"],
             "supplied_chunk_ids": [c["chunk_id"] for c in r["context"]]} for r in rows]


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("parquet", type=Path)
    parser.add_argument("out_dir", type=Path)
    parser.add_argument("--ids", type=Path, help="reuse these ids instead of sampling")
    args = parser.parse_args(argv)
    import pandas as pd
    rows = pd.read_parquet(args.parquet).to_dict("records")
    for r in rows:  # numpy arrays inside the answers struct
        r["answers"] = {"text": list(r["answers"]["text"]), "answer_start": list(r["answers"]["answer_start"])}
    ids = args.ids.read_text(encoding="utf-8").split() if args.ids else sample_ids(rows)
    built = to_rows(rows, ids)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "viquad-ids.txt").write_text("\n".join(ids) + "\n", encoding="utf-8")
    with (args.out_dir / "viquad-rows.jsonl").open("w", encoding="utf-8") as stream:
        for r in built:
            stream.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(len(ids), "rows;", sum(r["answerable"] for r in built), "answerable")


if __name__ == "__main__":
    main()
