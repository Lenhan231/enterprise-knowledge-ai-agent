# RQ1 — So sánh phương pháp truy hồi

Bảy phương pháp truy hồi chạy trên cùng một kho 619 đoạn và 399 câu hỏi đã biết. Chỉ số chính `full_evidence@5`: top 5 chứa đủ mọi đoạn của ít nhất một bộ bằng chứng. Đây là đánh giá chẩn đoán, không có tập test độc lập.

- Dữ liệu: [dataset Kaggle](https://www.kaggle.com/datasets/ltrngnhn/trunglam-rq1-eval-20261205) v8. Cách tạo, kiểm nhãn và giới hạn: [DATA_METHOD.md](DATA_METHOD.md).
- Chạy lại: [notebook Kaggle](https://www.kaggle.com/code/ltrngnhn/trunglam-rq1-expanded-eval-20261205) hoặc [hướng dẫn](../docs/CODE_GUIDE.md#tai-lap).

## Kết luận

- **BM25 + dense RRF top-30 + rerank** đứng đầu: 343/399, nên được chọn cho RQ3.
- Chênh lệch với ba phương pháp kế tiếp **không có ý nghĩa thống kê** (McNemar, hiệu chỉnh Holm): TF-IDF + rerank p = 1,000, TF-IDF p = 0,643, BM25 p = 0,435.
- Trên 53 câu multi-chunk, TF-IDF đạt 28 câu còn phương pháp được chọn đạt 19; chênh lệch này cũng không có ý nghĩa (p = 0,375).
- Cần càng nhiều đoạn thì điểm càng giảm mạnh.

## Kết quả (Kaggle CPU, FP32)

Lượt chạy `trunglam-rq1-20261209T025311Z-2f347e22` (notebook Kaggle phiên bản 27), dataset v8.

| Phương pháp | full_evidence@5 | CI 95% | Recall@5 | MRR@5 | nDCG@5 | Hit@1 | Hit@5 |
|---|---:|---:|---:|---:|---:|---:|---:|
| BM25 + dense RRF top-30 + rerank | 343/399 (85,96%) | 82,71%–89,22% | 0,9002 | 0,8122 | 0,8109 | 0,7243 | 0,9549 |
| TF-IDF top-20 + rerank | 342/399 (85,71%) | 82,21%–88,97% | 0,8895 | 0,8169 | 0,8095 | 0,7368 | 0,9424 |
| TF-IDF | 332/399 (83,21%) | 79,20%–86,72% | 0,8634 | 0,7504 | 0,7572 | 0,6466 | 0,9148 |
| BM25 | 330/399 (82,71%) | 78,95%–86,22% | 0,8649 | 0,7844 | 0,7818 | 0,7043 | 0,9248 |
| BM25 + TF-IDF + dense RRF | 309/399 (77,44%) | 73,43%–81,45% | 0,8020 | 0,6660 | 0,6721 | 0,5414 | 0,8747 |
| BM25 + dense RRF | 272/399 (68,17%) | 63,66%–72,68% | 0,7169 | 0,5990 | 0,6000 | 0,4837 | 0,7995 |
| Dense | 171/399 (42,86%) | 38,35%–47,37% | 0,4615 | 0,3871 | 0,3810 | 0,3008 | 0,5338 |

### Theo số đoạn cần tìm đủ

| Phương pháp | 1 đoạn | 2 đoạn | 3 đoạn | 5+ đoạn |
|---|---:|---:|---:|---:|
| BM25 + dense RRF top-30 + rerank | 295/307 | 45/76 | 3/13 | 0/3 |
| TF-IDF top-20 + rerank | 293/307 | 47/76 | 2/13 | 0/3 |
| TF-IDF | 282/307 | 46/76 | 4/13 | 0/3 |
| BM25 | 284/307 | 43/76 | 3/13 | 0/3 |
| BM25 + TF-IDF + dense RRF | 268/307 | 39/76 | 2/13 | 0/3 |
| BM25 + dense RRF | 241/307 | 29/76 | 2/13 | 0/3 |
| Dense | 158/307 | 12/76 | 1/13 | 0/3 |

### Theo nguồn câu hỏi

| Phương pháp | v5 | multichunk_v6r5 |
|---|---:|---:|
| BM25 + dense RRF top-30 + rerank | 324/346 | 19/53 |
| TF-IDF top-20 + rerank | 324/346 | 18/53 |
| TF-IDF | 304/346 | 28/53 |
| BM25 | 305/346 | 25/53 |
| BM25 + TF-IDF + dense RRF | 290/346 | 19/53 |
| BM25 + dense RRF | 258/346 | 14/53 |
| Dense | 163/346 | 8/53 |

### Vì sao rerank trượt

Tính trên các câu cấu hình rerank thiếu bằng chứng trong khi BM25 hoặc TF-IDF đủ.

| Phương pháp | Pool thiếu | Rerank đẩy tụt | Đoạn ngắn | Khác |
|---|---:|---:|---:|---:|
| TF-IDF top-20 + rerank | 0 | 17 | 0 | 4 |
| BM25 + dense RRF top-30 + rerank | 4 | 7 | 0 | 12 |

## So với dataset v7

v8 chỉ viết lại 8 câu hỏi theo ghi chú rà của người; đoạn văn và nhãn giữ nguyên. Trên 391 câu không sửa, không câu nào đổi đạt/trượt ở bất kỳ phương pháp nào. Trên 8 câu đã sửa, có 8 lượt (câu × phương pháp) chuyển từ trượt sang đạt và 2 lượt ngược lại. Phương pháp được chọn không đổi. Vì câu được sửa sau khi đã biết kết quả v7, mức tăng điểm không được trình bày như cải tiến của phương pháp.

Điểm của các phương pháp dùng model neural có thể xê dịch nhỏ giữa các lượt CPU, nên khi trích dẫn dùng đúng một lượt. Top 5 đã đóng băng cho RQ3 giữ nguyên, không lấy lại từ lượt này.

## Bản đồ code

```
rq1/
├── config.py        mọi tham số và danh sách bảy phương pháp
├── run.py           điểm vào: nạp dữ liệu → chạy 7 phương pháp → chấm → ghi kết quả
├── methods/         bảy phương pháp truy hồi (engine)
│   ├── lexical.py     1 BM25, 2 TF-IDF
│   ├── dense.py       3 dense (MiniLM)
│   ├── fusion.py      4-5 trộn bằng RRF
│   └── rerank.py      6-7 xếp lại bằng cross-encoder
├── evaluation/      chấm điểm
│   ├── metrics.py     metric từng câu, bootstrap, McNemar–Holm, chọn phương pháp
│   ├── diagnose.py    vì sao rerank trượt
│   └── report.py      ghi metrics.json, predictions.jsonl…
├── tools/           phần phụ trợ
│   ├── data.py        đọc bốn file dữ liệu và kiểm chúng khớp nhau
│   ├── zalo.py        chuyển bộ Zalo sang đúng bốn file đó
│   ├── runtime.py     chọn thiết bị, đặt seed
│   └── output.py      ghi file, in tiến độ
└── notebook/        notebook Kaggle
```

Muốn xem một phương pháp chạy thế nào thì mở đúng file trong `methods/`. Muốn đổi một con số thì chỉ mở `config.py`. `run.py` chỉ gọi từng bước, không chứa thuật toán.

## Các tham số chính

Tất cả nằm trong [`config.py`](config.py). Không phương pháp nào được chỉnh theo kết quả.

| Phương pháp | Tham số |
|---|---|
| Chung | Trả top 5, seed 42, chạy CPU FP32 |
| BM25 | k1 = 1,2; b = 0,75 |
| TF-IDF | Cụm 1–2 từ, sublinear tf, chuẩn L2, chỉ fit trên kho văn bản |
| Dense | `paraphrase-multilingual-MiniLM-L12-v2` (revision cố định), đầu vào tối đa 512 token, batch 8 |
| Trộn RRF | Điểm mỗi danh sách = 1 / (60 + hạng), các danh sách trọng số bằng nhau |
| Rerank | `mmarco-mMiniLMv2-L12-H384-v1` (revision cố định); phương pháp 6 xếp lại 20 ứng viên đầu của TF-IDF, phương pháp 7 xếp lại 30 ứng viên đầu của phương pháp 4 |
| Chấm điểm | Bootstrap 2.000 lần theo câu, CI 95% |

Mỗi lượt chạy ghi lại toàn bộ tham số này vào `run_config.json` cùng SHA-256 của `config.py`.
