# Đánh giá Trung Lâm

Thư mục này chứa phần đánh giá của luận văn trên corpus website Trung Lâm, gồm ba câu hỏi nghiên cứu: **RQ1** so sánh các phương pháp retrieval, **RQ2** đánh giá sinh câu trả lời khi có sẵn gold context, **RQ3** đánh giá RAG end-to-end dùng ngữ cảnh TF-IDF top-5 đã đóng băng. Trên GitHub chỉ có code, tài liệu và ví dụ giả lập; dữ liệu thật là private.

## Thư mục

| Đường dẫn | Nội dung |
|---|---|
| [`rq1/`](rq1/README.md) | RQ1 — runner retrieval (BM25, TF-IDF, dense, RRF, rerank), cấu hình đã khoá, pin dependency. |
| [`rq2/`](rq2/README.md) | RQ2 — trạng thái và giao thức sinh câu trả lời với gold context. |
| [`rq3/`](rq3/README.md) | RQ3 — trạng thái và giao thức RAG end-to-end với TF-IDF top-5. |
| [`shared/`](shared/dataset-package/README.md) | Dùng chung: data card, schema, validator, ví dụ synthetic, [quy tắc vận hành](shared/AGENT_GUIDE.md), công cụ cập nhật version dataset Kaggle. |
| `dataset.lock.json` | File local (bị Git ignore, không có trên GitHub): pin owner/slug, version và manifest SHA-256 của dataset Kaggle private. |

## Trạng thái

| RQ | Trạng thái |
|---|---|
| RQ1 — retrieval | **Đã chạy xong trên Kaggle.** Notebook private `ltrngnhn/trunglam-rq1-expanded-eval-20261205`; dataset version 5, manifest `a5387bf32ceaac81bf30df89629c22a1c06d5b835049e125f3595ff52412f732`; 346 câu hỏi / 432 qrels; code pin ở commit `4762637e`. |
| RQ2 — sinh câu trả lời (gold context) | **Chưa chạy** trên tập đánh giá đã review. Xem [rq2/README.md](rq2/README.md). |
| RQ3 — RAG end-to-end (TF-IDF top-5) | **Chưa chạy** trên tập đánh giá đã review. Xem [rq3/README.md](rq3/README.md). |

### Kết quả RQ1

Metric chính: **full_evidence@5** — tỉ lệ câu hỏi có đủ toàn bộ evidence cần thiết trong top-5. RRF dùng trọng số bằng nhau, `k=60`.

| Hạng | Phương pháp | full_evidence@5 | R@5 | MRR@5 | nDCG@5 |
|---|---|---|---|---|---|
| 1 | TF-IDF top-20 + rerank mMiniLM → top-5 | 322/346 (93.06%) | 0.933 | 0.825 | 0.842 |
| 2 | BM25 | 304/346 (87.86%) | 0.893 | 0.780 | 0.796 |
| 2 | TF-IDF | 304/346 (87.86%) | 0.886 | 0.736 | 0.763 |
| 4 | Hybrid BM25 + TF-IDF + dense (RRF) | 290/346 (83.82%) | 0.836 | 0.653 | 0.685 |
| 5 | Hybrid BM25 + dense (RRF) | 258/346 (74.57%) | 0.747 | 0.587 | 0.610 |
| 6 | Dense | 162/346 (46.82%) | 0.474 | 0.370 | 0.381 |
| — | Hybrid BM25 + dense (RRF) top-30 + rerank mMiniLM → top-5 | chưa chạy | chưa chạy | chưa chạy | chưa chạy |

Phương pháp thứ 7 (hybrid BM25 + dense RRF top-30 rồi rerank, khớp sơ đồ pipeline hệ thống) đã được đăng ký trước, chưa chạy trên Kaggle; khi chạy, xếp hạng và lựa chọn sẽ tính trên cả 7 phương pháp (phương pháp mới đứng cuối trong thứ tự tie-break cố định). Sáu kết quả ở trên thuộc code pin `4762637e`.

Chi tiết phương pháp, model và cách chọn: [rq1/README.md](rq1/README.md).

Lần chạy bổ sung dùng cùng 7 phương pháp cho hai bảng kết quả. Bảng v5 gồm 346 câu và 432 qrels. Bảng `multichunk_v6r5` gồm 53 câu đã duyệt và 157 qrels, dùng chung 619 đoạn của v5. Kết quả bổ sung được lưu riêng trong `metrics.json`.

## Tái lập RQ1

**Trên Kaggle.** Dùng [notebook RQ1](rq1/trunglam-rq1-expanded-eval-20261205.ipynb) sau khi gắn phiên bản dataset private chứa hai tập và điền `VERSION`. Notebook lấy runner theo `COMMIT`, kiểm tra SHA-256 của cả hai manifest, in phiên bản thư viện và probe encoder cùng reranker trên runtime Kaggle có sẵn trước khi chạy truy hồi.

**Local smoke (không cần dữ liệu, chạy từ gốc repo):**

```bash
uv run --project artifacts/trunglam/rq1 --locked python artifacts/trunglam/rq1/run_expanded.py --smoke
python3.11 artifacts/trunglam/rq1/runner_diagnostics.py --smoke
```

Smoke chỉ kiểm tra pipeline trên dữ liệu giả lập; số liệu smoke không phải kết quả benchmark. Môi trường được pin bởi `rq1/pyproject.toml`, `rq1/uv.lock` (Python 3.11).

## Dữ liệu và quyền riêng tư

- Public: code, tài liệu, schema và ví dụ **giả lập** trong [`shared/dataset-package/examples/`](shared/dataset-package/examples/).
- Private (không có trên GitHub): corpus thật, câu hỏi, đáp án tham chiếu, qrels/nhãn, prediction và output Kaggle. Chúng nằm trong dataset Kaggle private và package local bị Git ignore.
- Mô tả dữ liệu đã ẩn thông tin nhạy cảm: [DATA_CARD.md](shared/dataset-package/DATA_CARD.md).
