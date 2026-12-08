# Kiểm định 3 judge RQ2 trên 50 ca

Đây là bộ kiểm tra judge trên H01–H50, không phải tập validation của Qwen. Kết quả kiểm judge không phải điểm Base/Fine-tuned.

## File cần mở

| File | Dùng để làm gì |
|---|---|
| [Notebook Kaggle](rq2-judge-eval50.ipynb) và [runner](judge_eval50.py) | Chạy từng judge và đối chiếu với phiếu người. |
| [50 ca](holdout50.jsonl) và [rubric 0/1/2](rubric.md) | Câu hỏi, đáp án chuẩn và câu cần chấm. Bốn tiêu chí: độ đúng so với đáp án, liên quan, đủ ý và rõ ràng. Không chấm citation. |
| [Prompt mới](judge_prompt.md) | Một ví dụ đầy đủ từ câu hỏi đến JSON đầu ra. Bản trình bày này chưa chạy thử trên Kaggle. |
| [Phiếu người và cách gộp](human_labels/README.md) | Sáu phiếu gốc, phiếu gộp và mức đồng thuận. |
| [So điểm đã có](judge.py) | Đối chiếu file điểm với nhãn người mà không cần chạy lại model. |

## Kết quả nào dùng phiếu nào?

Bản thử trước chỉ thêm ví dụ cấu trúc JSON: Hermes trả đúng định dạng ở 7/7 ca từng lỗi. Chưa kiểm bản prompt minh họa đầy đủ ở trên.

Lượt Kaggle 50 ca đã chạy dùng [phiếu gộp ba người ở commit đã ghim](https://github.com/Lenhan231/enterprise-knowledge-ai-agent/blob/714305fa3aa6ea8f53338c22859c5346083c5000/artifacts/trunglam/rq2/eval/judge_validation/human_labels/rq2-nhan-gop-50-ca.csv) và prompt cũ. Bộ ba chỉ phát hiện 3/20 ca sai theo phiếu cũ; chưa đánh giá lại theo phiếu sáu người và chưa dùng bộ ba để chấm Base/Fine-tuned.

Judge chỉ xem câu hỏi, đáp án chuẩn và câu cần chấm. Đầu ra sai định dạng vẫn tính trong mẫu số 50. Điểm gộp của ba judge là trung vị nếu cả ba đầu ra hợp lệ. Không chỉnh judge theo 50 ca rồi dùng lại chính bộ đó để tuyên bố kiểm định độc lập.
