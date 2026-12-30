"""Kiem tra file trong files/ khop sha256 trong documents.csv.

Repo chi giu 66 file; 34 tai lieu pho bien phap luat chi de link, tai bang lay_file.py.
"""
import csv, hashlib, os
here = os.path.dirname(os.path.abspath(__file__))
rows = list(csv.DictReader(open(os.path.join(here, "documents.csv"), encoding="utf-8")))
assert len(rows) == 100, len(rows)
assert len({r["sha256"] for r in rows}) == 100, "trung sha256"
have = set(os.listdir(os.path.join(here, "files")))
assert have <= {r["file_name"] for r in rows}, have - {r["file_name"] for r in rows}
for r in rows:
    if r["file_name"] in have:
        p = os.path.join(here, "files", r["file_name"])
        assert hashlib.sha256(open(p, "rb").read()).hexdigest() == r["sha256"], r["file_name"]
    else:
        assert r["license"].startswith("Tài liệu phổ biến"), ("thieu file", r["file_name"])
print(f"OK: {len(have)} file khop documents.csv" + ("" if len(have) == 100 else f"; {100 - len(have)} file chi de link, chay lay_file.py"))
