"""Merge six RQ2 score sheets and summarize agreement on H01–H50."""
import argparse
import csv
from collections import Counter
from itertools import combinations
from pathlib import Path

ROOT = Path(__file__).resolve().parent
REVIEWERS = ("nhan", "an", "huy", "lan", "anh-thu", "dung")
IDS = tuple(f"H{i:02}" for i in range(1, 51))
FIELDS = ("do_dung", "lien_quan", "du_y", "ro_rang")
VI = ("Độ đúng so với đáp án", "Liên quan", "Đủ ý", "Rõ ràng")
EN = ("factual_accuracy", "relevance", "completeness", "clarity")


def read_scores(path):
    scores = {}
    with path.open(encoding="utf-8-sig", newline="") as f:
        rows = csv.DictReader(f)
        id_field, score_fields = ("ID", VI) if "ID" in rows.fieldnames else ("id", EN)
        for row in rows:
            case = row[id_field]
            points = tuple(row[field] for field in score_fields)
            if case in scores or any(p not in {"0", "1", "2"} for p in points):
                raise ValueError(f"{path.name}: ID trùng hoặc điểm không hợp lệ tại {case}")
            scores[case] = tuple(map(int, points))
    if set(scores) != set(IDS):
        raise ValueError(f"{path.name}: cần đúng H01–H50")
    return scores


def merge(votes):
    ranked = Counter(votes).most_common(2)
    if len(ranked) == 2 and ranked[0][1] == ranked[1][1]:
        return 1
    return ranked[0][0]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, help="CSV phiếu gộp; bỏ qua nếu chỉ xem EDA")
    args = parser.parse_args()
    sheets = [read_scores(ROOT / f"phieu-rq2-{r}.csv") for r in REVIEWERS]
    votes = {case: list(zip(*(s[case] for s in sheets))) for case in IDS}

    if args.out:
        with args.out.open("x", encoding="utf-8", newline="") as f:
            writer = csv.writer(f, lineterminator="\n")
            writer.writerow(("ID", *FIELDS))
            writer.writerows((case, *map(merge, votes[case])) for case in IDS)

    print("metric,same,one_apart,two_apart,pairs,unanimous,cases,votes_0,votes_1,votes_2")
    total = [0] * 9
    for j, field in enumerate(FIELDS):
        group = [votes[case][j] for case in IDS]
        diffs = Counter(abs(a - b) for row in group for a, b in combinations(row, 2))
        counts = Counter(point for row in group for point in row)
        stats = [diffs[0], diffs[1], diffs[2], sum(diffs.values()),
                 sum(len(set(row)) == 1 for row in group), len(group),
                 counts[0], counts[1], counts[2]]
        print(field, *stats, sep=",")
        total = [a + b for a, b in zip(total, stats)]
    print("all", *total, sep=",")


if __name__ == "__main__":
    main()
