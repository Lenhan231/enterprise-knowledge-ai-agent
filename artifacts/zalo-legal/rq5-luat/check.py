"""Kiem tra 100 file trong files/ khop sha256 trong documents.csv."""
import csv, hashlib, os
here = os.path.dirname(os.path.abspath(__file__))
rows = list(csv.DictReader(open(os.path.join(here, "documents.csv"), encoding="utf-8")))
assert len(rows) == 100, len(rows)
assert len({r["sha256"] for r in rows}) == 100, "trung sha256"
for r in rows:
    p = os.path.join(here, "files", r["file_name"])
    assert hashlib.sha256(open(p, "rb").read()).hexdigest() == r["sha256"], r["file_name"]
assert sorted(os.listdir(os.path.join(here, "files"))) == sorted(r["file_name"] for r in rows)
print("OK: 100 file khop documents.csv")
