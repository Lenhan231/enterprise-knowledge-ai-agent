"""Build and load the clean RQ2 package: id, question, context, answer. The prompt lives in config.py, not in the data."""
import argparse
import csv
import hashlib
import json
import re
from pathlib import Path

from config import EDITS_SHA256, MANIFEST_SHA256, SCHEMA, SOURCE_SHA256, SUFFIX, SYSTEM_PROMPT



def sha(data):
    return hashlib.sha256(data).hexdigest()


def read(path, digest):
    data = path.read_bytes()
    if sha(data) != digest:
        raise ValueError("SHA-256 mismatch: " + path.name)
    return [json.loads(line) for line in data.decode().split("\n") if line.strip()]


def render_user(row):
    context = "\n\n".join(f"[S{i}]\n{c['text']}" for i, c in enumerate(row["context"], 1))
    return "Nguồn:\n" + context + "\n\nCâu hỏi:\n" + row["question"]


def split_row(old):
    """One row of the original package -> (data row, label row)."""
    body, question = old["user"].removeprefix("Nguồn:\n").rsplit("\n\nCâu hỏi:\n", 1)
    context = []
    for number, chunk_id in enumerate(old["supplied_chunk_ids"], 1):
        body = body.removeprefix(f"[S{number}]\n")
        text, _, body = body.partition(f"\n\n[S{number + 1}]\n")
        body = f"[S{number + 1}]\n" + body
        context.append({"chunk_id": chunk_id, "text": text})
    row = {"id": old["sample_id"], "question": question.removesuffix(SUFFIX),
           "context": context, "answer": old["target"]}
    if render_user(row) + SUFFIX != old["user"]:
        raise ValueError("Input changed: " + row["id"])
    return row, {key: old[key] for key in ("split", "answerable", "gold_evidence_ids")} | {"id": row["id"]}


def read_edits(path, digest):
    """Private TSV (id, question, answer, drop); an empty cell keeps the original, drop=1 removes the row. Pinned by hash, never committed."""
    data = path.read_bytes()
    if sha(data) != digest:
        raise ValueError("SHA-256 mismatch: " + path.name)
    return {r["id"]: r for r in csv.DictReader(data.decode().splitlines(), delimiter="\t")}


def apply_edits(row, edit):
    """New question or answer text; a new answer keeps the original trailing [S#] markers."""
    if edit["question"]:
        row["question"] = edit["question"]
    if edit["answer"]:
        markers = re.search(r"(?:\s*\[S\d+\])+\s*$", row["answer"])
        row["answer"] = edit["answer"] + (markers.group(0).rstrip() if markers else "")


def build(source, out, edits=None):
    """edits: optional (path, sha256) of the private edit TSV; every id in it must exist in the source."""
    out.mkdir(parents=True, exist_ok=False)
    files, counts = {}, {}
    todo = read_edits(*edits) if edits else {}
    for name, digest in SOURCE_SHA256.items():
        pairs = [split_row(old) for old in read(source / name, digest)]
        kept = []
        for row, label in pairs:
            edit = todo.pop(row["id"], None)
            if edit and edit.get("drop") == "1":
                continue
            if edit:
                apply_edits(row, edit)
            kept.append((row, label))
        pairs = kept
        counts[name] = len(pairs)
        for filename, rows in ((name, [r for r, _ in pairs]),
                               (name.replace(".jsonl", ".metadata.jsonl"), [m for _, m in pairs])):
            data = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows).encode()
            (out / filename).write_bytes(data)
            files[filename] = sha(data)
    if todo:
        raise ValueError("Edit ids not in source: " + ", ".join(todo))
    manifest = {"schema": SCHEMA, "split_counts": counts, "files": files}
    if edits:
        manifest["edits_sha256"] = edits[1]
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return sha((out / "manifest.json").read_bytes())


def load(root, pin=MANIFEST_SHA256):
    if sha((root / "manifest.json").read_bytes()) != pin:
        raise ValueError("Not the pinned clean package")
    manifest = json.loads((root / "manifest.json").read_bytes())
    result = {}
    for name, count in manifest["split_counts"].items():
        meta_name = name.replace(".jsonl", ".metadata.jsonl")
        rows = read(root / name, manifest["files"][name])
        labels = read(root / meta_name, manifest["files"][meta_name])
        if len(rows) != count or [r["id"] for r in rows] != [m["id"] for m in labels]:
            raise ValueError("ID or count mismatch: " + name)
        result[name] = [{**label, "sample_id": row["id"], "system": SYSTEM_PROMPT, "user": render_user(row),
                         "target": row["answer"], "supplied_chunk_ids": [c["chunk_id"] for c in row["context"]]}
                        for row, label in zip(rows, labels)]
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("source_package", type=Path)
    parser.add_argument("out", type=Path)
    parser.add_argument("--edits", type=Path, help="private edit TSV")
    parser.add_argument("--edits-sha256", default=EDITS_SHA256)
    args = parser.parse_args()
    print(build(args.source_package, args.out, (args.edits, args.edits_sha256) if args.edits else None))
