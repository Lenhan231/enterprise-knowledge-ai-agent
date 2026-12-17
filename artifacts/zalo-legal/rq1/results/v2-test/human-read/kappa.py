"""Cohen's kappa between the two readers in phieu-doc.csv (rows where both filled a group)."""
import csv
from collections import Counter
from pathlib import Path
rows = [r for r in csv.DictReader(open(Path(__file__).with_name("phieu-doc.csv"), encoding="utf-8"))
        if r["nguoi_doc_1_nhom"].strip() and r["nguoi_doc_2_nhom"].strip()]
a = [r["nguoi_doc_1_nhom"].strip().upper() for r in rows]; b = [r["nguoi_doc_2_nhom"].strip().upper() for r in rows]
n = len(a); assert n, "chưa có câu nào cả hai người cùng điền"
po = sum(x == y for x, y in zip(a, b)) / n
ca, cb = Counter(a), Counter(b); pe = sum(ca[k] * cb[k] for k in set(a) | set(b)) / n**2
print(f"{n} câu, đồng ý {po:.3f}, kappa {(po - pe) / (1 - pe) if pe < 1 else 1.0:.3f}")
