"""ket-qua.md: the table of all nine configurations on top, and the paid API (V1, V2) as the last part. Replaces both in place."""
import json, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent / "dash"))
from data import E, K, P, Q, S, V, diff, meta, rows, scan, sty
import numpy as np
f, sg = (lambda x: f"{x:.3f}"), (lambda x: f"{x:+.3f}".replace("-", "−"))
mean = lambda c, w, m, keep=lambda i: True: float(np.mean([S[c, w][q["question_id"]][m] for q in Q if keep(q["question_id"])]))
ci = lambda d: [sg(d["diff"]), f"[{sg(d['lo'])}; {sg(d['hi'])}]", "có" if d["lo"] <= 0 <= d["hi"] else "không", f"{d['better']} / {d['worse']}"]
def table(head, body): return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + ["| " + " | ".join(r) + " |" for r in body]) + "\n"
ALL, T, NAMES = V | {c: E[c] for c in "BCD"}, json.load(open(P / "results/voyage/tokens.json")), dict(zip(K, ("nDCG@10", "FE@5", "hit@1", "recall@30")))
e, r = T["voyage-4-large"], T["rerank-3"]; price = T["price_usd_per_million_24_dec_2026"]; per = r["typed_100_questions"] / 100
ms = lambda c, d, part: (lambda t: f"{t['median_ms']:.0f} / {t['p95_ms']:.0f}")(meta(d, c, "api")["time"][part])
groups = (("Viết chuẩn (50)", lambda i: sty[i] == "std"), ("Teencode, sai chính tả (35)", lambda i: sty[i] != "std"), ("File có chữ (60)", lambda i: not scan[i]), ("Scan, ảnh (25)", lambda i: scan[i]))
MARK = "\n---\n\n# RQ5 phần thêm: model trả phí của Voyage\n"
o = [MARK, "Đo ngày 24/12/2026, gọi API từ VPS. **V1** = `voyage-4-large` (1024 chiều). **V2** = V1 + `rerank-3`. Cùng 3147 đoạn, 100 câu hỏi, lấy 100 đoạn giữ 30, cùng cách chấm trên 85 câu. **Đo thêm sau khi đã biết điểm 7 cấu hình kia, nên chỉ để tham khảo.**\n",
"## Điểm, không rewrite → có rewrite\n", table(["Mã", "Model tìm", "Model xếp hạng lại"] + list(NAMES.values()), [[f"**{c}**", *ALL[c]] + [f"{f(mean(c, 'off', m))} → {f(mean(c, 'on', m))}" for m in K] for c in ALL]),
"## Chênh lệch, CI 95%\n", "Bootstrap theo cặp, 10000 lần, gom cụm theo tài liệu.\n",
table(["So sánh", "Rewrite", "Chỉ số", "Hiệu", "CI 95%", "CI chứa 0?", "Câu tốt hơn / kém hơn"], [[f"{a} − {b}", "có" if w == "on" else "không", NAMES[m]] + ci(diff((a, w), (b, w), m)) for a, b in (("V2", "V1"), ("V2", "B"), ("V2", "C"), ("V2", "D"), ("V1", "B"), ("V1", "C"), ("V1", "D")) for w in ("off", "on") for m in K]),
"**Bật rewrite trừ tắt rewrite:**\n", table(["Mã", "Chỉ số", "Hiệu", "CI 95%", "CI chứa 0?", "Câu tốt hơn / kém hơn"], [[c, NAMES[m]] + ci(diff((c, "on"), (c, "off"), m)) for c in V for m in K]),
"## nDCG@10 theo nhóm câu, không rewrite → có rewrite\n", table(["Nhóm"] + list(ALL), [[n] + [f"{f(mean(c, 'off', 'ndcg@10', k))} → {f(mean(c, 'on', 'ndcg@10', k))}" for c in ALL] for n, k in groups]),
"## Thời gian mỗi câu, ms, median / p95\n", table(["Mã", "Rewrite", "Tổng", "Mã hóa câu hỏi", "Tìm", "Xếp hạng lại"], [[c, n] + [ms(c, d, p) for p in ("total", "embed", "search", "rerank")] for c in V for n, d in (("không", "voyage"), ("có", "voyage-rewrite"))]),
"- Gồm đường mạng từ VPS tới Voyage. Bảy cấu hình kia chạy ngay trên máy, không qua mạng.", "- **Thời gian của V2 không so được:** key không gắn thẻ bị giới hạn, nên mỗi lần xếp hạng lại 30 đoạn phải chia làm hai lệnh 15 đoạn. Lúc chờ giới hạn không tính vào thời gian. Điểm vẫn so được.",
f"- Mã hóa cả kho: {meta('voyage', 'V1', 'api')['index']['encode_s']} giây tính riêng lúc gọi, không tính lúc chờ giới hạn. Vector cả kho {meta('voyage', 'V1', 'api')['index']['index_fp16_mb']} MB. Không biết VRAM và số tham số.\n",
"## Mã hóa cả kho 3147 đoạn\n", table(["Model", "Cấu hình", "GPU nhà (giây)", "CPU VPS (phút)", "Vector cả kho (MB)"], [[x["embedding"], used, f"{x['encode_s']:.1f}", f"{x['encode_vps_min']:.1f}", f"{x['index_mb']:.2f}"] for c, used in (("G", "G, D, E"), ("S0", "S0"), ("F", "F, C, B")) for x in rows if x["code"] == c]),
"CPU VPS: 5 luồng, 16 đoạn mỗi lượt, đo một lần cho mỗi model, web vẫn chạy.\n", "## Token\n", table(["Model", "Việc", "Token", "Giá nếu trả tiền"], [["voyage-4-large", "Cả kho + 100 câu hỏi", f"{e['corpus_and_100_questions']:,}", f"${e['corpus_and_100_questions'] / 1e6 * price['voyage-4-large']:.2f}"], ["rerank-3", "100 câu, không rewrite", f"{r['typed_100_questions']:,}", f"${r['typed_100_questions'] / 1e6 * price['rerank-3']:.2f}"], ["rerank-3", "100 câu, có rewrite", f"{r['rewritten_100_questions']:,}", f"${r['rewritten_100_questions'] / 1e6 * price['rerank-3']:.2f}"]]),
f"Khoảng {per:,.0f} token rerank mỗi câu, tức khoảng ${per * 1000 / 1e6 * price['rerank-3']:.2f} cho 1000 câu. Lần đo này nằm trong phần miễn phí của Voyage.\n",
"## Hạn chế của phần thêm\n", "- Tài liệu và câu hỏi phải gửi cho công ty khác. Kho RQ5 là tài liệu công khai nên đo được; tài liệu nội bộ thì phải cân nhắc.", "- `rerank-3` đọc nguyên đoạn. Các reranker kia chỉ đọc 512 token mỗi lần nên phải chia cửa sổ (MaxP).", "- Tài liệu có sẵn trên mạng, nên model của Voyage có thể đã thấy khi train.", "- Model gọi qua API có thể đổi mà không báo, nên chạy lại chưa chắc ra đúng số này.\n"]
cell = lambda x, d: "–" if x is None else f"{x:.{d}f}"
top = ["# RQ5: bảng chung 9 cấu hình\n", table(["Mã", "Model tìm", "Model xếp hạng lại"] + [f"{n}, không → có rewrite" for n in NAMES.values()] + ["GPU nhà (giây)", "CPU nhà (giây)", "VPS (giây)", "VRAM (MB)", "Mã hóa kho từ VPS (phút)", "Vector (MB)"],
    [[f"**{x['code']}**", x["embedding"], x["reranker"]] + [f"{f(x[f'all_{k}_off'])} → {f(x[f'all_{k}_on'])}" for k in K.values()] + [cell(x["gpu_off"], 2), cell(x["home_off"], 2), cell(x["vps_off"], 2), cell(x["vram_mb"], 0), cell(x["encode_vps_min"], 1), cell(x["index_mb"], 2)] for x in rows]),
"- **V1, V2 là model trả phí của Voyage, đo thêm sau khi đã biết điểm 7 cấu hình kia, nên chỉ để tham khảo** và không tham gia luật chọn cấu hình. Số giây của chúng có tính đường mạng; số giây của V2 không so được. Chi tiết ở phần cuối.", "- Dấu – là không đo được, vì model nằm trên máy của Voyage.\n", "---\n\n"]
old = open(P / "ket-qua.md", encoding="utf-8").read().split(MARK)[0]; old = old[old.index("# RQ5 phần 1"):]
open(P / "ket-qua.md", "w", encoding="utf-8").write("\n".join(top) + old.rstrip("\n") + "\n" + "\n".join(o))
