"""RQ5 part 1 results as one workbook. Every number comes from run/real/ (scores.json, *.meta.json, *-cuda.jsonl)."""
import csv, json, os, sys
import numpy as np, xlsxwriter
from xlsxwriter.utility import xl_range, xl_rowcol_to_cell as cell, xl_col_to_name as col
P = os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + "/"; sys.path.insert(0, P)
from score import bootstrap, clusters
rd = lambda p: list(csv.DictReader(open(p, encoding="utf-8-sig")))
S = json.load(open("run/real/scores.json")); M = ["ndcg@10", "fe@5", "hit@1", "recall@30"]; MN = ["nDCG@10", "FE@5", "hit@1", "recall@30"]
NAME = {"B": ("aiteam", "aiteamrr"), "C": ("aiteam", "mMiniLM RQ3 (nhóm)"), "E": ("e5-small RQ2 (nhóm)", "aiteamrr"), "D": ("e5-small RQ2 (nhóm)", "mMiniLM RQ3 (nhóm)"),
        "S0": ("multilingual-e5-base gốc", "mMiniLM gốc"), "F": ("aiteam", "không có"), "G": ("e5-small RQ2 (nhóm)", "không có")}
C = sorted(NAME, key=lambda c: -S[c + "-cuda"]["ndcg@10"]["mean"])
meta = {(c, d): json.load(open(f"run/real/{c}-{d}.meta.json")) for c in C for d in ("cuda", "cpu")}
allq = rd(P + "questions.csv"); Q = [q for q in allq if q["type"] not in ("none", "forbidden")]; g = clusters(Q)
docs = {d["doc_id"]: d for d in rd(P + "documents.csv")}; style = {r["question_id"]: r["style"] for r in rd(P + "question_styles.csv")}
ev = {q: {x for l in v for x in l} for q, v in json.load(open(P + "evidence.json")).items()}
fname = {}
for l in open("chunks-512-256-fixed-ocr.jsonl", encoding="utf-8"):
    r = json.loads(l); fname[r["chunk_id"]] = r["file_name"]
STY = {"std": "viết chuẩn", "genz": "teencode/gen Z", "typo": "sai chính tả", "nodia": "không dấu"}
wb = xlsxwriter.Workbook("ket-qua-rq5-phan1.xlsx")
f = lambda **k: wb.add_format({"font_name": "Arial", "font_size": 10, "valign": "top", **k})
T, H, X, W = f(bold=True, font_size=14), f(bold=True, bg_color="#1F4E45", font_color="white", text_wrap=True, border=1), f(), f(text_wrap=True)
N3, N2, N1, N0, SG, IN = f(num_format="0.000"), f(num_format="0.00"), f(num_format="0.0"), f(num_format="#,##0"), f(num_format="+0.000;-0.000;0.000"), f(num_format="0")
def sheet(name, title, note, head, widths, freeze=(4, 1)):
    s = wb.add_worksheet(name); s.write(0, 0, title, T); s.write(1, 0, note, X)
    for i, h in enumerate(head): s.write(3, i, h, H)
    for i, w in enumerate(widths): s.set_column(i, i, w)
    s.set_row(3, 45); s.freeze_panes(*freeze); s.set_landscape(); s.fit_to_pages(1, 0); return s
def put(s, r, vals, fm):
    for i, (v, k) in enumerate(zip(vals, fm)): s.write(r, i, "" if v is None else v, k)
first, last = 4, 3 + len(Q); base = 6; where = {(c, m): base + i * len(C) + j for i, m in enumerate(M) for j, c in enumerate(C)}
rng = lambda c, m: "'Từng câu'!" + xl_range(first, where[c, m], last, where[c, m])
avg = lambda c, m, ids: float(np.mean([S["per_question"][c + "-cuda"][i][m] for i in ids]))
ids = [q["question_id"] for q in Q]

s = sheet("Tổng hợp", "RQ5 phần 1: 7 cấu hình tìm kiếm", "Chất lượng: 85 câu có đáp án. GPU: RTX 2060, 100 câu. CPU: i5-12400F, 4 luồng, 10 câu. Thời gian chưa gồm mạng, database và LLM.",
          ["Mã", "Model tìm (embedding)", "Model xếp hạng lại (reranker)"] + MN + ["GPU giây/câu (median)", "GPU giây/câu (p95)", "CPU giây/câu (median)", "CPU giây/câu (p95)", "VRAM đỉnh khi hỏi (MB)", "Số cặp rerank/câu", "Chỉ mục (MB)", "Mã hóa kho trên GPU (giây)", "Tham số (triệu)"],
          [6, 25, 25] + [10] * 4 + [12] * 9, (4, 3))
