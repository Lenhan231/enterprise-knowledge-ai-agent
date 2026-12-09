# Kiểm định judge RQ2 trên 50 ca

H01–H50 là bộ **chọn judge**, không phải tập validation của Qwen và không phải kết quả so sánh Base với Fine-tuned.

- [Vì sao chọn ba judge](JUDGE_SELECTION.md)
- [Kết quả CSV](results/) · [Bảng tổng hợp](results/summary.csv)
- [50 ca](holdout50.jsonl) · [rubric 0/1/2](rubric.md) · [phiếu gộp và cách tính](human_labels/README.md)
- [Prompt v5](judge_prompt.md) · [runner gốc](judge_eval50.py) · [notebook Kaggle gốc](rq2-judge-eval50.ipynb). Notebook này chứa các cấu hình lịch sử, không phải notebook chạy sẵn bộ ba mới.

## Đã thử những model nào?

Các lượt 50 ca v5 dùng cùng câu hỏi, đáp án chuẩn, câu cần chấm và cùng bốn tiêu chí: độ đúng, liên quan, đủ ý, rõ ràng. Judge không thấy phiếu người. Sau khi chạy, các điểm được đối chiếu với phiếu gộp tám người. Ô khớp là điểm bằng đúng nhãn 0/1/2; lỗi định dạng không tính là khớp nhưng vẫn nằm trong mẫu số 200 (50 ca × 4 tiêu chí). Không chấm citation.

| Model | Ca hợp lệ / đã thử | Ô khớp / 200 | Bắt đúng ca có độ đúng = 0 | Gắn nhầm 0 vào ca không phải 0 | Trạng thái |
|---|---:|---:|---:|---:|---|
| Gemma SEA-LION v3 9B IT | 50/50 | 162 | 13/18 | 1/32 | Judge chính |
| Ministral 3 8B Instruct 2512 BF16 | 50/50 | 147 | 18/18 | 10/32 | Rà ca sai nghiêm trọng |
| Llama SEA-LION v3 8B IT | 50/50 | 138 | 7/18 | 1/32 | Rà độ liên quan |
| Mistral 7B Instruct v0.3 | 50/50 | 124 | 13/18 | 7/32 | Đối chứng |
| Sailor2 8B Chat | 30/50 | 92 | 1/18 | 0/32 | Đối chứng; 20 đầu ra lỗi, có gốc Qwen |
| Qwen2.5 7B Instruct | 50/50 | 140 | 12/18 | 1/32 | Lượt lịch sử, không xét chọn |

Vậy có **5 model chạy đủ 50 ca sau khi bỏ Qwen2.5-7B khỏi vòng chọn**. Sailor2 có gốc Qwen, chỉ dùng để đối chiếu, không xem là một họ model độc lập. Số báo nhầm của Sailor2 không phải bằng chứng model ít báo nhầm: các ca không đọc được JSON không thể được tính là báo nhầm hay báo đúng.

### Sàng lọc và các lượt lịch sử

| Model | Mốc đã xác minh |
|---|---|
| Llama3 ViettelSolutions 8B | Pilot 1/8 JSON hợp lệ. 7 ca có nội dung thừa sau JSON (`Extra data`); dừng theo ngưỡng 6/8 đã đặt cho lượt này. Không có điểm 50 ca. |
| SeaLLMs v3 7B | Pilot 0/8 hợp lệ: 7 lỗi parse, 1 sai khóa. Không có điểm 50 ca. |
| Aya Expanse 8B, Vistral 7B Chat | Bị chặn truy cập trọng số (HTTP 401); chưa chấm ca nào. Không đánh giá chất lượng từ lỗi tải. |
| Phi-4 Mini, Hermes 3 Llama 3.2 3B | Đã thử với cấu hình/prompt lịch sử khác; không đưa điểm cũ vào bảng v5. Lượt Hermes 7/7 còn trường `reasons`. |
| SmolLM3 3B | Pilot cũ sinh JSON lỗi; không có điểm 50 ca v5. |

Lượt đầu của Ministral và Viettel dừng trước ca đầu vì thiếu `bitsandbytes` tương thích; sau khi cài 0.48.2, Ministral hoàn thành và Viettel hoàn tất pilot. Các lượt trước v5 từng dùng phiếu gộp ba hoặc sáu người; không so điểm trực tiếp với bảng trên.

## Đối chiếu và tái lập

- Trường đầu ra: `factual_accuracy`, `relevance`, `completeness`, `clarity`. Parser nhận một object hợp lệ với đúng bốn khóa, mỗi giá trị là số nguyên 0–2; chấp nhận một khối code fence bao ngoài.
- [Ca chạy đã ghim](https://github.com/Lenhan231/enterprise-knowledge-ai-agent/blob/714305fa3aa6ea8f53338c22859c5346083c5000/artifacts/trunglam/rq2/judge-pilot/holdout50.jsonl) · [prompt và runner v5 đã ghim](https://github.com/Lenhan231/enterprise-knowledge-ai-agent/tree/da5c6fedfbdb2d5d2f3327d49c39484a47b4c924/artifacts/trunglam/rq2/eval/judge_validation) · [phiếu gộp tám người dùng để tính bảng](https://github.com/Lenhan231/enterprise-knowledge-ai-agent/blob/7aa7920aca3a57ac4ae30b5444923878dffa6fbb/artifacts/trunglam/rq2/eval/judge_validation/human_labels/rq2-nhan-gop-8-nguoi-50-ca.csv).
- Cấu hình v5: một GPU mỗi lượt, NF4/FP16, greedy, tối đa 384 token mới và 65 giây/câu. Viettel không có chat template trong tokenizer, nên pilot dùng cùng rubric và dữ liệu dưới dạng văn bản trực tiếp. Ministral dùng loader của checkpoint đa phương thức nhưng chỉ nhận văn bản.
- CSV từng ca gồm điểm số của những lượt còn xác minh được bản ghi. Với các phiên cũ không còn bản ghi từng ca, chỉ lưu số tổng hợp đã xác minh. Không điền hoặc suy ngược điểm từng ca.
