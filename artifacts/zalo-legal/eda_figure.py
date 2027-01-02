#!/usr/bin/env python3
"""Data exploration figures of the report: the Zalo Legal data (section IV.2) and the 100 enterprise documents (IV.9).

Every number is counted here: from the pinned GreenNode files, with the split of split.py (same seed, same rules), and
from rq5/documents.csv and rq5/questions.csv.
Needs matplotlib, huggingface_hub and tokenizers 0.23. Usage: python eda_figure.py zalo.png enterprise.png
"""
import csv
import json
import re
import statistics
import sys
import tempfile
from collections import Counter
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from huggingface_hub import hf_hub_download, snapshot_download
from matplotlib import font_manager
from tokenizers import Tokenizer

import split

DECREE = "100/2019/nđ-cp"
LIMIT = 510  # a model reads 512 tokens, two of them are special tokens
BIN, BINS = 51, 40  # bar width chosen so that one bar ends exactly at LIMIT
BLUE, PALE, ORANGE, INK, GREY, GRID = "#1D5FBF", "#8FB3E3", "#F27020", "#111826", "#566373", "#E3E7EC"


def count() -> dict:
    src = Path(snapshot_download(split.REPO, repo_type="dataset", revision=split.REVISION,
                                 allow_patterns=["corpus.jsonl", "queries.jsonl", "qrels/train.jsonl", "qrels/test.jsonl"]))
    rows = lambda name: [json.loads(line) for line in (src / name).open(encoding="utf-8") if line.strip()]
    gold = {"train": {}, "test": {}}
    for name, qrels in gold.items():
        for r in rows(f"qrels/{name}.jsonl"):
            if r["score"] > 0:
                qrels.setdefault(r["query-id"], set()).add(r["corpus-id"])
    with tempfile.TemporaryDirectory() as tmp:
        split.main(Path(tmp) / "split.json")
        sp = json.loads((Path(tmp) / "split.json").read_text(encoding="utf-8"))
    sets = {"Training": [gold["train"][q] for q in sp["train"]], "Development": [gold["train"][q] for q in sp["dev"]],
            "Test": list(gold["test"].values())}
    documents = lambda articles: {a.rsplit("+", 1)[0] for a in articles}
    tokenizer = Tokenizer.from_file(hf_hub_download("BAAI/bge-m3", "tokenizer.json",
                                                    revision="5617a9f61b028005a4858fdac845db406aefb181"))
    assert tokenizer.truncation is None  # count whole articles
    texts = [f"{r['title']}\n{r['text']}".strip() for r in rows("corpus.jsonl")]
    lengths = [len(e.ids) for i in range(0, len(texts), 4000)
               for e in tokenizer.encode_batch(texts[i:i + 4000], add_special_tokens=False)]
    return {"sets": {k: (len(v), sum(DECREE in documents(a) for a in v)) for k, v in sets.items()},
            "lengths": lengths,
            "per_article": Counter(a for articles in sets["Test"] for a in articles),
            "per_document": Counter(d for articles in sets["Test"] for d in documents(articles))}


def style() -> None:
    for font in Path("/mnt/c/Windows/Fonts").glob("calibri*.ttf"):  # the other report figures use Calibri
        font_manager.fontManager.addfont(font)
    plt.rcParams.update({"font.family": ["Calibri", "DejaVu Sans"], "font.size": 8.5, "axes.edgecolor": GREY,
                         "axes.spines.top": False, "axes.spines.right": False, "axes.linewidth": .7, "axes.axisbelow": True,
                         "axes.titlesize": 9.5, "axes.titleweight": "bold", "axes.titlelocation": "left", "axes.titlepad": 9,
                         "text.color": INK, "axes.labelcolor": INK, "xtick.color": INK, "ytick.color": INK,
                         "xtick.major.width": .7, "ytick.major.width": .7, "grid.color": GRID, "grid.linewidth": .7})


