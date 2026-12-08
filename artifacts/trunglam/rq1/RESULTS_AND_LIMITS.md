# Kết quả và giới hạn RQ1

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

So với lượt CPU trước trên 346 câu, cả bảy phương pháp có 0 câu đổi trạng thái `full_evidence@5`. Thứ tự top-5 đổi ở Dense, BM25 + dense RRF và hai phương pháp rerank. Cả hai phương pháp rerank cũng có câu đổi thành phần top-5.

</details>

