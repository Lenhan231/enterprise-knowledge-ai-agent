# Kiểm định 3 judge RQ2 trên 50 ca

Đây là bộ kiểm tra judge trên H01–H50, không phải tập validation của Qwen. Kết quả kiểm judge không phải điểm Base/Fine-tuned.

## File cần mở

| File | Dùng để làm gì |
|---|---|
| [Notebook Kaggle](rq2-judge-eval50.ipynb) và [runner](judge_eval50.py) | Chạy từng judge và đối chiếu với phiếu người. |
| [50 ca](holdout50.jsonl) và [rubric 0/1/2](rubric.md) | Câu hỏi, đáp án chuẩn và câu cần chấm. Bốn tiêu chí: độ đúng so với đáp án, liên quan, đủ ý và rõ ràng. Không chấm citation. |
| [Prompt mới](judge_prompt.md) | Rubric dạng JSON, mỗi tiêu chí có khóa `0`, `1`, `2`. Đầu ra chỉ có bốn điểm, không có `reasons`. |
| [Phiếu người và cách gộp](human_labels/README.md) | Tám phiếu gốc, phiếu gộp và mức đồng thuận. |

## Kết quả nào dùng phiếu nào?

Notebook trên GitHub đã ghim prompt và runner mới, ghi sang thư mục kết quả riêng. Bản kết hợp rubric JSON và quy tắc đầu ra in đậm chưa chạy trên Kaggle. Lần thử Hermes 7/7 trước đó vẫn dùng `reasons`, không phải kết quả của bản này.

Lượt Kaggle 50 ca đã chạy dùng [phiếu gộp ba người ở commit đã ghim](https://github.com/Lenhan231/enterprise-knowledge-ai-agent/blob/714305fa3aa6ea8f53338c22859c5346083c5000/artifacts/trunglam/rq2/eval/judge_validation/human_labels/rq2-nhan-gop-50-ca.csv) và prompt cũ. Bộ ba chỉ phát hiện 3/20 ca sai theo phiếu cũ; lượt đối chiếu sau dùng phiếu sáu người. Chưa đối chiếu đầu ra judge với phiếu gộp tám người và chưa dùng bộ ba để chấm Base/Fine-tuned.

Judge chỉ xem câu hỏi, đáp án chuẩn và câu cần chấm. Đầu ra sai định dạng vẫn tính trong mẫu số 50. Điểm gộp của ba judge là trung vị nếu cả ba đầu ra hợp lệ. Không chỉnh judge theo 50 ca rồi dùng lại chính bộ đó để tuyên bố kiểm định độc lập.
