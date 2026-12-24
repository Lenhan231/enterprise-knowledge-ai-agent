"""Animated SVG pictures for the README, drawn from the JSON files data.py writes. Usage: pictures.py  (writes ../../hinh/*.svg)"""
import json
from html import escape
from pathlib import Path
HERE = Path(__file__).resolve().parent; OUT = HERE.parents[1] / "hinh"; OUT.mkdir(exist_ok=True)
rows = lambda f: json.load(open(HERE / f"{f}.json", encoding="utf-8"))["rows"]
R = {r["code"]: r for r in rows("rq5")}; ORDER = list(R)
INK, MUTED, GRID, BG, BLUE, ORANGE, GREY = "#1F1E1B", "#5F5D55", "#E3E0D6", "#F7F6F1", "#2F6FB0", "#B5541A", "#77746A"
KIND = ["#1F8A66", "#7D5BC4", "#B8901C", "#C2446C", "#3B94A5", "#6E7F2E"]
color = lambda r: BLUE if r["embedding"] == "aiteam" else ORANGE if "RQ2" in r["embedding"] else GREY
models = lambda r: r["embedding"] + (", không reranker" if r["reranker"] == "không có" else " + " + r["reranker"])
f3 = lambda x: f"{x:.3f}"; sec = lambda x: f"{x:.2f}" if x < 1 else f"{x:.1f}"
CSS = """text{font-family:-apple-system,'Segoe UI',Roboto,Arial,sans-serif;font-size:14px;fill:%s}.t{font-size:23px;font-weight:600}.m{fill:%s}.b{font-weight:600}.fly{display:none}
@media (prefers-reduced-motion:no-preference){.fly{display:inline}.grow{animation:g .9s cubic-bezier(.2,0,0,1) both;transform-box:fill-box;transform-origin:left}.pop{animation:p .5s both;transform-box:fill-box;transform-origin:center}.line{stroke-dasharray:1;animation:l 1.4s both}.race{animation:r 12s linear infinite;transform-box:fill-box;transform-origin:left}}
@keyframes g{from{transform:scaleX(0)}}@keyframes p{from{opacity:0;transform:scale(.3)}}@keyframes l{from{stroke-dashoffset:1}to{stroke-dashoffset:0}}""" % (INK, MUTED)

def text(x, y, s, cls="", anchor="start", extra=""):
    return f'<text x="{x:.1f}" y="{y:.1f}" class="{cls}" text-anchor="{anchor}" {extra}>{escape(str(s))}</text>'
def node(x, y, c, delay=0):
    return f'<g transform="translate({x:.1f},{y:.1f})"><g class="pop" style="animation-delay:{delay:.2f}s"><circle r="16" fill="#fff" stroke="{color(R[c])}" stroke-width="3"/>{text(0, 5, c, "b", "middle")}</g></g>'
def bar(x, y, w, h, fill, delay=0, cls="grow", style=""):
    return f'<rect class="{cls}" style="animation-delay:{delay:.2f}s;{style}" x="{x:.1f}" y="{y:.1f}" width="{max(w, 2):.1f}" height="{h}" rx="4" fill="{fill}"/>'
def key(x, y, items):
    out = ""
    for c, s in items: out += f'<rect x="{x}" y="{y - 11}" width="12" height="12" rx="3" fill="{c}"/>' + text(x + 18, y, s, "m"); x += 40 + len(s) * 8.2
    return out
def save(name, h, title, body, css=""):
    (OUT / f"{name}.svg").write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 960 {h}" width="960" height="{h}" role="img" aria-label="{escape(title)}"><style>{CSS}{css}</style><rect width="960" height="{h}" rx="14" fill="{BG}"/>{text(32, 46, title, "t")}{body}</svg>\n', encoding="utf-8")

# 1. files -> passages -> seven configurations; height is the score
y = lambda v: 440 - (v - 0.44) / 0.31 * 340
ends = [[c, y(R[c]["all_ndcg_off"])] for c in ORDER]
for _ in range(60):
    for a, b in zip(ends, ends[1:]):
        if b[1] - a[1] < 38: d = (38 - b[1] + a[1]) / 2; a[1] -= d; b[1] += d
