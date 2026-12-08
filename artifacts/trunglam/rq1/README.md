# RQ1 — So sánh phương pháp truy hồi

RQ1 so sánh bảy phương pháp truy hồi trên benchmark chẩn đoán v7 gồm 399 câu đã biết (346 câu v5 và 53 câu multi-chunk v6r5), 619 chunk và 589 qrels. `full_evidence@5` đo tỷ lệ câu có ít nhất một bộ bằng chứng đủ trong năm chunk truy hồi. Khi đồng điểm, chọn phương pháp đứng trước trong [ma trận phương pháp](runner/expanded_method_matrix.json). Chi tiết cấu hình, metric và kiểm định nằm trong [hướng dẫn code](../docs/CODE_GUIDE.md).

Xem [phương pháp thu thập, gán nhãn và kiểm tra dữ liệu RQ1](DATA_METHOD.md), cùng giới hạn của bộ v7 và điều kiện tái lập.

## Bản đồ thư mục

- [`notebook/`](notebook/) chứa notebook Kaggle đã ghim mã nguồn.
- [`runner/`](runner/) chứa benchmark bảy phương pháp, engine, chẩn đoán và ma trận cấu hình.
- [`smoke/`](smoke/) chứa runner và cấu hình run01 với bốn phương pháp, có chế độ smoke dùng dữ liệu giả lập.
- [`tools/`](tools/) chứa script dựng gói chuyển riêng tư.
- `pyproject.toml`, `uv.lock`, `.python-version` và `requirements-kaggle.txt` nằm ở gốc `rq1/`.

## Kết quả đã kiểm (Kaggle CPU v25, FP32)

Lượt chạy `trunglam-rq1-kaggle-expanded-20261208T002423Z-7095a6ed` dùng dataset v7 với manifest SHA-256 `93f49f03f40a8f7f0609fb418f920fd1eb3d390e3cc8285ddc4f2575c4312c50`.

| Phương pháp | full_evidence@5 | CI95 của full_evidence@5 | Recall@5 | MRR@5 | nDCG@5 |
|---|---:|---:|---:|---:|---:|
| BM25 + dense RRF top-30 + rerank | 341/399 (85.46%) | 81.95%–88.47% | 0.8951 | 0.8090 | 0.8065 |
| TF-IDF top-20 + rerank | 340/399 (85.21%) | 81.70%–88.47% | 0.8844 | 0.8137 | 0.8056 |
| TF-IDF | 332/399 (83.21%) | 79.20%–86.72% | 0.8634 | 0.7462 | 0.7541 |
| BM25 | 329/399 (82.46%) | 78.70%–85.96% | 0.8624 | 0.7792 | 0.7772 |
| BM25 + TF-IDF + dense RRF | 309/399 (77.44%) | 73.43%–81.45% | 0.8020 | 0.6647 | 0.6712 |
| BM25 + dense RRF | 272/399 (68.17%) | 63.66%–72.68% | 0.7169 | 0.5952 | 0.5972 |
| Dense | 170/399 (42.61%) | 38.10%–47.12% | 0.4590 | 0.3852 | 0.3789 |

So với lượt v22 (`trunglam-rq1-kaggle-expanded-20261206T154534Z-1e5cfb83`), cả bảy phương pháp giữ nguyên `full_evidence@5`, khoảng tin cậy và `Recall@5` tại độ chính xác hiển thị. Một số giá trị MRR/nDCG thay đổi nhẹ. Hiệu giữa hai phương pháp đầu là 1/399 câu, không đủ để kết luận vượt trội.

<details>
<summary>Tham chiếu v22: phân tầng số chunk và đối chiếu CPU</summary>

