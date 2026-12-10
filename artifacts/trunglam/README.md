# Đánh giá Trung Lâm

Thư mục này chứa code, giao thức và kết quả của ba câu hỏi nghiên cứu (RQ) trên corpus website Trung Lâm. Ba RQ nối tiếp nhau: RQ1 chọn bộ truy hồi, RQ2 đo chất lượng sinh câu trả lời khi có ngữ cảnh vàng, RQ3 thay ngữ cảnh vàng bằng top-5 của bộ truy hồi RQ1 đã chọn.

| RQ | Câu hỏi | Trạng thái |
|---|---|---|
| [RQ1](rq1/README.md) | Phương pháp truy hồi nào đưa đủ bằng chứng vào top-5 nhiều nhất? | Xong, đóng băng 2026-12-09 |
| [RQ2](rq2/README.md) | Với cùng ngữ cảnh vàng, model nhỏ fine-tune (LoRA) có trả lời tốt hơn model gốc và model gốc + few-shot không? | Xong, kết quả cuối trên test 81 câu |
| [RQ3](rq3/README.md) | Khi thay ngữ cảnh vàng bằng top-5 truy hồi thật, chất lượng câu trả lời giảm bao nhiêu? | Xong 2026-12-11, trên 41 câu validation có đáp án |

[Hướng dẫn đọc code](docs/CODE_GUIDE.md) có sơ đồ pipeline, cấu hình, metric, định dạng output và cách tái lập.

## Kết quả chính

### RQ1: truy hồi

Benchmark (dataset v8): 399 câu (346 câu v5 và 53 câu multi-chunk v6r5), 619 chunk, 589 qrels. Bảy phương pháp, mỗi phương pháp trả top-5: BM25, TF-IDF, dense, BM25 + dense RRF, BM25 + TF-IDF + dense RRF, TF-IDF top-20 + rerank, BM25 + dense RRF top-30 + rerank. Chỉ số chính là `full_evidence@5`; so cặp bằng McNemar chính xác hai phía, hiệu chỉnh Holm.

- **Chọn BM25 + dense RRF top-30 + rerank:** 343/399 (85,96%). TF-IDF top-20 + rerank đạt 342/399; chênh lệch không có ý nghĩa thống kê.
- **Kiểm chéo trên bộ public Zalo Legal** (61.425 điều luật, 788 câu): cùng phương pháp này đứng nhất, 631/788, hơn BM25 có ý nghĩa (p = 0,007).
- **Phần thăm dò thêm** (ngoài bảy phương pháp đóng băng): thay MiniLM bằng encoder lớn hơn, xem [rq1/README.md](rq1/README.md).

### RQ2: sinh câu trả lời với ngữ cảnh vàng

Model Qwen3.5-2B và Llama-3.2-3B, mỗi model chạy ba cấu hình: Base, Base + 3 ví dụ few-shot, Fine-tuned (LoRA, adapter seed 44 chọn trước khi xem test). Chấm 4 tiêu chí 0–2 (đúng / liên quan / đủ / rõ) theo tầng: Gemma SEA-LION chấm hết, Ministral và Llama SEA-LION phân xử, các ca lệch và 20% ca điểm tối đa chuyển cho 3 người chấm mù.

- **Qwen3.5-2B:** fine-tune không hơn Base (độ đúng −0,01, CI 95% −0,16..+0,14); Base đã đúng 91% khi có ngữ cảnh vàng. Few-shot cao nhất.
- **Llama-3.2-3B:** Fine-tuned hơn few-shot rõ (+0,38, p = 0,002), hơn Base chỉ cùng chiều (+0,15, p = 0,19).
- **Fine-tune chủ yếu đổi văn phong:** câu trả lời ngắn lại 5–6 lần, chép nguyên văn nguồn nhiều hơn, từ chối đúng 9/9 câu cần từ chối (Base 6/9).

### RQ3: sinh câu trả lời với ngữ cảnh truy hồi

Sáu cấu hình của RQ2 trả lời 41 câu validation có đáp án, ngữ cảnh là top-5 của phương pháp RQ1 đã chọn; chấm theo đúng quy trình RQ2.

