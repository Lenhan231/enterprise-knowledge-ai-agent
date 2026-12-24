"""RQ5 part 1 results as Markdown, read from the checked workbook made by export.py."""
import openpyxl, warnings
warnings.filterwarnings("ignore")
v = openpyxl.load_workbook("ket-qua-rq5-phan1.xlsx", data_only=True)
rows = lambda n: [list(r) for r in v[n].iter_rows(min_row=5, values_only=True)]
n = lambda x, d=3: "–" if x in (None, "") else f"{x:.{d}f}"
sg = lambda x: f"{x:+.3f}".replace("-", "−")
def table(head, body): return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + ["| " + " | ".join(str(x).replace("|", "\\|").replace("\n", " ") for x in r) + " |" for r in body]) + "\n"
R, D, G, H, Q = (rows(k) for k in ("Tổng hợp", "So sánh có CI", "Theo nhóm câu", "Phần cứng chi tiết", "Từng câu"))
codes = [r[0] for r in R]; best = [max(r[k] for r in R) for k in range(3, 7)]
o = ["# RQ5 phần 1: kết quả 7 cấu hình tìm kiếm\n", "Chạy ngày 23/12/2026. 100 tài liệu, 3147 đoạn (512 token, gối 256), 100 câu hỏi, seed 42, code `main` ở commit `bd9dde3f`.\n",
"## Kết luận ngắn\n", "- **B cao nhất** (nDCG@10 0.736), **C đứng thứ hai** (0.698).", "- **D hơn S0 0.023**, nhưng CI 95% là −0.051 đến 0.090, có chứa 0. Dự đoán \"D hơn S0\" **chưa được xác nhận**.",
"- **Theo luật trong README thì chọn C:** hiệu B − C có CI chứa 0 và C nhanh hơn B khoảng 3.5 lần trên GPU, gần 10 lần trên CPU. Chọn vì tốc độ, không có nghĩa C ngang B. Nhóm chưa chốt.\n",
"## Bảng chính\n", table(["Mã", "Model tìm", "Model xếp hạng lại", "nDCG@10", "FE@5", "hit@1", "recall@30", "GPU giây/câu", "CPU giây/câu", "VRAM (MB)"],
 [[f"**{r[0]}**", r[1], r[2]] + [f"**{n(x)}**" if x == b else n(x) for x, b in zip(r[3:7], best)] + [n(r[7], 2), n(r[9], 2), r[11]] for r in R]),
"- Chất lượng tính trên 85 câu có đáp án. Số in đậm là cao nhất cột.", "- GPU: RTX 2060, 100 câu. CPU: i5-12400F, 4 luồng, 10 câu. Thời gian là median, chưa gồm mạng, database và LLM.",
"- **nDCG@10** (chính): đoạn có bằng chứng nằm càng cao trong top 10 thì điểm càng cao. **FE@5**: top 5 có đủ mọi bằng chứng không. **hit@1**: đoạn đầu tiên có bằng chứng không. **recall@30**: tỷ lệ đoạn bằng chứng nằm trong top 30.\n",
"## Chênh lệch, CI 95%\n", "Bootstrap theo cặp, 10000 lần, gom cụm theo tài liệu. CI chứa 0 nghĩa là chưa đủ để kết luận, không có nghĩa là hai bên ngang nhau.\n",
table(["So sánh", "Chỉ số", "Hiệu", "CI 95%", "CI chứa 0?", "Câu trái hơn / phải hơn / bằng"], [[r[0], r[1], sg(r[4]), f"[{sg(r[5])}; {sg(r[6])}]", r[7], f"{r[8]} / {r[9]} / {r[10]}"] for r in D]),
"## Theo nhóm câu hỏi\n", "Nhóm nhỏ nên chỉ để tham khảo.\n", table(["Nhóm", "Số câu", "Chỉ số"] + codes, [[r[1], r[2], r[3]] + [n(x) for x in r[4:]] for r in G]),
"## Phần cứng chi tiết\n", "Thời gian tính bằng ms mỗi câu, ghi median / p95.\n", table(["Mã", "Máy", "Tổng", "Mã hóa câu hỏi", "Tìm", "Xếp hạng lại"], [[r[0], r[1]] + [f"{r[k]:.1f} / {r[k + 1]:.1f}" for k in (3, 5, 7, 9)] for r in H]),
table(["Mã", "VRAM đỉnh (MB)", "Số cặp xếp hạng lại/câu", "Chỉ mục (MB)", "Mã hóa kho trên GPU (giây)", "Tham số (triệu)"], [[r[0], r[11], f"{r[12]:.0f}", n(r[13], 2), n(r[14], 1), n(r[15], 1)] for r in R]),
"## Cách chấm và hạn chế\n", "- Đoạn chứa trích đoạn bằng chứng đã duyệt = 1, đoạn khác = 0, giống Zalo Legal. Không chấm tay từng đoạn.", "- Đổi sang cách này **sau khi chạy nhưng trước khi tính điểm** (commit `82913805`).",
"- Đoạn khác cũng chứa đáp án nhưng không phải bằng chứng đã chọn vẫn bị tính 0.", "- Không có kappa cho độ liên quan của từng đoạn.", "- Chỉ 85 câu tính điểm nên khó thấy chênh lệch nhỏ. CPU chỉ đo 10 câu.", "- S0 dùng e5-base, D dùng e5-small, nên hai bên khác cả cỡ model chứ không chỉ khác fine-tune.\n",
"## nDCG@10 từng câu\n", table(["Câu", "Câu hỏi", "Loại", "Cách viết"] + codes, [[r[0], r[1], r[3], r[4]] + [n(x, 2) for x in r[6:13]] for r in Q])]
open("ket-qua-rq5-phan1.md", "w", encoding="utf-8").write("\n".join(o))
