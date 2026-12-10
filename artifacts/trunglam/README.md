# Đánh giá Trung Lâm

Thư mục này chứa code và giao thức đánh giá của luận văn trên corpus website Trung Lâm.

| Đường dẫn | Nội dung |
|---|---|
| [RQ1](rq1/README.md) | So sánh bảy phương pháp truy hồi trên một benchmark 399 câu. |
| [RQ2](rq2/README.md) | So sánh Base, Base + few-shot và fine-tuned (Qwen3.5-2B, Llama-3.2-3B) trên cùng ngữ cảnh vàng; chấm bốn tiêu chí bằng judge theo tầng và 3 người chấm. Xong: kết quả cuối trên bộ test 81 câu. |
| [RQ3](rq3/README.md) | So sánh Base, Base + few-shot và fine-tuned seed 44 (Qwen3.5-2B, Llama-3.2-3B) khi thay ngữ cảnh vàng bằng top-5 truy hồi RRF30 + rerank đã đóng băng. Xong: kết quả trên 41 câu validation có đáp án; bằng chứng công khai. |
| [Hướng dẫn đọc code](docs/CODE_GUIDE.md) | Sơ đồ pipeline, cấu hình, metric, định dạng output và cách tái lập RQ1–RQ3. |

## RQ1

Benchmark (dataset v8) có 399 câu (346 câu v5 và 53 câu multi-chunk v6r5), 619 chunk và 589 qrels. Theo kích thước bộ bằng chứng đủ nhỏ nhất, có 307 câu cần 1 chunk, 76 câu cần 2, 13 câu cần 3 và 3 câu thuộc nhóm 5+.

Bảy phương pháp theo thứ tự đã định gồm BM25, TF-IDF, dense, BM25 + dense RRF, BM25 + TF-IDF + dense RRF, TF-IDF top-20 + rerank, và BM25 + dense RRF top-30 + rerank. Mỗi phương pháp trả top-5. Chỉ số chính là `full_evidence@5`. Chọn phương pháp có nhiều câu đủ bằng chứng nhất trên cả 399 câu và dùng thứ tự trên để phá hòa. McNemar chính xác hai phía với hiệu chỉnh Holm so sánh 21 cặp phương pháp trên toàn bộ 399 câu và riêng 53 câu multi-chunk.

**Kết quả (dataset v8):** hybrid BM25 + dense RRF top-30 + rerank đạt 343/399 (85,96%) theo Full-evidence@5, TF-IDF top-20 + rerank đạt 342/399; chênh lệch không có ý nghĩa thống kê. Phương pháp này cũng đứng nhất khi kiểm chéo trên bộ public Zalo Legal (631/788). [Bảng đầy đủ và kết luận](rq1/README.md).

## Dữ liệu và code

GitHub chỉ chứa code và tài liệu. Dữ liệu RQ1 nằm ở [dataset Kaggle](https://www.kaggle.com/datasets/ltrngnhn/trunglam-rq1-eval-20261205). Dữ liệu RQ2 (train, validation) nằm ở [dataset Kaggle công khai](https://www.kaggle.com/datasets/ltrngnhn/trunglam-rq2-data-20261209). Tập test 81 câu (72 câu có đáp án và 9 câu cần từ chối) không đưa lên repo; chỉ RQ2 dùng tập test. Câu hỏi và nhãn bằng chứng của 72 câu có đáp án nằm trong dataset RQ1 (72 trong 399 câu, đều thuộc bộ v5); đáp án tham chiếu, 9 câu cần từ chối và danh sách ID được giữ riêng. RQ3 chỉ dùng validation; toàn bộ bằng chứng RQ3 (câu trả lời, đầu ra judge, phiếu người chấm, điểm cuối) nằm ở [dataset Kaggle công khai](https://www.kaggle.com/datasets/letrongnhan/trunglam-rq3-evidence). Dữ liệu riêng tư được cấp theo yêu cầu cho hội đồng.