files = rows("file"); cells = [i for i, f in enumerate(files) for _ in range(f["n"])]; b = text(32, 158, "100 tài liệu", "b")
b += "".join(f'<rect class="pop" style="animation-delay:{(i % 10 + i // 10) * .03:.2f}s" x="{32 + i % 10 * 20}" y="{172 + i // 10 * 20}" width="17" height="17" rx="3" fill="{KIND[k]}"/>' for i, k in enumerate(cells))
for i, yy in enumerate((195, 232, 270, 308, 345)):
    d = f"M238,{yy} C290,{yy} 290,270 338,270"; b += f'<path d="{d}" fill="none" stroke="{GRID}" stroke-width="2"/><circle class="fly" r="4" fill="{KIND[i]}"><animateMotion dur="{1.9 + i * .13:.2f}s" begin="{-i * .7:.1f}s" repeatCount="indefinite" path="{d}"/></circle>'
for i, (c, yy) in enumerate(ends):
    d = f"M466,270 C560,270 560,{yy:.1f} 624,{yy:.1f}"; b += f'<path d="{d}" fill="none" stroke="{color(R[c])}" stroke-width="{5 if c == "D" else 3}" opacity=".5"/>'
    b += "".join(f'<circle class="fly" r="4.5" fill="{color(R[c])}"><animateMotion dur="{2.4 + i * .12:.2f}s" begin="{-(k * .85 + i * .37):.2f}s" repeatCount="indefinite" path="{d}"/></circle>' for k in range(3))
    b += node(640, yy, c, .3 + i * .08) + text(664, yy + 5, f3(R[c]["all_ndcg_off"]), "b") + text(716, yy + 5, models(R[c]) + (" · web" if c == "D" else ""), "m", extra='style="font-size:12px"')
b += f'<rect x="338" y="230" width="128" height="80" rx="12" fill="#fff" stroke="{INK}" stroke-width="1.5"/>' + text(402, 268, f'{R["B"]["chunks"]:,}'.replace(",", "."), "t", "middle") + text(402, 292, "đoạn", "m", "middle")
b += key(32, 496, [(KIND[i], f'{f["n"]} {f["kind"]}') for i, f in enumerate(files)]) + key(32, 522, [(BLUE, "embedding aiteam"), (ORANGE, "embedding RQ2 của nhóm"), (GREY, "S0, model gốc")])
save("tong-quan", 544, "7 cấu hình trên 100 tài liệu doanh nghiệp (nDCG@10)", b)

# 2. reranker gain, and rewrite before/after
b = text(32, 84, "Reranker cộng thêm bao nhiêu điểm", "b") + key(32, 110, [("#B5B2A7", "Zalo (luật, RQ4)"), (INK, "Tài liệu doanh nghiệp")])
for i, (p, q) in enumerate((("F", "C"), ("G", "D"), ("F", "B"))):
    yy = 134 + i * 92; b += text(32, yy + 36, f"{p} → {q}", "b")
    for j, (k, c) in enumerate((("zalo_ndcg", "#B5B2A7"), ("all_ndcg_off", INK))):
        v = R[q][k] - R[p][k]; w = v / .21 * 260; b += bar(94, yy + j * 32, w, 26, c, i * .2 + j * .3) + text(102 + w, yy + j * 32 + 18, f"+{v:.3f}", "b")
x = lambda v: 560 + (v - .4) / .4 * 340
b += text(500, 84, "Bật rewrite: điểm trước và sau", "b") + key(500, 110, [("#B5B2A7", "Không rewrite"), (BLUE, "Có rewrite")])
for i, c in enumerate(ORDER):
    p, q, yy = R[c]["all_ndcg_off"], R[c]["all_ndcg_on"], 142 + i * 38
    b += node(516, yy, c, i * .06) + f'<line class="line" pathLength="1" style="animation-delay:{.3 + i * .1:.1f}s" x1="{x(p):.1f}" x2="{x(q):.1f}" y1="{yy}" y2="{yy + .01}" stroke="{BLUE}" stroke-width="5" opacity=".4"/><circle cx="{x(p):.1f}" cy="{yy}" r="6" fill="#B5B2A7"/><circle class="pop" style="animation-delay:{.9 + i * .1:.1f}s" cx="{x(q):.1f}" cy="{yy}" r="8" fill="{BLUE}"/>'
    b += text(x(p) - 12, yy + 5, f3(p), "m", "end") + text(x(q) + 14, yy + 5, f3(q), "b")
