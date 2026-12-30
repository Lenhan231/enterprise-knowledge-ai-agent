"""Kiem tra file trong files/ khop sha256 trong documents.csv.

Repo chi de link, khong chua file: tai bang lay_file.py truoc.
"""
import csv, hashlib, os
here = os.path.dirname(os.path.abspath(__file__))
rows = list(csv.DictReader(open(os.path.join(here, "documents.csv"), encoding="utf-8")))
assert len(rows) == 100, len(rows)
assert len({r["sha256"] for r in rows}) == 100, "trung sha256"
assert os.path.isdir(os.path.join(here, "files")), "chua co files/, chay lay_file.py truoc"
have = set(os.listdir(os.path.join(here, "files")))
assert have == {r["file_name"] for r in rows}, have ^ {r["file_name"] for r in rows}
for r in rows:
    p = os.path.join(here, "files", r["file_name"])
    assert hashlib.sha256(open(p, "rb").read()).hexdigest() == r["sha256"], r["file_name"]
print("OK: 100 file khop documents.csv")
