# RQ2 — Chất lượng câu trả lời khi có ngữ cảnh vàng

**Câu hỏi nghiên cứu:** Khi nhận cùng câu hỏi, đoạn nguồn đúng và prompt, bản fine-tuned có trả lời tốt hơn model gốc không? RQ2 không đo retrieval, và không chấm điểm citation.

- **Đầu vào model:** câu hỏi và ngữ cảnh vàng. **Đầu ra:** câu trả lời có `[S#]` như production; `[S#]` được cắt trước khi chấm. Đáp án mẫu dùng khi train và khi chấm, không đưa cho model lúc sinh câu trả lời validation.
- **Bốn tiêu chí:** độ đúng so với đáp án chuẩn, liên quan, đủ ý và rõ ràng. Mỗi tiêu chí chấm 0/1/2 theo [rubric](eval/judge_validation/rubric.md).
- **Không chấm:** có trích dẫn hay không, trích đúng nguồn hay không, hoặc mức bám nguồn. Judge chỉ thấy câu hỏi, đáp án chuẩn và câu cần chấm; không được xem các đoạn nguồn.

## Mở đúng phần cần dùng

1. [Quy trình thực nghiệm](RUNBOOK.md): khóa dữ liệu và prompt, sinh Base/Fine-tuned, rồi mới chấm.
2. [Chọn judge và quy trình chấm](eval/judge_validation/JUDGE_SELECTION.md) · [nhật ký kiểm định](eval/judge_validation/README.md) trên 50 ca mô phỏng. Đây không phải điểm RQ2.
3. [Notebook Kaggle để kiểm judge](eval/judge_validation/rq2-judge-eval50.ipynb) · [50 ca](eval/judge_validation/holdout50.jsonl) · [phiếu người và phiếu gộp](eval/judge_validation/human_labels/).

[Notebook preflight cũ](https://github.com/Lenhan231/enterprise-knowledge-ai-agent/blob/de8812a91a26b4190d88db50e8ddf1ee4956cc91/artifacts/trunglam/rq2/sft-preflight/README.md) chỉ lưu trong lịch sử Git để tái lập. Không lấy bảng citation hoặc điểm từ lượt đó làm kết quả RQ2 hiện tại.
