"""Migrate an approved RQ2 package without changing any model input."""
import argparse
import hashlib
import json
import re
from pathlib import Path

PINNED = {
    "train.jsonl": "277a16726dc1f6679291a636979da20bbb51482dc7d42ccc75c62b8cab5f963f",
    "train-typo-candidates.jsonl": "ab980d67022c424fc6df3e4eae777c250cae7258790090659f7f2a3d0189c1a7",
    "validation.jsonl": "774f8f519b9ae83a56eac40b34d84260629a3df83d45dcdbce6c86c0bbc4d543",
}
PROMPT_SHA256 = "a46a8c2c0417a7eaeb678aea192b48902a95000119e47bda0fb159da843af37d"
START = "Nguồn:\n"
QUESTION = "\n\nCâu hỏi:\n"
SOURCE = re.compile(r"(?m)^\[S([1-9][0-9]*)\]\n")

def sha(data):
    return hashlib.sha256(data).hexdigest()

def render_user(row):
    context = "\n\n".join(f"[S{i}]\n{c['text']}" for i, c in enumerate(row["context"], 1))
    return START + context + QUESTION + row["question"]

def messages(row, system_prompt, training=False):
    turns = [{"role": "system", "content": system_prompt},
             {"role": "user", "content": render_user(row)}]
    if training:
        turns.append({"role": "assistant", "content": row["answer"]})
    return turns

def split_row(old):
    raw = old["user"]
    if not raw.startswith(START):
        raise ValueError("Bad context heading: " + old["sample_id"])
    body, sep, question = raw[len(START):].rpartition(QUESTION)
    if not sep or not question.strip():
        raise ValueError("Missing question: " + old["sample_id"])
    marks = list(SOURCE.finditer(body))
    ids = old["supplied_chunk_ids"]
    if not marks or marks[0].start() or [int(m[1]) for m in marks] != list(range(1, len(ids)+1)):
        raise ValueError("Source numbering mismatch: " + old["sample_id"])
    context = []
    for i, (match, cid) in enumerate(zip(marks, ids)):
        if i + 1 < len(marks):
            end = marks[i+1].start()
            if body[end-2:end] != "\n\n":
                raise ValueError("Bad source separator: " + old["sample_id"])
            end -= 2
        else:
            end = len(body)
        context.append({"chunk_id": cid, "text": body[match.end():end]})
    row = {"id": old["sample_id"], "question": question, "context": context, "answer": old["target"]}
    meta = {k: v for k, v in old.items() if k not in {"system", "user", "target", "supplied_chunk_ids", "sample_id"}}
    meta["id"] = row["id"]
    if render_user(row) != raw or [c["chunk_id"] for c in context] != ids:
        raise ValueError("Input changed: " + row["id"])
    return row, meta

def migrate(root, out=None):
    batches = {}
    systems = set()
    for name, expected in PINNED.items():
        content = (root / name).read_bytes()
        if sha(content) != expected:
            raise ValueError("Not pinned: " + name)
        old = [json.loads(line) for line in content.splitlines() if line.strip()]
        systems.update(r["system"] for r in old)
        batches[name] = [split_row(r) for r in old]
    if len(systems) != 1 or sha(next(iter(systems)).encode()) != PROMPT_SHA256:
        raise ValueError("Expected the unchanged pinned system prompt")
    system_prompt = next(iter(systems))
    counts = {n: len(rows) for n, rows in batches.items()}
    if out is not None:
        out.mkdir(parents=True, exist_ok=False)
        data = out / "data"
        data.mkdir()
        (out / "prompt_config.json").write_text(json.dumps({"system_prompt": system_prompt}, ensure_ascii=False) + "\n", encoding="utf-8")
        for filename, pairs in batches.items():
            for path, rows in ((data / filename, (r for r, _ in pairs)),
                               (data / (filename[:-6] + ".metadata.jsonl"), (m for _, m in pairs))):
                path.write_text("".join(json.dumps(v, ensure_ascii=False) + "\n" for v in rows), encoding="utf-8")
        manifest = {"schema": "rq2-clean-v1", "split_counts": counts, "source_sha256": PINNED,
                    "system_prompt_sha256": PROMPT_SHA256, "model_messages_unchanged": True,
                    "files": {str(p.relative_to(out)): sha(p.read_bytes()) for p in sorted(out.rglob("*")) if p.is_file()}}
        (out / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    return counts

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("pinned_package", type=Path)
    parser.add_argument("--private-out", type=Path)
    args = parser.parse_args()
    print(json.dumps(migrate(args.pinned_package, args.private_out)))

def load_clean_rows(root):
    manifest = json.loads((root / "manifest.json").read_bytes())
    if manifest.get("schema") != "rq2-clean-v1" or manifest.get("source_sha256") != PINNED:
        raise ValueError("Unexpected clean schema provenance")
    def load(rel):
        content = (root / rel).read_bytes()
        if sha(content) != manifest["files"][rel]:
            raise ValueError("Clean schema checksum mismatch: " + rel)
        return content
    system = json.loads(load("prompt_config.json"))["system_prompt"]
    if sha(system.encode()) != PROMPT_SHA256:
        raise ValueError("System prompt changed")
    result = {}
    for name in PINNED:
        examples = [json.loads(line) for line in load("data/" + name).splitlines() if line.strip()]
        meta = [json.loads(line) for line in load("data/" + name[:-6] + ".metadata.jsonl").splitlines() if line.strip()]
        ids = [r["id"] for r in examples]
        if len(ids) != len(set(ids)) or ids != [m["id"] for m in meta] or len(ids) != manifest["split_counts"][name]:
            raise ValueError("Clean schema metadata/ID alignment failed")
        rows = []
        for r, m in zip(examples, meta):
            if set(r) != {"id", "question", "context", "answer"}:
                raise ValueError("Unexpected data fields: " + r["id"])
            old = {k: v for k, v in m.items() if k != "id"}
            old.update(sample_id=r["id"], system=system, user=render_user(r), target=r["answer"],
                       supplied_chunk_ids=[chunk["chunk_id"] for chunk in r["context"]])
            rows.append(old)
        result[name] = rows
    return result
