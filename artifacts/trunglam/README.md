# Đánh giá Trung Lâm

Thư mục này chứa code và giao thức đánh giá của luận văn trên corpus website Trung Lâm.

| Đường dẫn | Nội dung |
|---|---|
| [RQ1](rq1/README.md) | So sánh bảy phương pháp truy hồi trên một benchmark 399 câu. |
| [RQ2](rq2/README.md) | So sánh Base và fine-tuned trên cùng ngữ cảnh vàng; chấm bốn tiêu chí nội dung, không benchmark citation. |
| [RQ3](rq3/README.md) | So sánh model gốc và model SFT với ngữ cảnh RRF30 + rerank top-5 đã đóng băng. Chưa chạy, đang chờ gói ngữ cảnh. |
| [Hướng dẫn đọc code](docs/CODE_GUIDE.md) | Sơ đồ pipeline, cấu hình, metric, định dạng output và cách tái lập RQ1–RQ3. |
| [Dữ liệu dùng chung](shared/dataset-package/README.md) | Data card đã ẩn thông tin nhạy cảm, schema, validator và ví dụ giả lập. |

## RQ1

Benchmark (dataset v8) có 399 câu (346 câu v5 và 53 câu multi-chunk v6r5), 619 chunk và 589 qrels. Theo kích thước bộ bằng chứng đủ nhỏ nhất, có 307 câu cần 1 chunk, 76 câu cần 2, 13 câu cần 3 và 3 câu thuộc nhóm 5+.

Bảy phương pháp theo thứ tự đã định gồm BM25, TF-IDF, dense, BM25 + dense RRF, BM25 + TF-IDF + dense RRF, TF-IDF top-20 + rerank, và BM25 + dense RRF top-30 + rerank. Mỗi phương pháp trả top-5. Chỉ số chính là `full_evidence@5`. Chọn phương pháp có nhiều câu đủ bằng chứng nhất trên cả 399 câu và dùng thứ tự trên để phá hòa. McNemar chính xác hai phía với hiệu chỉnh Holm so sánh 21 cặp phương pháp trên toàn bộ 399 câu và riêng 53 câu multi-chunk.

Lượt Kaggle CPU FP32 v25 (`trunglam-rq1-kaggle-expanded-20261208T002423Z-7095a6ed`) dùng dataset v7 và runner ghim commit `af05ee5a`. [Notebook tái lập](rq1/notebook/trunglam-rq1-expanded-eval-20261205.ipynb) kiểm manifest và probe mô hình trước khi chạy. [Giao thức và bảng kết quả v25](rq1/README.md)

**Kết quả v25:** hybrid BM25 + dense RRF top-30 + rerank đạt 341/399 (85,46%) theo Full-evidence@5, còn TF-IDF top-20 + rerank đạt 340/399 (85,21%). Đây là kết quả trên bộ chẩn đoán v7, không phải tập test độc lập.

## Dữ liệu và quyền riêng tư

GitHub chứa code, tài liệu, schema và [ví dụ giả lập](shared/dataset-package/examples/). Dữ liệu RQ1 (corpus, câu hỏi, qrels, bộ bằng chứng) nằm ở [dataset Kaggle](https://www.kaggle.com/datasets/ltrngnhn/trunglam-rq1-eval-20261205). Corpus, câu hỏi, đáp án tham chiếu, dữ liệu huấn luyện, qrels và nhãn đánh giá, dự đoán và output chạy thật nằm trong gói riêng tư. Git bỏ qua gói local và `dataset.lock.json`.
