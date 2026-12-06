# RQ1 — So sánh phương pháp truy hồi

Benchmark hợp nhất v7 gồm 399 câu (346 câu v5 và 53 câu multi-chunk v6r5), cùng một corpus 619 chunk, 589 qrels và 399 dòng bộ bằng chứng. Đây là benchmark chẩn đoán trên tập câu đã biết. Hai cách phân tầng dùng chung dự đoán của lượt chạy gồm nguồn v5 hoặc v6r5 và kích thước của bộ bằng chứng đủ nhỏ nhất (1, 2, 3, 5+ chunk, tương ứng 307, 76, 13, 3 câu).

## Phương pháp

Thứ tự cố định trong [ma trận phương pháp](expanded_method_matrix.json) cũng là thứ tự ưu tiên khi đồng điểm.

1. BM25.
2. TF-IDF.
3. Dense với multilingual MiniLM.
4. BM25 + dense RRF.
5. BM25 + TF-IDF + dense RRF.
6. TF-IDF top-20 + CrossEncoder mMiniLM rerank.
7. BM25 + dense RRF top-30 + cùng CrossEncoder rerank.

RRF dùng trọng số bằng nhau và `k=60`. Mỗi phương pháp trả top-5. Xem tham số và model revision trong [hướng dẫn code](../docs/CODE_GUIDE.md#bay-phuong-phap).

## Chấm điểm và chọn phương pháp

`full_evidence@5` bằng 1 khi top-5 chứa toàn bộ chunk của ít nhất một bộ bằng chứng đủ. Phương pháp có số câu đạt cao nhất trên cả 399 câu được chọn. Khi bằng nhau, các phương pháp cùng hạng và phương pháp đứng trước trong thứ tự đã định được chọn. Recall@5, MRR@5, nDCG@5 và Hit@1–5 dùng qrels dương. Báo cáo có CI bootstrap percentile 95% (2.000 mẫu theo câu, seed 42) và McNemar chính xác hai phía với hiệu chỉnh Holm riêng cho 21 cặp trên toàn bộ 399 câu và 21 cặp trên 53 câu multi-chunk.

Chẩn đoán ghi thứ hạng trước và sau rerank, độ phủ bằng chứng của pool, điểm reranker và độ dài chunk. Với câu BM25 hoặc TF-IDF đủ bằng chứng mà reranker thất bại, báo cáo phân nhóm theo thứ tự pool thiếu bộ đủ, rerank làm mất bộ đủ ban đầu, dấu hiệu thiếu chunk ngắn dưới 100 ký tự, rồi nhóm còn lại. Drift so sánh thứ tự, thành phần top-5 và trạng thái đủ bằng chứng trên v5 với tham chiếu CPU đã ghim.

**Kết quả: sẽ cập nhật sau khi lượt chạy v21 được kiểm**

## Tái lập

- **CPU v21 trên Kaggle.** Gắn gói v7 riêng tư. Notebook lấy runner và ma trận từ `3fd8e75b5c8297e46e9227395bf14aba86142c7e`, kiểm manifest và số lượng, probe encoder và reranker trên CPU, thực thi đúng một benchmark FP32 rồi kiểm checksum output. Mã nguồn notebook trong repo lưu biến thể T4 cùng runner pin. [Notebook RQ1](trunglam-rq1-expanded-eval-20261205.ipynb)
- **Local.** Dùng Python 3.11 và môi trường khóa bởi `pyproject.toml` và `uv.lock`. Lệnh preflight và CPU đầy đủ dùng cùng pin. [Lệnh tái lập](../docs/CODE_GUIDE.md#tai-lap)

Smoke từ gốc repo dùng dữ liệu giả lập.

```bash
uv run --project artifacts/trunglam/rq1 --locked python artifacts/trunglam/rq1/run_expanded.py --smoke
python3.11 artifacts/trunglam/rq1/runner_diagnostics.py --smoke
```

`run.py` và `run_config.json` tái lập run01 với bốn phương pháp đầu. Run01 có giao thức dev/test cũ và giữ test72 ở mức chẩn đoán đã thấy. Gói benchmark, dữ liệu, nhãn và mọi dự đoán thật được lưu riêng tư.
