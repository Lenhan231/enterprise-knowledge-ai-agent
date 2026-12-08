# RQ2 — Sinh câu trả lời với gold context

## Mở đúng phần cần dùng

- [Hướng dẫn chạy](RUNBOOK.md), [runner](runner/), [đánh giá](eval/) và [mô tả dữ liệu](data/DATA_CARD.md).

## Kiểm thử LLM judge

- [Notebook pilot 3 judge](judge-pilot/rq2-judge-pilot.ipynb) và [bộ 50 ca](judge-pilot/holdout50.jsonl).
- [Rubric và bộ chấm Python](eval/judge_validation/README.md).
- Pilot chỉ đối chiếu với phiếu Nhân, không phải kết quả chính thức của RQ2.

**Trạng thái: chưa chạy trên gói v2.** Mỗi model được đánh giá trên cùng prompt gold context trước và sau khi gắn adapter SFT. Giữ nguyên định dạng đầu ra và giải mã greedy giữa hai lượt. Test split được đóng băng và không dùng trong huấn luyện, chọn cấu hình hay đánh giá validation.

| Model | Cách nạp | Notebook |
|---|---|---|
| Qwen3.5-4B | FP16 | [rq23_sft_qwen.ipynb](sft-preflight/rq23_sft_qwen.ipynb) |
| Gemma-4-E4B-it | NF4 4-bit, tính toán FP16 | [rq23_sft_gemma.ipynb](sft-preflight/rq23_sft_gemma.ipynb) |

Cả hai dùng LoRA `r=8`, `alpha=16`, `dropout=0.05`, 3 epoch và learning rate `5e-5` ở chế độ full. Gói dữ liệu v2 gồm 194 mẫu train gốc, 155 biến thể lỗi gõ chỉ dùng cho train và 42 mẫu validation. Bật `TRAIN_WITH_TYPOS` dùng 349 mẫu train.

1. **Probe.** Kiểm tra checksum, split và độ dài token. Train một bước trên mỗi mẫu trong hai mẫu train dài nhất. So sánh trước và sau SFT trên hai prompt validation dài nhất.
2. **Full.** Train đủ 3 epoch và đánh giá trước/sau trên cả 42 mẫu validation với gold context.

Dữ liệu huấn luyện, nhãn đánh giá, đáp án tham chiếu và dự đoán được lưu riêng tư. [Hướng dẫn notebook](sft-preflight/README.md)