- **Thay ngữ cảnh vàng bằng top-5 không làm điểm giảm có ý nghĩa,** trừ Llama few-shot (−0,29, p = 0,039), cấu hình vốn hay từ chối quá mức.
- **Điểm mất tập trung ở các câu truy hồi trượt.** Top-5 chứa đủ đoạn gold ở 30/41 câu; ở các câu đó Qwen giữ độ đúng 1,87–1,97.
- **Llama FT hơn Llama few-shot** +0,51 độ đúng (p = 0,001). Giữa ba cấu hình Qwen không có khác biệt có ý nghĩa.

Bảng đầy đủ, CI và giới hạn nằm trong README của từng RQ.

## Cấu trúc thư mục

| Đường dẫn | Nội dung |
|---|---|
| `rq1/` | Code truy hồi đóng băng (`config.py`, `run.py`, `methods/`, `evaluation/`, `tools/`), notebook, `results/` (metrics, run config, predictions của Trung Lâm, Zalo, embeddings), `DATA_METHOD.md`. |
| `rq2/` | Code sinh, SFT, chấm theo tầng và thống kê; `evaluation/judge_validation/` (chọn judge, rubric, nhãn người); notebook Kaggle; tests; `REPORT_NOTES.md` ghi mọi lượt chạy và quyết định. |
| `rq3/` | Code dựng ngữ cảnh, đầu vào sinh, ca chấm và bảng so sánh với RQ2; notebook; test tái lập khớp mã băm. |
| `docs/CODE_GUIDE.md` | Hướng dẫn đọc code chung. |
| `shared/AGENT_GUIDE.md` | Quy tắc cho agent làm việc trong thư mục này. |
| `dataset.lock.json` | Khóa của dataset RQ1 bản v1 (lịch sử). Pin hiện tại của RQ1 nằm ở mục "Đóng băng" trong [rq1/README.md](rq1/README.md). |

## Dữ liệu

GitHub chỉ chứa code và tài liệu; dữ liệu nằm trên Kaggle.

| Dataset Kaggle | Dùng cho | Nội dung |
|---|---|---|
| [`ltrngnhn/trunglam-rq1-eval-20261205`](https://www.kaggle.com/datasets/ltrngnhn/trunglam-rq1-eval-20261205) (v8) | RQ1 | Corpus, 399 câu hỏi, qrels, bộ bằng chứng |
| [`ltrngnhn/trunglam-rq2-data-20261209`](https://www.kaggle.com/datasets/ltrngnhn/trunglam-rq2-data-20261209) | RQ2, RQ3 | Train 231, validation 46 |
| [`letrongnhan/trunglam-rq2-test-v1`](https://www.kaggle.com/datasets/letrongnhan/trunglam-rq2-test-v1) | RQ2 | Test 81 câu: 72 câu có đáp án (nằm trong 399 câu RQ1) và 9 câu cần từ chối (không nằm trong RQ1) |
| [`letrongnhan/trunglam-rq3-evidence`](https://www.kaggle.com/datasets/letrongnhan/trunglam-rq3-evidence) (v2) | RQ3 | Top-5, predictions RQ1 v24, đầu vào sinh, câu trả lời, đầu ra judge, phiếu người chấm, điểm cuối |

Các dataset ca chấm của RQ2 (`letrongnhan/trunglam-rq2-judge-*`) và RQ3 (`letrongnhan/trunglam-rq3-*`) cùng các notebook Kaggle tương ứng được liệt kê trong README và `REPORT_NOTES.md` của từng RQ. Chỉ RQ2 dùng tập test; RQ3 chỉ dùng validation.

## Tái lập

- **RQ1:** chạy trên CPU bằng `uv` theo [rq1/README.md](rq1/README.md); bản kiểm độc lập trên máy sạch (2026-12-10) ra đúng từng chữ số.
- **RQ2:** chạy notebook Kaggle theo đúng commit ghi trong [rq2/README.md](rq2/README.md); `evaluation/final_scores.py` tính lại điểm cuối từ đầu ra judge và phiếu người. Tests: `python3 -m unittest discover -s tests -t .` trong `rq2/`.
- **RQ3:** `rq3/run.py` dựng lại ngữ cảnh, đầu vào sinh và ca chấm từ dataset bằng chứng; `tests/test_reproduce.py` kiểm khớp mã băm, bảng so sánh với RQ2 khớp từng byte.

Phần nào chưa công khai được cấp theo yêu cầu cho hội đồng.
