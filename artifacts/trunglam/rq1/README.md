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

## Kết quả đã kiểm (Kaggle CPU, 399 câu)

- Mã lượt chạy `trunglam-rq1-kaggle-expanded-20261206T154534Z-1e5cfb83`.
- Dataset `ltrngnhn/trunglam-rq1-eval-20261205` v7, manifest SHA-256 `93f49f03f40a8f7f0609fb418f920fd1eb3d390e3cc8285ddc4f2575c4312c50`.
- Thiết bị `cpu` (FP32).

| Phương pháp | full_evidence@5 | CI95 của full_evidence@5 | Recall@5 | MRR@5 | nDCG@5 |
|---|---:|---:|---:|---:|---:|
| BM25 + dense RRF top-30 + rerank | 341/399 (85.46%) | 81.95%–88.47% | 0.8951 | 0.8083 | 0.8064 |
| TF-IDF top-20 + rerank | 340/399 (85.21%) | 81.70%–88.47% | 0.8844 | 0.8143 | 0.8061 |
| TF-IDF | 332/399 (83.21%) | 79.20%–86.72% | 0.8634 | 0.7462 | 0.7541 |
| BM25 | 329/399 (82.46%) | 78.70%–85.96% | 0.8624 | 0.7792 | 0.7772 |
| BM25 + TF-IDF + dense RRF | 309/399 (77.44%) | 73.43%–81.45% | 0.8020 | 0.6647 | 0.6712 |
| BM25 + dense RRF | 272/399 (68.17%) | 63.66%–72.68% | 0.7169 | 0.5954 | 0.5973 |
| Dense | 170/399 (42.61%) | 38.10%–47.12% | 0.4590 | 0.3853 | 0.3789 |

Số câu đạt `full_evidence@5` theo kích thước bộ bằng chứng đủ nhỏ nhất.

| Phương pháp | 1 chunk | 2 chunk | 3 chunk | 5+ chunk |
|---|---:|---:|---:|---:|
| BM25 + dense RRF top-30 + rerank | 293/307 | 45/76 | 3/13 | 0/3 |
| TF-IDF top-20 + rerank | 291/307 | 47/76 | 2/13 | 0/3 |
| TF-IDF | 282/307 | 46/76 | 4/13 | 0/3 |
| BM25 | 283/307 | 43/76 | 3/13 | 0/3 |
| BM25 + TF-IDF + dense RRF | 268/307 | 39/76 | 2/13 | 0/3 |
| BM25 + dense RRF | 241/307 | 29/76 | 2/13 | 0/3 |
| Dense | 157/307 | 12/76 | 1/13 | 0/3 |

So với lượt CPU trước trên 346 câu, cả bảy phương pháp có 0 câu đổi trạng thái `full_evidence@5`. Thứ tự top-5 đổi ở Dense, BM25 + dense RRF và hai phương pháp rerank. Cả hai phương pháp rerank cũng có câu đổi thành phần top-5.

## Tái lập

- **CPU v22 trên Kaggle.** Gắn gói v7 riêng tư. Notebook lấy runner và ma trận từ `3fd8e75b5c8297e46e9227395bf14aba86142c7e`, kiểm manifest và số lượng, probe encoder và reranker trên CPU, thực thi đúng một benchmark FP32 rồi kiểm checksum output. [Notebook RQ1](trunglam-rq1-expanded-eval-20261205.ipynb)
- **Local.** Dùng Python 3.11 và môi trường khóa bởi `pyproject.toml` và `uv.lock`. Lệnh preflight và CPU đầy đủ dùng cùng pin. [Lệnh tái lập](../docs/CODE_GUIDE.md#tai-lap)

Smoke từ gốc repo dùng dữ liệu giả lập.

```bash
uv run --project artifacts/trunglam/rq1 --locked python artifacts/trunglam/rq1/run_expanded.py --smoke
python3.11 artifacts/trunglam/rq1/runner_diagnostics.py --smoke
```

`run.py` và `run_config.json` tái lập run01 với bốn phương pháp đầu. Run01 có giao thức dev/test cũ và giữ test72 ở mức chẩn đoán đã thấy. Gói benchmark, dữ liệu, nhãn và mọi dự đoán thật được lưu riêng tư.