save("reranker-rewrite", 424, "Reranker và rewrite đều làm điểm tăng", b)

# 3. race on the VPS: every bar runs at the same speed, so the length and the stop time both say how long
order = sorted(ORDER, key=lambda c: R[c]["vps_off"]); top = R[order[-1]]["vps_off"]; b = text(32, 74, "Giây mỗi câu trên CPU của VPS, chưa gồm LLM, mạng và database (median 10 câu). Các thanh chạy cùng vận tốc.", "m"); css = ""
for i, c in enumerate(order):
    v = R[c]["vps_off"]; yy = 96 + i * 42; stop = max(.4, v / top * 65)
    css += f"@keyframes r{i}{{0%{{transform:scaleX(0)}}{stop:.1f}%,100%{{transform:scaleX(1)}}}}"
    b += node(48, yy + 13, c) + f'<rect x="76" y="{yy}" width="740" height="26" rx="4" fill="{GRID}" opacity=".6"/>' + bar(76, yy, v / top * 740, 26, color(R[c]), cls="race", style=f"animation-name:r{i}") + text(928, yy + 19, sec(v) + " giây", "b", "end")
b += text(32, 412, "B và E dùng chung reranker nhưng đo ở hai lúc khác nhau, web chạy cùng lúc: đừng kết luận E chậm hơn B.", "m")
save("toc-do", 432, "Đua tốc độ trên VPS", b, "@media (prefers-reduced-motion:no-preference){" + "".join(f'.race[style*="r{i}"]{{animation-name:r{i}}}' for i in range(7)) + "}" + css)

# 4. embedding models
b = ""
for i, (k, s) in enumerate((("encode_s", "Cả kho, GPU (giây)"), ("encode_vps_min", "Cả kho, CPU VPS (phút)"), ("index_mb", "Vector cả kho (MB)"), ("embed_gpu", "Một câu, GPU (ms)"), ("embed_home", "Một câu, CPU nhà (ms)"), ("embed_vps", "Một câu, CPU VPS (ms)"))):
    x0, y0 = 32 + i % 3 * 308, 88 + i // 3 * 140; b += text(x0, y0, s, "b"); m = max(R[c][k] for c in "GF")
    for j, (c, n) in enumerate((("G", "RQ2"), ("S0", "e5-base"), ("F", "aiteam"))):
        v = R[c][k]; b += text(x0, y0 + 30 + j * 28, n, "m") + bar(x0 + 62, y0 + 16 + j * 28, v / m * 160, 19, color(R[c]), i * .12 + j * .15) + text(x0 + 70 + v / m * 160, y0 + 31 + j * 28, f"{v:.1f}" if v < 100 else str(int(v + .5)), "b")
save("embedding", 342, "Mã hóa: model RQ2 nhỏ và nhanh hơn aiteam", b)

# 5. the paid API next to B, C and D
V = rows("voyage"); b = key(32, 78, [("#B5B2A7", "Không rewrite"), (BLUE, "Có rewrite")]); names = {"ndcg": "nDCG@10 (chính)", "fe": "FE@5", "hit": "hit@1", "recall": "recall@30"}
for i, (k, s) in enumerate(names.items()):
    x0, y0 = 32 + i % 2 * 464, 116 + i // 2 * 262; b += text(x0, y0, s, "b")
    for j, r in enumerate(V):
        yy = y0 + 16 + j * 44; b += text(x0, yy + 23, r["code"], "b")
        for n, (w, c) in enumerate((("off", "#B5B2A7"), ("on", BLUE))): v = r[f"all_{k}_{w}"]; b += bar(x0 + 32, yy + n * 18, v * 330, 16, c, i * .1 + j * .12 + n * .2) + text(x0 + 40 + v * 330, yy + n * 18 + 13, f3(v), "b", extra='style="font-size:12px"')
b += text(32, 640, "V2: voyage-4-large + rerank-3. V1: chỉ voyage-4-large. B: aiteam + aiteamrr. C: aiteam + reranker RQ3. D: web đang dùng.", "m") + text(32, 662, "V1 và V2 đo thêm sau khi đã biết điểm các cấu hình kia, nên chỉ để tham khảo.", "m")
save("voyage", 682, "Mốc tham khảo: model trả phí của Voyage", b)
print(*sorted(p.name for p in OUT.iterdir()))
