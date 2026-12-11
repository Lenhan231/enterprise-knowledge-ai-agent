# RQ1 · Phương pháp truy hồi công khai trên Zalo Legal

**Câu hỏi.** Với một GPU T4, các phương pháp truy hồi công khai đánh đổi chất lượng và chi phí ra sao trên văn bản luật tiếng Việt, và mỗi phương pháp hỏng ở loại câu nào?

Thiết kế và dự đoán dưới đây được ghi ngày 2026-12-11, **trước khi chạy**. Đổi gì sau khi đã thấy kết quả phải ghi lại ở mục "Thay đổi sau khi chạy".

## Dữ liệu

788 câu test Zalo, kho 61.425 điều luật (xem [`../README.md`](../README.md)). Một câu đạt khi top 5 chứa mọi điều luật có nhãn của câu đó (full_evidence@5), như RQ1 Trung Lâm.

## Các cấu hình (cố định trước khi chạy)

**Từ vựng (3)**
- `bm25`: BM25 k1 1,2, b 0,75, tách token theo chữ, như RQ1 cũ.
- `bm25_seg`: như trên, nhưng câu hỏi và điều luật được tách từ bằng pyvi trước (từ ghép nối bằng `_`).
- `tfidf`: TF-IDF 1–2 gram như RQ1 cũ, để nối với kết quả trước.

**Dense (6)**, cosine trên vector đã chuẩn hoá, tối đa 512 token (bkai: 256, giới hạn của PhoBERT):

| Mã | Model | Revision | Đầu vào |
|---|---|---|---|
| `minilm` | sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2 | e8f8c211 | thô |
| `e5base` | intfloat/multilingual-e5-base | d1287505 | tiền tố `query: ` / `passage: ` |
| `bgem3` | BAAI/bge-m3 (chỉ dense) | 5617a9f6 | thô |
| `aiteam` | AITeamVN/Vietnamese_Embedding | dea33aa1 | thô |
| `bkai_seg` | bkai-foundation-models/vietnamese-bi-encoder | 84f9d9ad | đã tách từ (pyvi), như model card yêu cầu |
| `bkai_raw` | như trên | 84f9d9ad | thô, chỉ để đo ảnh hưởng của tách từ |

**Hybrid (6)**: `bm25` gộp với từng dense bằng RRF (k = 60), như RQ1 cũ. Tên: `hyb_<dense>`.

**Rerank (18)**: lấy top 30 của mỗi hybrid, xếp lại bằng từng reranker, giữ 5. Tên: `hyb_<dense>+<reranker>`.

| Mã | Model | Revision |
|---|---|---|
| `mminilm` | cross-encoder/mmarco-mMiniLMv2-L12-H384-v1 (reranker của RQ1 cũ) | 1427fd65 |
| `bgererank` | BAAI/bge-reranker-v2-m3 | 953dc6f6 |
| `aiteamrr` | AITeamVN/Vietnamese_Reranker | f5369762 |

Tổng 33 cấu hình. Trên GPU, model chạy FP16; ghi lại trong `run_config.json`.

**Chọn baseline tốt nhất cho RQ2–RQ4:** cấu hình có full_evidence@5 cao nhất, **bỏ qua mọi cấu hình dùng bkai** (rò rỉ). Hoà thì chọn cái có độ trễ mỗi câu thấp hơn.

## Bốn câu hỏi con

| Câu con | Đo gì |
|---|---|
| 1a. Họ phương pháp | Cả 33 cấu hình: full_evidence@5, Acc@1 (hit@1), recall@5, MRR@10, nDCG@10, recall@30 và recall@100; CI 95% bootstrap 2.000 mẫu theo câu, seed 42 |
| 1b. Tách từ | `bm25_seg` so với `bm25`; `bkai_seg` so với `bkai_raw` |
| 1c. Phân tích lỗi | Mức trùng từ của câu hỏi = tỉ lệ từ (cùng cách tách token BM25) của câu hỏi có mặt trong điều luật đúng (gộp nếu có hai điều). Chia 788 câu thành ba nhóm bằng nhau theo mức này (cắt theo tam phân vị; chỉ dùng dữ liệu, không dùng kết quả). Báo full_evidence@5 của mọi cấu hình trong từng nhóm. Sau đó người đọc tay 50 câu mà baseline tốt nhất trượt |
| 1d. Chi phí | Thời gian mã hoá kho, mili giây mỗi câu (mã hoá câu hỏi và tìm, rerank riêng), bộ nhớ GPU đỉnh của mỗi model |

**Kiểm định McNemar (chính xác, hai phía), hiệu chỉnh Holm trong một họ so sánh định trước:**
1. mỗi cấu hình (trừ bkai) so với `bm25`;
2. `bm25_seg` so với `bm25`, `bkai_seg` so với `bkai_raw`;
3. mỗi cấu hình rerank so với hybrid của nó khi chưa rerank;
4. baseline tốt nhất so với cấu hình đứng thứ hai và so với pipeline cũ `hyb_minilm+mminilm` (631/788 ở lần chạy 2026-12-09).

## Dự đoán (ghi trước khi chạy)

- P1. Baseline tốt nhất là một hybrid có reranker lớn (`bgererank` hoặc `aiteamrr`), và hơn pipeline cũ 631/788 có ý nghĩa.
- P2. Dense đứng riêng: `aiteam` ≥ `bgem3` > `e5base` > `minilm` (153/788 ở lần trước). `bgem3` đứng riêng hơn `bm25` (596/788).
- P3. `bm25_seg` lệch `bm25` dưới 3 điểm phần trăm, không có ý nghĩa. `bkai_raw` thấp hơn `bkai_seg` trên 10 điểm.
- P4. Ở nhóm trùng từ thấp, `bm25` tụt nhiều nhất, và khoảng cách giữa dense lớn với `bm25` rộng nhất.
- P5. Reranker lớn làm tăng độ trễ nhiều nhất, trên 50 ms mỗi câu trên T4.
- P6. `bkai_seg` cao bất thường so với các dense khác, phù hợp với việc đã thấy câu test.

## Chạy

Cần GPU (Kaggle T4). Trên CPU riêng phần mã hoá 61.425 điều bằng bge-m3 mất nhiều giờ.

```bash
python artifacts/trunglam/rq1/tools/zalo.py /tmp/zalo          # tải dữ liệu đã ghim, viết 4 file như RQ1
python artifacts/zalo-legal/rq1/run.py --dataset-root /tmp/zalo --output-root runs
```

## Thay đổi sau khi chạy

(chưa có)
