"""ket-qua-rq5.md: part 1 (ket-qua-rq5-phan1.md) plus the rewrite part. Reads run/real, run/real-rewrite and, when present, run/vps/out-{off,on}."""
import csv, json, os, statistics as st
C = ["B", "C", "E", "D", "S0", "F", "G"]; D = json.load(open("run/real-rewrite/rewrite-vs-off.json"))
meta = lambda f, c, d: json.load(open(p))["time"]["total"] if os.path.exists(p := f"{f}/{c}-{d}.meta.json") else None
sec = lambda t, k="median_ms": "đang đo" if t is None else f"{t[k] / 1000:.2f}"
sg = lambda x: f"{x:+.3f}".replace("-", "−")
def table(head, body): return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + ["| " + " | ".join(r) + " |" for r in body]) + "\n"
def quality(group): return table(["Mã", "nDCG@10 tắt → bật", "Hiệu", "CI 95%", "CI chứa 0?", "Câu tốt hơn / kém hơn", "FE@5", "hit@1", "recall@30"],
    [[f"**{c}**", f"{(r := D[c][group + ' ndcg@10'])['off']:.3f} → {r['on']:.3f}", sg(r["diff"]), f"[{sg(r['ci95'][0])}; {sg(r['ci95'][1])}]", "có" if r["ci95"][0] <= 0 <= r["ci95"][1] else "không", f"{r['better']} / {r['worse']}"]
     + [f"{D[c][f'{group} {m}']['off']:.3f} → {D[c][f'{group} {m}']['on']:.3f}" for m in ("fe@5", "hit@1", "recall@30")] for c in C])
W = list(csv.DictReader(open("run/questions-rewritten.csv", encoding="utf-8"))); ms = sorted(int(r["llm_ms"]) for r in W)
split = [r["question_id"] for r in W if len(json.loads(r["queries"])) > 1]; changed = sum(json.loads(r["queries"]) != [r["question"]] for r in W)
speed = [[f"**{c}**"] + [f(meta(folder, c, d)) for d, pair in (("cuda", ("run/real", "run/real-rewrite")), ("cpu", ("run/real", "run/real-rewrite")), ("cpu", ("run/vps/out-off", "run/vps/out-on"))) for folder in pair for f in (sec,)] for c in C]
p95 = [[f"**{c}**"] + [sec(meta(folder, c, d), "p95_ms") for d, pair in (("cuda", ("run/real", "run/real-rewrite")), ("cpu", ("run/real", "run/real-rewrite")), ("cpu", ("run/vps/out-off", "run/vps/out-on"))) for folder in pair] for c in C]
head = ["Mã", "GPU nhà, tắt", "GPU nhà, bật", "CPU nhà, tắt", "CPU nhà, bật", "CPU VPS, tắt", "CPU VPS, bật"]
o = ["\n---\n\n# RQ5 phần 2: bước rewrite, tắt và bật\n", f"LLM viết lại câu hỏi trước khi tìm, theo chỉ dẫn mặc định của `main` ở `bd9dde3f`, model `{W[0]['model']}`, temperature 0. Mỗi câu viết lại **một lần**, cả 7 cấu hình dùng chung. {changed}/100 câu bị đổi chữ, {len(split)} câu bị tách làm hai và tìm hai lần ({', '.join(split)}).\n",
"## Tất cả 85 câu có đáp án\n", quality("all"), "## 35 câu teencode, sai chính tả, không dấu\n", quality("chat"), "## 50 câu viết chuẩn\n", quality("standard"),
"## Thời gian tìm mỗi câu (giây, median)\n", "Chưa gồm mạng, database và LLM. GPU đo 100 câu, CPU nhà và CPU VPS 10 câu. CPU nhà: i5-12400F, 4 luồng. VPS: 6 vCPU AMD EPYC, 5 luồng như production, web vẫn chạy cùng lúc.\n", table(head, speed), "**p95:**\n", table(head, p95),
f"**Thời gian LLM viết lại, cộng thêm vào mỗi câu:** median {st.median(ms) / 1000:.2f} giây, p95 {ms[94] / 1000:.2f} giây, gọi từ máy nhà.\n",
"## Hạn chế của phần 2\n", "- Thiết kế sau khi đã xem điểm phần 1 trên cùng bộ câu hỏi, nên chỉ mang tính thăm dò.", "- Có 7 phép so, nên một CI lẻ không chứa 0 chưa đủ để kết luận chắc.", "- Mỗi câu chỉ viết lại một lần. Lần khác LLM có thể viết hơi khác.", "- 10 câu đo CPU không có câu nào bị tách làm hai.",
"- Chỉ dẫn rewrite mới hơn trên `main` (`51c0064a`) không được dùng, vì có thêm `bn` và `r`, hai chữ có trong đề RQ5.\n"]
open("ket-qua-rq5.md", "w", encoding="utf-8").write(open("ket-qua-rq5-phan1.md", encoding="utf-8").read() + "\n".join(o))