def draw(n: dict, path: Path) -> None:
    fig, ((a, b), (c, d)) = plt.subplots(2, 2, figsize=(6.25, 5.0), dpi=350, layout="constrained")
    fig.get_layout_engine().set(w_pad=.08, h_pad=.08, wspace=.05, hspace=.05)
    thousands = matplotlib.ticker.StrMethodFormatter("{x:,.0f}")

    names, totals, decree = list(n["sets"]), *([v[i] for v in n["sets"].values()] for i in (0, 1))
    a.bar(names, decree, .5, color=ORANGE, label="about Decree 100/2019")
    a.bar(names, [t - k for t, k in zip(totals, decree)], .5, bottom=decree, color=BLUE, label="about other documents")
    for i, (t, k) in enumerate(zip(totals, decree)):
        a.text(i, t + 40, f"{t:,}", ha="center", va="bottom")
        a.text(i + .29, max(k / 2, 95), f"{k / t:.1%}", va="center_baseline", fontweight="bold")
    a.set(title="(a) Questions in each set", ylabel="questions", ylim=(0, 2900), xlim=(-.45, 2.75))
    a.legend(*(x[::-1] for x in a.get_legend_handles_labels()), frameon=False, loc="upper right", handlelength=1, borderaxespad=0)

    edges = [i * BIN + .5 for i in range(BINS + 1)]
    _, _, bars = b.hist(n["lengths"], bins=edges, color=BLUE, edgecolor="white", linewidth=.4)
    for bar, edge in zip(bars, edges):
        bar.set_facecolor(PALE if edge > LIMIT else BLUE)
    longer, median = sum(x > LIMIT for x in n["lengths"]), int(statistics.median(n["lengths"]))
    b.axvline(LIMIT + .5, color=INK, linewidth=1, linestyle=(0, (4, 3)))
    white = {"facecolor": "white", "edgecolor": "none", "pad": 1}
    b.text(LIMIT + 40, .93, f"limit: {LIMIT} tokens", transform=b.get_xaxis_transform(), va="top", bbox=white)
    b.text(LIMIT + 40, .62, f"{longer:,} articles ({longer / len(n['lengths']):.1%})\nare longer", transform=b.get_xaxis_transform(),
           va="top", linespacing=1.2, bbox=white)
    b.text(.99, .2, f"{sum(x > edges[-1] for x in n['lengths'])} articles above\n{edges[-1]:,.0f} are not drawn",
           transform=b.transAxes, ha="right", color=GREY, linespacing=1.2, bbox=white)
    b.set(title=f"(b) Length of the {len(n['lengths']):,} articles", xlabel=f"tokens (median {median})", ylabel="articles",
          xlim=(0, edges[-1]), xticks=range(0, 2001, 500))

    groups = {"1": (1, 1), "2": (2, 2), "3": (3, 3), "4–13": (4, 13), "30–83": (30, 83)}
    values = [sum(lo <= v <= hi for v in n["per_article"].values()) for lo, hi in groups.values()]
    assert sum(values) == len(n["per_article"])  # every test article falls in one bar
    c.bar(list(groups), values, .6, color=BLUE)
    for i, v in enumerate(values):
        c.text(i, v + 6, v, ha="center", va="bottom")
    c.set(title=f"(c) The {len(n['per_article'])} correct articles of the test", xlabel="questions that share the article",
          ylabel="articles", ylim=(0, 400))

    top = n["per_document"].most_common(5)[::-1]
    label = lambda doc: "Decree " + doc.rsplit("/", 1)[0] if doc.endswith("nđ-cp") else "Law " + doc.upper()
    d.barh([label(doc) for doc, _ in top], [v for _, v in top], .6, color=[ORANGE if doc == DECREE else BLUE for doc, _ in top])
    for i, (_, v) in enumerate(top):
        d.text(v + 4, i, v, va="center_baseline")
    d.set(title=f"(d) Top 5 of the {len(n['per_document'])} test documents", xlabel="test questions", xlim=(0, 240))

    for ax in (a, b, c, d):
        ax.tick_params(length=2.5)
    b.grid(axis="y")  # the other charts carry a number on every bar
    a.yaxis.set_major_formatter(thousands)
    b.xaxis.set_major_formatter(thousands)
    b.yaxis.set_major_formatter(thousands)
    fig.savefig(path)
    print(json.dumps({"sets": n["sets"], "median": median, "over_limit": longer, "not_drawn": sum(x > edges[-1] for x in n["lengths"]),
                      "longest": max(n["lengths"]), "articles_by_questions": dict(zip(groups, values)),
                      "top_documents": top[::-1]}, ensure_ascii=False))


def draw_enterprise(path: Path) -> None:
    table = lambda name: list(csv.DictReader((Path(__file__).parent / "rq5" / name).open(encoding="utf-8-sig")))
    names = {"docx": "Word", "doc": "Word", "pptx": "presentation", "xlsx": "spreadsheet", "csv": "spreadsheet",
             "md": "plain text", "txt": "plain text", "jpg": "image", "png": "image"}
    scan = {d["doc_id"]: d["kind"] != "text" for d in table("documents.csv")}
    files = Counter((names.get(d["format"]) or ("scanned PDF" if scan[d["doc_id"]] else "PDF with text"),
                     scan[d["doc_id"]]) for d in table("documents.csv"))
    types = {"fact": "one fact", "procedure": "a procedure", "table": "a value in a table", "multi": "more than one passage"}
    questions = Counter((types[q["type"]], any(scan[d] for d in re.findall(r"\w+", q["doc_ids"])))
                        for q in table("questions.csv") if q["type"] in types)  # the other types have no answer to find

    fig, axes = plt.subplots(1, 2, figsize=(6.25, 2.55), dpi=350, layout="constrained")
    fig.get_layout_engine().set(w_pad=.08, h_pad=.08, wspace=.05)
    for ax, counts, title, label in ((axes[0], files, "(a) The {} files", "files"),
                                     (axes[1], questions, "(b) The {} scored questions", "questions")):
        total = Counter()
        for (name, _), v in counts.items():
            total[name] += v
        order = [name for name, _ in total.most_common()][::-1]
        text, scans = ([counts[name, s] for name in order] for s in (False, True))
        ax.barh(order, text, .6, color=BLUE, label=f"with text ({sum(text)})")
        ax.barh(order, scans, .6, left=text, color=ORANGE, label=f"scan or image ({sum(scans)})")
        for i, name in enumerate(order):
            ax.text(total[name] + .7, i, total[name], va="center_baseline")
        ax.set(title=title.format(sum(total.values())), xlabel=label, xlim=(0, max(total.values()) * 1.12))
        ax.tick_params(length=2.5)
        ax.legend(frameon=False, loc="lower right", handlelength=1, borderaxespad=0)
    fig.savefig(path)
    print(json.dumps({"files": {f"{k} scan={s}": v for (k, s), v in files.items()},
                      "questions": {f"{k} scan={s}": v for (k, s), v in questions.items()}}, ensure_ascii=False))


if __name__ == "__main__":
    style()
    draw(count(), Path(sys.argv[1]))
    draw_enterprise(Path(sys.argv[2]))