for r, c in enumerate(C, 4):
    a, b = meta[c, "cuda"], meta[c, "cpu"]; put(s, r, [c, *NAME[c]], [X] * 3)
    for i, m in enumerate(M): s.write_formula(r, 3 + i, f"=AVERAGE({rng(c, m)})", N3, avg(c, m, ids))
    v = [a["time"]["total"]["median_ms"] / 1000, a["time"]["total"]["p95_ms"] / 1000, b["time"]["total"]["median_ms"] / 1000, b["time"]["total"]["p95_ms"] / 1000, a["peak_gpu_mb_query"], a["pairs_per_question"], a["index"]["index_fp16_mb"], a["index"]["encode_s"], a["params_m"]]
    for i, (x, k) in enumerate(zip(v, [N3, N3, N2, N2, N0, N0, N2, N1, N1])): s.write(r, 7 + i, x, k)
s.conditional_format(4, 3, 10, 3, {"type": "data_bar", "bar_color": "#9CCBB8", "bar_solid": True})

s = sheet("So sánh có CI", "Hiệu nDCG@10 và các chỉ số khác, CI 95%", "Bootstrap theo cặp, 10.000 lần, gom cụm theo tài liệu. CI chứa 0 nghĩa là chưa đủ dữ liệu để kết luận, không có nghĩa là hai bên ngang nhau.",
          ["So sánh", "Chỉ số", "Bên trái", "Bên phải", "Hiệu", "CI thấp", "CI cao", "CI chứa 0?", "Số câu trái hơn", "Số câu phải hơn", "Bằng nhau"], [12, 11] + [10] * 9, (4, 2))
r = 4
for a, b in [("D", "S0")] + [(c, "S0") for c in C if c not in ("S0", "D")] + [("B", c) for c in C if c not in ("B", "S0")]:
    for m, n in zip(M, MN):
        x, y = [[S["per_question"][k + "-cuda"][i][m] for i in ids] for k in (a, b)]; d = [p - q for p, q in zip(x, y)]; lo, hi = bootstrap(d, g)
        put(s, r, [f"{a} − {b}", n], [X, X])
        s.write_formula(r, 2, f"=AVERAGE({rng(a, m)})", N3, float(np.mean(x))); s.write_formula(r, 3, f"=AVERAGE({rng(b, m)})", N3, float(np.mean(y)))
        s.write_formula(r, 4, f"={cell(r, 2)}-{cell(r, 3)}", SG, float(np.mean(d))); s.write(r, 5, lo, SG); s.write(r, 6, hi, SG)
        s.write_formula(r, 7, f'=IF(AND({cell(r, 5)}<=0,{cell(r, 6)}>=0),"có","không")', X, "có" if lo <= 0 <= hi else "không")
        put_ = [sum(z > 1e-9 for z in d), sum(z < -1e-9 for z in d), sum(abs(z) <= 1e-9 for z in d)]
        for i, v in enumerate(put_): s.write(r, 8 + i, v, IN)
        r += 1
s.autofilter(3, 0, r - 1, 10)

scan = lambda q: "scan/ảnh" if any(docs[d]["kind"] != "text" for d in q["doc_ids"].split(";")) else "file có chữ"
groups = [("Loại file", "file có chữ", lambda q: scan(q) == "file có chữ"), ("Loại file", "scan/ảnh", lambda q: scan(q) == "scan/ảnh"),
          ("Cách viết", "viết chuẩn", lambda q: style[q["question_id"]] == "std"), ("Cách viết", "teencode, sai chính tả, không dấu", lambda q: style[q["question_id"]] != "std")]
s = sheet("Theo nhóm câu", "Điểm theo nhóm câu hỏi", "Nhóm nhỏ nên chỉ để tham khảo, không dùng để kết luận cấu hình nào hơn.", ["Chia theo", "Nhóm", "Số câu", "Chỉ số"] + C, [12, 32, 8, 11] + [9] * 7, (4, 4))
r = 4
for kind, label, test in groups:
    k = [q["question_id"] for q in Q if test(q)]
    for m, n in zip(M, MN): put(s, r, [kind, label, len(k), n] + [avg(c, m, k) for c in C], [X, X, IN, X] + [N3] * 7); r += 1

