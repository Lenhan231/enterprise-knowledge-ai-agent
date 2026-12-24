"""Three RQ5 slides for the "Zalo Legal" deck. Usage: build.py <folder with the deck's own deck.css, deck.json, slides> <out>"""
import json, sys, html
from pathlib import Path

BASE, OUT = Path(sys.argv[1]), Path(sys.argv[2])
ROWS = {r["code"]: r for r in json.load(open(Path(__file__).parent.parent / "dash/rq5.json"))["rows"]}
BLUE, ORANGE, GREY, INK, MUTED, LINE = "#2F6FB0", "#B5541A", "#6B7385", "#14213D", "#5A6475", "#D5DAE3"
NAV = (BASE / "rq4-ketluan.html").read_text(encoding="utf-8").split("\n")[1]
esc = html.escape
sg = lambda x, d=3: f"{x:+.{d}f}".replace("-", "−")


def p(x, y, w, text, size=24, color=INK, weight=400, align="left", cls="", i=None, lh=1.3, extra=""):
    c = f' class="{cls}"' if cls else ""
    d = f"--i:{i}; " if i is not None else ""
    return f'<p{c} style="{d}position:absolute; left:{x:g}px; top:{y:g}px; width:{w:g}px; margin:0; font-size:{size}px; line-height:{lh}; font-weight:{weight}; color:{color}; text-align:{align}; {extra}">{text}</p>'


def box(x, y, w, h, bg, inner="", radius=0, cls="", i=None, extra=""):
    c = f' class="{cls}"' if cls else ""
    d = f"--i:{i}; " if i is not None else ""
    return f'<div{c} style="{d}position:absolute; left:{x:g}px; top:{y:g}px; width:{w:g}px; height:{h:g}px; box-sizing:border-box; background:{bg}; border-radius:{radius}px; {extra}">{inner}</div>'


def slide(sid, cls, eyebrow, title, canvas, source, notes, size=56):
    tone = " color:#9FB0CC;" if "dark" in cls else ""
    return f'''<section id="{sid}" class="{cls}" lang="en" style="gap:36px;">
{NAV}
<div class="head">
<p class="eyebrow">{eyebrow}</p>
<h2 style="font-size:{size}px;">{title}</h2>
</div>
<div style="position:relative; width:1664px; height:632px; flex:none;">
{canvas}
</div>
<p class="source" style="font-size:22px; bottom:44px;{tone}">{source}</p>
<aside>{notes}</aside>
</section>
'''


# ---------- 1. how RQ5 is measured
def waffle(groups, label):
    colors = [c for n, _, c in groups for _ in range(n)]
    assert len(colors) == 100
    cells = "".join(f'<rect x="{(k % 10) * 30}" y="{(k // 10) * 30}" width="26" height="26" rx="5" fill="{c}"/>' for k, c in enumerate(colors))
    return f'<svg aria-label="{esc(label)}" width="296" height="296" viewBox="0 0 296 296" style="display:block;">{cells}</svg>'


def legend(x, y, groups):
    return "\n".join(box(x, y + 38 * k + 6, 20, 20, c, radius=5) + p(x + 32, y + 38 * k, 270, f"<b>{n}</b> {name}", color="#D5DCE8") for k, (n, name, c) in enumerate(groups))


FILES = [(33, "PDF with text", "#5B9BE0"), (16, "scans and images", "#D9773A"), (21, "Word", "#2F9E7E"), (10, "PowerPoint", "#8B7BD8"), (10, "Excel, CSV", "#C9D3E3"), (10, "TXT, Markdown", "#7A8AA6")]
ASKS = [(85, "have an answer", "#F0A35E"), (10, "have no answer", "#7A8AA6"), (5, "are off limits", "#8B7BD8")]


