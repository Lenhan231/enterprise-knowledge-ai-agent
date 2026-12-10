"""RQ1 predictions + RQ2 validation -> rq3-context.jsonl (top-5 chunk ids per answerable question) + manifest."""
import argparse
import json
from pathlib import Path

import config

data = config.rq2("tools/data")  # sha(), read(path, digest): checksum-verified JSONL


def jsonl(rows):
    return "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows).encode()


def build(predictions, validation_dir):
    """-> (context rows, ids in validation order that are answerable, id -> gold chunk ids)."""
    meta = data.read(validation_dir / "validation.metadata.jsonl", config.METADATA_SHA256)
    gold = {m["id"]: m["gold_evidence_ids"] for m in meta if m["answerable"]}
    top5 = {r["query_id"]: r["top5_chunk_ids"] for r in data.read(predictions, config.PREDICTIONS_SHA256)
            if r["method"] == config.METHOD}
    rows = []
    for qid in gold:
        if len(set(top5[qid])) != 5:
            raise ValueError("Need 5 distinct chunks: " + qid)
        rows.append({"query_id": qid, "split": "dev", "method": config.METHOD,
                     "top5": [{"rank": n, "chunk_id": c} for n, c in enumerate(top5[qid], 1)]})
    return rows, gold


def hit(top5_ids, gold_ids):
    found = len(set(gold_ids) & set(top5_ids))
    return "all" if found == len(gold_ids) else "part" if found else "none"


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python run.py context", description=__doc__)
    ap.add_argument("--predictions", type=Path, required=True, help="RQ1 predictions.jsonl")
    ap.add_argument("--validation-dir", type=Path, required=True, help="RQ2 clean package (validation*.jsonl)")
    ap.add_argument("--out", type=Path, required=True, help="output directory")
    a = ap.parse_args(argv)
    rows, gold = build(a.predictions, a.validation_dir)
    a.out.mkdir(parents=True, exist_ok=True)
    body = jsonl(rows)
    (a.out / "rq3-context.jsonl").write_bytes(body)
    hits = [hit([c["chunk_id"] for c in r["top5"]], gold[r["query_id"]]) for r in rows]
    manifest = {"method": config.METHOD, "rows": len(rows), "run": config.RQ1_RUN,
                "inputs": {"predictions.jsonl": config.PREDICTIONS_SHA256,
                           "validation.metadata.jsonl": config.METADATA_SHA256},
                "outputs": {"rq3-context.jsonl": data.sha(body)},
                "hit5": {k: hits.count(k) for k in ("all", "part", "none")}}
    (a.out / "rq3-context.manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(len(rows), "rows", manifest["hit5"], data.sha(body))
