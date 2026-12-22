"""Fleiss' kappa for three raters: python3 fleiss_kappa.py labels.csv"""
import csv
import sys


def fleiss_kappa(rows):
    n = len(rows[0])
    labels = sorted({v for row in rows for v in row})
    counts = [[row.count(label) for label in labels] for row in rows]
    observed = sum((sum(c * c for c in row) - n) / (n * (n - 1)) for row in counts) / len(rows)
    expected = sum((sum(col) / (len(rows) * n)) ** 2 for col in zip(*counts))
    return None if expected == 1 else (observed - expected) / (1 - expected)


if __name__ == "__main__":
    assert fleiss_kappa([["1"] * 3, ["0"] * 3]) == 1
    assert abs(fleiss_kappa([["1", "1", "0"], ["0", "0", "1"]]) + 1 / 3) < 1e-9
    with open(sys.argv[1], encoding="utf-8-sig", newline="") as f:
        rows = [[(r[f"rater_{i}"] or "").strip() for i in (1, 2, 3)] for r in csv.DictReader(f)]
    shared = [r for r in rows if all(r)]
    if not shared:
        sys.exit("No passage has labels from all three raters")
    bad = {v for r in shared for v in r} - {"0", "1"}
    if bad:
        sys.exit(f"Labels must be 0 or 1, found: {sorted(bad)}")
    kappa = fleiss_kappa(shared)
    print(f"pairs={len(shared)} skipped={len(rows) - len(shared)} kappa=" + ("undefined (one label only)" if kappa is None else f"{kappa:.3f}"))
