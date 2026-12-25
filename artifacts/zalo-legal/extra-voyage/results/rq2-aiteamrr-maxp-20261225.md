# RQ2 MaxP + `aiteamrr` MaxP trên Zalo test (bổ sung sau freeze, 25/12/2026)

Kernel [anquocc/maxp-benchmark](https://www.kaggle.com/code/anquocc/maxp-benchmark) v1, Tesla T4, script [`../rq2_aiteamrr_maxp.py`](../rq2_aiteamrr_maxp.py), output [`rq2-aiteamrr-maxp-20261225.json`](rq2-aiteamrr-maxp-20261225.json). 788 câu, 3 seed của RQ2. Pool là top 30 đã đóng băng, chỉ chạy lại bước rerank.

nDCG@10, mọi ô đều MaxP:

| | `aiteamrr` | RQ3 |
|---|---:|---:|
| `aiteam` | 0,887 (B) | 0,857 (C) |
| RQ2 | **0,885 (E)** | 0,854 (D) |

| Cấu hình | nDCG@10 | FE@5 | hit@1 | recall@30 | nDCG@10 câu NĐ 100 | nDCG@10 câu còn lại |
|---|---:|---:|---:|---:|---:|---:|
| B `aiteam` + `aiteamrr` | 0,887 | 0,968 | 0,766 | 0,986 | 0,854 | 0,899 |
| **E RQ2 + `aiteamrr`** | **0,885** | 0,966 | 0,765 | 0,979 | 0,854 | 0,896 |
| C `aiteam` + RQ3 | 0,857 | 0,948 | 0,716 | 0,986 | 0,787 | 0,882 |
| D RQ2 + RQ3 | 0,854 | 0,948 | 0,715 | 0,979 | 0,783 | 0,879 |

E theo seed 42/43/44: 0,8844 / 0,8842 / 0,8859.

| So sánh (nDCG@10, trung bình 3 seed) | Chênh lệch | CI95 theo cụm (442 cụm) |
|---|---:|---|
| E − B | −0,003 | [−0,009; +0,002] |
| E − C | +0,028 | [+0,009; +0,046] |
| E − D | +0,031 | [+0,013; +0,049] |
| E − RQ2 + `aiteamrr` 512 | +0,021 | [−0,018; +0,071] |
| Tương tác D − E − C + B | −0,001 | [−0,005; +0,005] |

## Đọc kết quả

1. Chưa thấy khác biệt giữa E và B. CI loại trừ mức kém quá 0,009, nhưng không đặt ngưỡng tương đương trước khi chạy, nên không viết "tương đương".
2. Đổi reranker lớn sang RQ3 làm mất khoảng 0,03 dù dùng embedding nào. Trên Zalo, khi có rerank MaxP, reranker quyết định chất lượng nhiều hơn embedding.
3. E có độ trễ median trên T4 gần bằng B (1.647 so với 1.661 ms, [đo 21/12](latency-20261221.md)), vì rerank chiếm gần hết thời gian. p95 của E cao hơn (8.514 so với 4.692 ms, chỉ 100 câu). E lợi ở lúc mã hoá kho (181 so với 1.395 s) và chỉ mục (64 so với 170 MB). E không hợp với máy không có GPU: vẫn cần `aiteamrr`.
4. Mức tăng của `aiteamrr` từ 512 lên MaxP (+0,021) chưa chắc chắn khi tính theo cụm.

## Kiểm tra

Bốn cấu hình cũ chấm lại ra đúng số đóng băng. 9.691 cặp câu hỏi và điều có điểm ở cả B và E lệch nhau tối đa 0,06 logit, nên cùng một reranker. Tập top 30 của E trùng tập top 30 đã đóng băng của RQ2 ở cả 3 seed. pytrec_eval cho cùng nDCG@10.

Giới hạn: chỉ có Zalo test, bộ đã được mở nhiều lần; chưa chạy ô này trên các bộ ngoài Zalo.