s = sheet("Phần cứng chi tiết", "Thời gian từng bước (ms mỗi câu)", "GPU chạy FP16 trên 100 câu; CPU chạy FP32, 4 luồng, trên 10 câu đầu.", ["Mã", "Máy", "Số câu"] + [f"{n} ({p})" for n in ("Tổng", "Mã hóa câu hỏi", "Tìm", "Rerank") for p in ("median", "p95")], [6, 26, 8] + [12] * 8, (4, 2))
r = 4
for d in ("cuda", "cpu"):
    for c in C:
        t = meta[c, d]; put(s, r, [c, t["machine"].replace("CPU, 4 threads", "CPU i5-12400F, 4 luồng"), t["questions"]] + [t["time"][k][p] for k in ("total", "embed", "search", "rerank") for p in ("median_ms", "p95_ms")], [X, X, IN] + [f(num_format="#,##0.0")] * 8); r += 1

s = sheet("Từng câu", "Điểm từng câu, 85 câu có đáp án", "Bảng Tổng hợp tính trung bình trực tiếp từ các cột này.", ["Câu", "Câu hỏi", "Đáp án", "Loại", "Cách viết", "Loại file"] + [f"{n}\n{c}" for n in MN for c in C], [7, 48, 40, 11, 15, 12] + [9] * 28, (4, 2))
for r, q in enumerate(Q, 4):
    i = q["question_id"]; put(s, r, [i, q["question"], q["reference_answer"], q["type"], STY[style[i]], scan(q)], [X, W, W, X, X, X])
    for (c, m), k in where.items(): s.write(r, k, S["per_question"][c + "-cuda"][i][m], N3 if m in ("ndcg@10", "recall@30") else IN)
s.autofilter(3, 0, last, base + 27)

s = sheet("Top 10 từng câu", "Đoạn mỗi cấu hình tìm ra, hạng 1 đến 10, đủ 100 câu", "Có bằng chứng = đoạn chứa trích đoạn đã duyệt. 15 câu không có đáp án hoặc bị chặn quyền không tính điểm.", ["Câu", "Loại", "Cấu hình", "Hạng", "Mã đoạn", "File", "Có bằng chứng"], [7, 11, 10, 7, 12, 55, 14], (4, 0))
r = 4; ty = {q["question_id"]: q["type"] for q in allq}; run = {c: {x["question_id"]: x["ranked"] for x in map(json.loads, open(f"run/real/{c}-cuda.jsonl"))} for c in C}
for q in allq:
    i = q["question_id"]
    for c in C:
        for k, (x, _) in enumerate(run[c][i][:10], 1): put(s, r, [i, ty[i], c, k, x, fname[x], ("có" if x in ev[i] else "không") if i in ev else "không tính"], [X, X, X, IN, X, X, X]); r += 1
s.autofilter(3, 0, r - 1, 6)

s = wb.add_worksheet("Ghi chú"); s.set_column(0, 0, 24); s.set_column(1, 1, 110); s.write(0, 0, "Ghi chú", T)
for r, (a, b) in enumerate([("nDCG@10 (chính)", "Đoạn chứa bằng chứng nằm càng cao trong top 10 thì điểm càng cao."), ("FE@5", "Top 5 có đủ mọi trích đoạn bằng chứng của câu hỏi hay không."), ("hit@1", "Đoạn đứng đầu có chứa bằng chứng hay không."), ("recall@30", "Tỷ lệ đoạn bằng chứng nằm trong top 30."),
    ("Cách chấm", "Đoạn chứa trích đoạn bằng chứng đã duyệt = 1, đoạn khác = 0, giống Zalo Legal. Không chấm tay từng đoạn."), ("Đổi cách chấm", "Đổi ngày 23/12/2026, sau khi chạy nhưng trước khi tính điểm (commit 82913805)."),
    ("Hạn chế 1", "Đoạn khác cũng chứa đáp án nhưng không phải bằng chứng đã chọn vẫn bị tính 0."), ("Hạn chế 2", "Không có kappa cho độ liên quan của từng đoạn."), ("Hạn chế 3", "Chỉ 85 câu tính điểm, nên khó thấy chênh lệch nhỏ."), ("Hạn chế 4", "CPU chỉ đo 10 câu, p95 trên 10 câu chỉ để tham khảo."),
    ("Dự đoán trước khi chạy", "D hơn S0 ở nDCG@10. Kết quả: hiệu +0,023, CI 95% từ −0,051 đến 0,090, chưa xác nhận được."), ("Luật chọn cấu hình", "Lấy nDCG@10 cao nhất; nếu CI của hiệu với một cấu hình nhanh hơn chứa 0 thì lấy cái nhanh hơn. Theo luật này là C."),
    ("Dữ liệu", f"100 tài liệu, {len(fname):,} đoạn (512 token, gối 256), 100 câu hỏi, seed 42, code main bd9dde3f.".replace(",147", ".147"))], 2): s.write(r, 0, a, f(bold=True)); s.write(r, 1, b, W)
wb.close()