def method():
    dots = lambda path, x, y, n, dur, color: "".join(f'<circle cx="{x}" cy="{y}" r="7" fill="{color}"><animateMotion path="{path}" dur="{dur}s" begin="{k * dur / n:g}s" repeatCount="indefinite"/></circle>' for k in range(n))
    flow = f'''<svg class="in" aria-label="Files pass through the upload flow into the seven configurations, the questions meet them there, and the ranked passages are scored" width="1664" height="632" viewBox="0 0 1664 632" style="--i:4; position:absolute; left:0; top:0;"><path d="M310 204H900M1354 204H1260M1080 330V440" stroke="#3A4A68" stroke-width="4" fill="none"/>{dots("M0 0H590", 310, 204, 6, 4.2, "#5B9BE0")}{dots("M0 0H-94", 1354, 204, 2, 1.6, "#F0A35E")}{dots("M0 0V110", 1080, 330, 2, 1.6, "#F7F6F1")}</svg>'''
    chip = lambda x, y, w, t, bg, c="#F7F6F1", b="none": box(x, y, w, 52, bg, p(0, 9, w, t, 24, c, 600, "center"), 12, extra=f"border:{b};")
    node = lambda x, i, title, inner: box(x, 78, 360, 252, "#1E2E52", p(0, 24, 360, title, 30, "#F7F6F1", 700, "center") + inner, 18, "in", i, "border-top:8px solid #5B9BE0;")
    upload = node(400, 2, "Real upload flow", chip(20, 84, 98, "read", "#14213D") + chip(130, 84, 98, "OCR", "#D9773A", "#14213D") + chip(240, 84, 100, "split", "#14213D") + p(0, 158, 360, "3,147 passages", 34, "#F0A35E", 700, "center"))
    letters = [("B", "#2F6FB0"), ("C", "#2F6FB0"), ("F", "#2F6FB0"), ("D", "#B5541A"), ("E", "#B5541A"), ("G", "#B5541A"), ("S0", "#5A6475")]
    configs = node(900, 3, "7 configurations", "".join(chip(20 + 82 * (k % 4) + (41 if k > 3 else 0), 84 + 64 * (k // 4), 74, t, c) for k, (t, c) in enumerate(letters)))
    rank = "".join(box(24 + 62 * k, 66, 54, 54, "#F0A35E" if k == 0 else "#2B3D66", p(0, 10, 54, str(k + 1), 24, "#14213D" if k == 0 else "#C9D3E3", 700, "center"), 10, "rq5-pop", 12 + k) for k in range(10))
    score = box(400, 440, 860, 148, "#1E2E52", p(24, 16, 812, "Does the passage with the evidence come first?", 26, "#F7F6F1", 600) + rank + p(660, 74, 180, "nDCG@10", 28, "#F0A35E", 700, "center"), 18, "in", 6)
    canvas = "\n".join([
        p(0, 0, 320, "100 files", 32, "#F7F6F1", 700), box(0, 56, 296, 296, "transparent", waffle(FILES, "100 files: 33 PDF with text, 16 scans and images, 21 Word, 10 PowerPoint, 10 Excel or CSV, 10 text"), cls="rq5-wipe", i=0), legend(0, 376, FILES),
        flow, upload, configs,
        p(1368, 0, 296, "100 questions", 32, "#F7F6F1", 700), box(1368, 56, 296, 296, "transparent", waffle(ASKS, "100 questions: 85 have an answer, 10 have no answer, 5 ask for content the role may not see"), cls="rq5-wipe", i=2), legend(1368, 376, ASKS),
        p(1368, 500, 296, "Search is scored on the 85. The other 15 wait for the LLM step.", 24, "#9FB0CC"), score])
    notes = """RQ5 asks whether our choices still hold when the text comes from real files. RQ1 to RQ4 used datasets whose text was already clean. Here every file goes through the same upload flow as the web app: read the file, run OCR on scans, split into passages of 512 tokens with an overlap of 256. That gives 3,147 passages. Files: 84 have text (33 PDF, 21 Word, 10 PowerPoint, 10 Excel or CSV, 10 TXT or Markdown) and 16 are scans or images; 13 of those 16 were made from text pages, so they are cleaner than real scans. The files are public: state agencies, Odoo and Wikimedia. They look like enterprise documents (policies, procedures, manuals, customer support) but they are not a private company's data, so do not say so. The 100 questions were drafted by AI from the documents and reviewed by three people. 50 of the 85 scored questions use standard spelling and 35 use chat spelling, typos or no accents. A passage counts as right when it holds a reviewed evidence quote; there was no hand grading of every passage. The letters B, C, D, F and G mean the same as in RQ4, E is RQ2 with the large reranker, and S0 is a new control: the public multilingual-e5-base with the public mMiniLM, neither tuned by us. RQ2 and RQ3 use seed 42. Nothing was trained or tuned on this set. The 10 questions without an answer and the 5 off-limits ones are for the LLM step, which has not been run."""
    return slide("rq5-cachdo", "dark foot", "5 · Results · RQ5", "Do our choices hold on enterprise documents?", canvas, "Public files from state agencies, Odoo and Wikimedia, not a private company’s data. Questions drafted by AI, reviewed by three people. Test only, no training.", notes)


# ---------- 2. quality against the reranker
def result():
    v = {c: ROWS[c]["all_ndcg_off"] for c in ROWS}
    Y = lambda s: 70 + (0.80 - s) / 0.40 * 430
    X = {"F": 230, "G": 230, "C": 560, "D": 560, "B": 890, "E": 890, "S0": 682}
    out = [box(x - 150, 0, 300, 500, "#EEF1F4", radius=14) for x in (230, 560, 890)]
    out += [p(x - 150, 14, 300, t, 26, INK, 700, "center") for x, t in ((230, "No reranker"), (560, "Small reranker"), (890, "Large reranker"))]
    grid = "".join(f'<line x1="80" x2="1040" y1="{Y(s):g}" y2="{Y(s):g}" stroke="{LINE}" stroke-width="2"/>' for s in (0.4, 0.5, 0.6, 0.7))
    out.append(f'<svg data-alt="decorative" width="1040" height="520" viewBox="0 0 1040 520" style="position:absolute; left:0; top:0;">{grid}</svg>')
    out += [p(0, Y(s) - 16, 66, f"{s:.1f}", 24, MUTED, align="right") for s in (0.4, 0.5, 0.6, 0.7)]
    for i, (chain, color, name) in enumerate((("FCB", BLUE, "aiteam"), ("GDE", ORANGE, "RQ2"))):
        pts = " ".join(f"{X[c]},{Y(v[c]):.1f}" for c in chain)
        out.append(f'<div class="rq5-wipe" style="--i:{3 + 2 * i}; position:absolute; left:0; top:0; width:1040px; height:520px;"><svg aria-label="{name} search, nDCG@10: {", ".join(f"{c} {v[c]:.3f}" for c in chain)}" width="1040" height="520" viewBox="0 0 1040 520" style="display:block;"><polyline points="{pts}" fill="none" stroke="{color}" stroke-width="6" stroke-linejoin="round"/></svg></div>')
    fill = {**dict.fromkeys("FCB", BLUE), **dict.fromkeys("GDE", ORANGE), "S0": GREY}
    delay = {"F": 2, "G": 3, "C": 7, "D": 9, "S0": 10, "B": 11, "E": 13}
    out += [box(X[c] - 27, Y(v[c]) - 27, 54, 54, fill[c], p(0, 8, 48, c, 24, "#FFFEFB", 700, "center"), 27, "rq5-pop", delay[c], "border:3px solid #F7F6F1;") for c in X]
    num = lambda c, x, y, w, a: p(x, y, w, f"{v[c]:.3f}", 28, INK, 700, a, "rq5-pop", delay[c], lh=1.2)
    out += [p(84, Y(v["F"]) - 34, 110, "aiteam", 24, MUTED, 600, "right", lh=1.2), num("F", 84, Y(v["F"]) - 5, 110, "right"),
            p(84, Y(v["G"]) - 34, 110, "RQ2", 24, MUTED, 600, "right", lh=1.2), num("G", 84, Y(v["G"]) - 5, 110, "right"),
            num("C", 500, Y(v["C"]) - 64, 120, "center"), num("D", 500, Y(v["D"]) + 30, 120, "center"),
            num("B", 926, Y(v["B"]) - 17, 100, "left"), num("E", 926, Y(v["E"]) - 17, 100, "left"),
            num("S0", 622, Y(v["S0"]) + 30, 120, "center"), p(600, Y(v["S0"]) + 62, 164, "not tuned", 24, MUTED, align="center", lh=1.2)]
    gpu = lambda *cs: sum(ROWS[c]["gpu_off"] for c in cs) / len(cs)
    for k, (x, sec, cpu) in enumerate(((230, gpu("F", "G"), "0.1 s"), (560, gpu("C", "D", "S0"), "5 s"), (890, gpu("B", "E"), "50 s"))):
        out += [box(x - 150, 520, 300, 12, "#DDE2EA", radius=6), box(x - 150, 520, max(300 * sec, 6), 12, INK, radius=6, cls="rq5-wipe", i=4 + 3 * k),
                p(x - 150, 542, 300, f"<b>{sec:.2f} s</b> GPU", 26, INK, align="center", lh=1.2), p(x - 150, 576, 300, f"{cpu} desktop CPU", 24, MUTED, align="center", lh=1.2)]
    # what the reranker adds: Zalo (slide rq4-chatluong) against RQ5
    zalo = {"B": .887, "C": .857, "F": .854, "D": .854, "G": .787}
    card = [p(28, 20, 508, "What the reranker adds", 28, INK, 700), box(28, 71, 20, 20, "#9FB7D6", radius=4), p(56, 64, 120, "Zalo law", 24, MUTED), box(196, 71, 20, 20, INK, radius=4), p(224, 64, 300, "enterprise files", 24, MUTED)]
    for k, (a, b) in enumerate((("F", "C"), ("G", "D"), ("F", "B"))):
        y = 116 + 76 * k
        card.append(p(28, y + 11, 90, f"{a} → {b}", 26, INK, 700))
        for j, (d, color, w) in enumerate(((zalo[b] - zalo[a], "#9FB7D6", 400), (v[b] - v[a], INK, 700))):
            card += [box(122, y + 28 * j, max(1500 * d, 4), 24, color, radius=4, cls="rq5-wipe", i=8 + 2 * k + j), p(122 + max(1500 * d, 4) + 10, y + 28 * j - 3, 90, sg(d), 24, INK, w, cls="rq5-pop", i=12 + 2 * k + j, lh=1.2)]
    out.append(box(1100, 0, 564, 356, "#FFFEFB", "\n".join(card), 16, extra=f"border-top:8px solid {BLUE};"))
    # the two comparisons that are not settled
    Z = lambda d: 122 + (d + 0.10) / 0.20 * 330
    card = [p(28, 16, 508, "Not settled: 95% range crosses 0", 28, INK, 700), box(Z(0) - 1, 66, 2, 92, GREY)]
    for k, (name, d, lo, hi) in enumerate((("D − S0", .02254, -.0512, .0904), ("B − C", .0380, -.0124, .0857))):
        y = 68 + 46 * k
        card += [p(28, y + 4, 94, name, 26, INK, 700), box(Z(lo), y + 16, Z(hi) - Z(lo), 10, "#C99A7C", radius=5, cls="rq5-wipe", i=14 + 2 * k), box(Z(d) - 11, y + 10, 22, 22, ORANGE, radius=11, cls="rq5-pop", i=18 + 2 * k), p(452, y + 6, 100, sg(d), 24, INK, 700, lh=1.2, extra="white-space:nowrap;")]
    card.append(p(28, 168, 508, "B or C? Our rule takes the faster one: <b>C</b>", 24, INK))
    out.append(box(1100, 380, 564, 252, "#FFFEFB", "\n".join(card), 16, extra=f"border-top:8px solid {ORANGE};"))
    vps = "VPS (10&#160;questions): " + ", ".join(f"{c}&#160;{ROWS[c]['vps_off']:.{2 if ROWS[c]['vps_off'] < 1 else 1}f}&#160;s" for c in "GFDCBE") + "."
    notes = """Read the chart from left to right. Each line is one search model: blue is the public aiteam, orange is our small RQ2. Each step to the right adds a stronger reranker. All scores are nDCG@10 on the 85 questions that have an answer, seed 42. B, aiteam with the large aiteamrr, is still the best at 0.736, as on Zalo. C, aiteam with our small RQ3 reranker, is second at 0.698. The new point is how much the reranker matters here. On Zalo the small reranker added 0.003 to aiteam; here it adds 0.172, 95% interval 0.109 to 0.235. For our own pair, G to D, it adds 0.168, interval 0.109 to 0.226, against 0.067 on Zalo. The large one adds 0.210 to aiteam, interval 0.143 to 0.273, against 0.033. These differences were looked at after the scores were known, and the Zalo numbers with RQ2 and RQ3 are means of three seeds, so read them as a description. Two comparisons are not settled. First, our main prediction, written before the run, was that D beats S0, the public pair we did not tune. D is 0.023 higher but the interval goes from minus 0.051 to 0.090, so it is not confirmed. S0 also has a larger embedding than D (e5-base against e5-small). Second, B is 0.038 above C, interval minus 0.012 to 0.086. The rule written before the run says: take the best one, but if a faster one is not clearly worse, take the faster. That gives C, about 3.5 times faster than B on the GPU and 10 times on the CPU. It is a choice for speed, not a claim that they are equal. The team still has to confirm it. C is above D by 0.077, interval 0.018 to 0.143. Time is the median for search and rerank only, without the LLM, network or database: an RTX 2060 with 100 questions, and a desktop i5-12400F with 4 threads and 10 questions. The bars under the chart show GPU time, the full width is one second. On our VPS, with the web app running at the same time, G took 0.14 s, F 0.43 s, D 11.0 s, C 12.2 s and S0 13.3 s, but B took 132 s and E 173 s. B and E use the same reranker and were timed at different hours, so do not read E as slower than B. The web app runs D today. With 85 questions only large differences can be seen."""
    return slide("rq5-ketqua", "foot", "Results · RQ5 · nDCG@10, 85 questions", "B still leads, and here the reranker matters more", "\n".join(out), f"S0 = public e5-base + mMiniLM. Time = median, search + rerank. {vps}", notes)


# ---------- 3. question rewriting
NAMES = {"B": "aiteam + aiteamrr", "C": "aiteam + RQ3", "E": "RQ2 + aiteamrr", "D": "RQ2 + RQ3", "S0": "public, not tuned", "F": "aiteam only", "G": "RQ2 only"}


def rewrite():
    out = [box(0, 0, 510, 118, "#FFFEFB", p(28, 16, 450, "A real question", 24, MUTED, lh=1.2) + p(28, 50, 460, "tạo phòg ban mới trog odoo lam sao z ạ", 24, INK, 600, extra='white-space:nowrap;').replace("<p ", '<p lang="vi" '), 18, "in", 0, f"border:2px solid {LINE};"),
           box(510, 57, 116, 4, "#C99A7C", cls="rq5-wipe", i=4), p(510, 16, 116, "LLM", 26, ORANGE, 700, "center", "in", 3), p(510, 66, 116, "0.34 s", 24, MUTED, 400, "center", "in", 3),
           box(626, 0, 574, 118, "#FDF3EA", p(28, 16, 500, "Rewritten once", 24, MUTED, lh=1.2) + p(28, 50, 524, "Tạo phòng ban mới trong Odoo làm sao vậy?", 24, INK, 600, extra='white-space:nowrap;').replace("<p ", '<p lang="vi" '), 18, "in", 5, f"border:2px solid {ORANGE};"),
           box(1226, 0, 438, 118, INK, p(28, 16, 390, "Right passage, with D", 24, "#C9D3E3", lh=1.2) + p(28, 48, 390, "not in top 30 → <span style=\"color:#F0A35E;\">1st</span>", 34, "#F7F6F1", 700, lh=1.3), 18, "in", 8)]
    left = {"chat": 330, "standard": 860}
    S = lambda s: (s - 0.25) / 0.65 * 480
    top, step = 208, 52
    out += [box(0, top + 3 * step + 2, 1664, step - 4, "#FDF3EA", radius=10)]
    out += [p(left["chat"], 148, 500, "<b>Messy writing</b> · 35 questions", 26, INK), p(left["standard"], 148, 480, "<b>Standard writing</b> · 50 questions", 26, INK), p(1376, 148, 288, "<b>All 85</b> · change", 26, INK),
            box(0, 158, 20, 20, "#F7F6F1", radius=10, extra=f"border:4px solid {GREY};"), p(28, 150, 90, "before", 24, MUTED), box(122, 158, 20, 20, ORANGE, radius=10), p(150, 150, 90, "after", 24, MUTED)]
    for g, x0 in left.items():
        out += [box(x0 + S(s), top, 2, 7 * step, LINE) for s in (0.4, 0.6, 0.8)] + [p(x0 + S(s) - 40, top + 7 * step + 4, 80, f"{s:.1f}", 24, MUTED, align="center") for s in (0.4, 0.6, 0.8)]
    Z = lambda d: 1500 + (d + 0.015) / 0.145 * 160
    out += [box(Z(0) - 1, top, 2, 7 * step, GREY), p(Z(0) - 20, top + 7 * step + 4, 40, "0", 24, MUTED, align="center")]
    for k, c in enumerate(["B", "C", "E", "D", "S0", "F", "G"]):
        r, y = ROWS[c], top + step * k
        out.append(p(8, y + 10, 310, f"<b>{c}</b>&#160; {NAMES[c]}", 25, INK, lh=1.3))
        for j, (g, x0) in enumerate(left.items()):
            a, b = r[f"{g}_ndcg_off"], r[f"{g}_ndcg_on"]
            xa, xb = x0 + S(a), x0 + S(b)
            lo, hi, i = min(xa, xb), max(xa, xb), 8 + k + 3 * j
            out += [box(lo, y + 22, hi - lo, 8, "#E0AE88", cls="rq5-wipe", i=i), box(xa - 10, y + 16, 20, 20, "#F7F6F1", radius=10, extra=f"border:4px solid {GREY};"), box(xb - 11, y + 15, 22, 22, ORANGE, radius=11, cls="rq5-pop", i=i + 4)]
            before = lambda x, al: p(x, y + 11, 64, f"{a:.2f}", 24, MUTED, align=al, lh=1.25)
            after = lambda x, al: p(x, y + 11, 64, f"{b:.2f}", 24, INK, 700, al, "rq5-pop", i + 4, lh=1.25)
            out += [before(lo - 80, "right"), after(hi + 16, "left")] if xb >= xa else [after(lo - 80, "right"), before(hi + 16, "left")]
        color, pale = (ORANGE, "#E0AE88") if r["all_ndcg_lo"] > 0 else (GREY, "#C3C9D3")
        out += [p(1376, y + 9, 104, sg(r["all_ndcg_diff"]), 26, INK, 700, lh=1.3, extra="white-space:nowrap;"),
                box(Z(r["all_ndcg_lo"]), y + 22, Z(r["all_ndcg_hi"]) - Z(r["all_ndcg_lo"]), 8, pale, radius=4, cls="rq5-wipe", i=14 + k), box(Z(r["all_ndcg_diff"]) - 10, y + 16, 20, 20, color, radius=10, cls="rq5-pop", i=18 + k)]
    notes = """The upload flow is fixed, so this slide changes only the question. Before searching, an LLM rewrites it once: it fixes spelling, accents and chat words. All seven configurations use the same rewritten questions. The example is real (question 44): with configuration D the passage that holds the answer was outside the top 30, and after the rewrite it is first. It is one of the best cases, chosen to show the idea. The chart shows nDCG@10 before and after. On the 35 questions with chat spelling, typos or no accents, every configuration gains 0.04 to 0.17. On the 50 questions in standard spelling the change is small, from minus 0.01 to plus 0.03. Over all 85 questions every configuration gains; orange means the 95% interval stays above zero: C, D, E and G. For B, S0 and F the interval still touches zero. The intervals: B −0.011 to 0.077, C 0.003 to 0.080, E 0.005 to 0.107, D 0.034 to 0.125, S0 −0.003 to 0.100, F −0.000 to 0.085, G 0.024 to 0.114. D, which the web app runs today, gains the most: 0.621 to 0.698, and reaches the score C has without a rewrite. With the rewrite B is at 0.767 and C at 0.738. Cost: the LLM call takes 0.34 s at the median and 1.41 s at the 95th percentile. 51 of the 100 questions were changed. Limits: this part was designed after seeing the first scores on the same questions, so it is exploratory. There are seven comparisons, so one interval above zero is not proof by itself. Each question was rewritten only once, with qwen3.8-27b at temperature 0. The small groups are for reference."""
    return slide("rq5-rewrite", "foot", "Results · RQ5 · Question rewriting · nDCG@10", "Rewriting the question helps messy writing most", "\n".join(out), "Bar = 95% interval, orange when it stays above 0. Shaded: D, what our web app runs. LLM time = median. Exploratory: designed after seeing the first scores.", notes)


CSS = """@keyframes rq5-wipe { from { opacity: 0; clip-path: inset(0% 100% 0% 0%); } to { opacity: 1; clip-path: inset(0% 0% 0% 0%); } }
.rq5-wipe { animation: rq5-wipe 600ms cubic-bezier(0.2, 0, 0, 1) both; animation-delay: calc(var(--i) * 80ms); }
@keyframes rq5-pop { from { opacity: 0; transform: scale(0.4); } to { opacity: 1; transform: scale(1); } }
.rq5-pop { animation: rq5-pop 350ms cubic-bezier(0.2, 0, 0, 1) both; animation-delay: calc(var(--i) * 80ms); }
"""
IDS = ["rq5-cachdo", "rq5-ketqua", "rq5-rewrite"]
(OUT / "project/slides").mkdir(parents=True, exist_ok=True)
for sid, text in zip(IDS, (method(), result(), rewrite())):
    (OUT / f"project/slides/{sid}.html").write_text(text, encoding="utf-8")
css, deck = (BASE / "deck.css").read_text(encoding="utf-8"), (BASE / "deck.json").read_text(encoding="utf-8")
assert "rq5-" not in css and "rq5-" not in deck, "the deck already has RQ5 slides"
(OUT / "project/deck.css").write_text(css.rstrip("\n") + "\n" + CSS, encoding="utf-8")
new = deck.replace('    "rq4-ketluan",\n', '    "rq4-ketluan",\n' + "".join(f'    "{s}",\n' for s in IDS))
order = json.loads(new)["order"]
assert [s for s in order if s not in IDS] == json.loads(deck)["order"] and order[order.index("rq4-ketluan") + 1:][:4] == IDS + ["boicanh"]
(OUT / "project/deck.json").write_text(new, encoding="utf-8")
print("ok", len(order), "slides")