| Phương pháp | 1 chunk | 2 chunk | 3 chunk | 5+ chunk |
|---|---:|---:|---:|---:|
| BM25 + dense RRF top-30 + rerank | 293/307 | 45/76 | 3/13 | 0/3 |
| TF-IDF top-20 + rerank | 291/307 | 47/76 | 2/13 | 0/3 |
| TF-IDF | 282/307 | 46/76 | 4/13 | 0/3 |
| BM25 | 283/307 | 43/76 | 3/13 | 0/3 |
| BM25 + TF-IDF + dense RRF | 268/307 | 39/76 | 2/13 | 0/3 |
| BM25 + dense RRF | 241/307 | 29/76 | 2/13 | 0/3 |
| Dense | 157/307 | 12/76 | 1/13 | 0/3 |

**Cách đọc bảng:** Cột `2 chunk` chứa các câu cần ít nhất hai đoạn để có đủ bằng chứng. Ô `45/76` nghĩa là 45 trong 76 câu ở nhóm này lấy được **đủ** bằng chứng trong top 5; bảng chưa cho biết các câu còn lại lấy trúng bao nhiêu đoạn. Cột `5+` gộp các câu cần từ năm đoạn trở lên.

**Ví dụ minh họa, không phải số thật:** Bốn câu đều cần hai đoạn. Nếu top 5 lấy trúng lần lượt 0, 1, 1 và 2 đoạn, trung bình là `(0 + 1 + 1 + 2) / 4 = 1` đoạn mỗi câu, nhưng chỉ `1/4` câu lấy đủ bằng chứng.

So với lượt CPU trước trên 346 câu, cả bảy phương pháp có 0 câu đổi trạng thái `full_evidence@5`. Thứ tự top-5 đổi ở Dense, BM25 + dense RRF và hai phương pháp rerank. Cả hai phương pháp rerank cũng có câu đổi thành phần top-5.

</details>

## Tái lập

Để chạy RQ1 trên CPU, gắn dataset v7 riêng tư vào [notebook Kaggle v25](notebook/trunglam-rq1-expanded-eval-20261205.ipynb). Notebook ghim commit `af05ee5a7772fdb0db77dc62395b0b9e314e6b36` và gọi `runner/run_expanded.py` cùng các module trong `runner/`. Xem lệnh preflight, chạy CPU và dựng gói trong [hướng dẫn tái lập](../docs/CODE_GUIDE.md#tai-lap).

### Mã nguồn runner

| File | Vai trò |
|---|---|
| [run_expanded.py](runner/run_expanded.py), [config.py](runner/config.py) | CLI, điều phối bảy phương pháp và cấu hình đã ghim. |
| [package.py](runner/package.py), [data.py](runner/data.py) | Xác minh gói và provenance, nạp corpus, qrels, bộ bằng chứng và tham chiếu CPU. |
| [retrieval.py](runner/retrieval.py) | BM25, TF-IDF, dense, RRF, rerank và probe model. |
| [scoring.py](runner/scoring.py) | Chấm điểm, phân tầng, bootstrap, McNemar–Holm và chọn phương pháp. |
| [report.py](runner/report.py) | Chẩn đoán rerank, so sánh drift CPU và ghi artifact. |
| [smoke_checks.py](runner/smoke_checks.py), [runner_diagnostics.py](runner/runner_diagnostics.py) | Kiểm tra tổng hợp bằng dữ liệu giả lập và lọc chẩn đoán subprocess. |

[run.py](smoke/run.py) chạy smoke riêng. Chế độ `--mode full` gọi [legacy_run01.py](smoke/legacy_run01.py) để tái lập run01 bốn phương pháp với gói nội bộ đã ghim.

### Smoke local

Từ gốc repo, chạy với Python 3.11 trong môi trường `uv` đã khóa. Cả ba lệnh dùng dữ liệu giả lập.

```bash
uv run --project artifacts/trunglam/rq1 --locked python artifacts/trunglam/rq1/runner/run_expanded.py --smoke
uv run --project artifacts/trunglam/rq1 --locked python artifacts/trunglam/rq1/runner/runner_diagnostics.py --smoke
uv run --project artifacts/trunglam/rq1 --locked python artifacts/trunglam/rq1/smoke/run.py --mode smoke
```
