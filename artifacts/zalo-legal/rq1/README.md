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

## Kết quả (788 câu test, chạy 2026-12-11)

Kaggle kernel `letrongnhan/zalo-rq1-public-methods` (T4, commit ghim trong notebook). Số đầy đủ ở [`results/metrics.json`](results/metrics.json) và [`results/run_config.json`](results/run_config.json); file xếp hạng (26 MB) ở output của kernel. Xếp theo full_evidence@5 (bằng nhau thì nhanh hơn đứng trước).

**Cấu hình có FE@5 cao nhất trên test trong nhóm chưa ghi nhận rò rỉ là `hyb_aiteam+aiteamrr`** (731/788, so với 631/788 của pipeline cũ `hyb_minilm+mminilm`). [RQ3](../rq3/README.md) dùng `aiteam` dense riêng, chọn trên dev RQ1 (211/240), để tạo pool top-30 trước khi chạy test RQ3.

| Hạng | Cấu hình | Rò rỉ | FE@5 | CI95 | nDCG@10 | hit@1 | recall@30 | ms/câu |
|---|---|---|---|---|---|---|---|---|
| 1 | `hyb_bkai_seg+aiteamrr` | có | 732/788 (0.929) | 0.910–0.945 | 0.869 | 0.766 | 0.988 | 1162 |
| 2 | `hyb_aiteam+aiteamrr` |  | 731/788 (0.928) | 0.909–0.944 | 0.863 | 0.758 | 0.984 | 1191 |
| 3 | `hyb_bkai_raw+aiteamrr` | có | 730/788 (0.926) | 0.907–0.944 | 0.856 | 0.750 | 0.964 | 1154 |
| 4 | `hyb_e5base+aiteamrr` |  | 729/788 (0.925) | 0.905–0.942 | 0.861 | 0.763 | 0.967 | 1165 |
| 4 | `hyb_bgem3+aiteamrr` |  | 729/788 (0.925) | 0.905–0.942 | 0.862 | 0.758 | 0.975 | 1181 |
| 6 | `bkai_seg` | có | 721/788 (0.915) | 0.895–0.933 | 0.843 | 0.720 | 0.968 | 96 |
| 7 | `aiteam` |  | 715/788 (0.907) | 0.887–0.926 | 0.832 | 0.708 | 0.962 | 103 |
| 8 | `hyb_bkai_seg` | có | 711/788 (0.902) | 0.881–0.923 | 0.822 | 0.676 | 0.988 | 701 |
| 9 | `hyb_aiteam` |  | 685/788 (0.869) | 0.845–0.892 | 0.774 | 0.614 | 0.984 | 707 |
| 10 | `hyb_bkai_seg+bgererank` | có | 681/788 (0.864) | 0.839–0.886 | 0.773 | 0.615 | 0.988 | 1162 |
| 11 | `hyb_minilm+aiteamrr` |  | 676/788 (0.858) | 0.831–0.882 | 0.801 | 0.714 | 0.882 | 1020 |
| 12 | `hyb_bkai_raw+bgererank` | có | 674/788 (0.855) | 0.829–0.879 | 0.764 | 0.610 | 0.964 | 1158 |
| 13 | `hyb_aiteam+bgererank` |  | 671/788 (0.852) | 0.826–0.874 | 0.767 | 0.613 | 0.984 | 1194 |
| 14 | `hyb_bgem3+bgererank` |  | 665/788 (0.844) | 0.819–0.867 | 0.760 | 0.609 | 0.975 | 1183 |
| 15 | `hyb_e5base+bgererank` |  | 661/788 (0.839) | 0.813–0.863 | 0.760 | 0.608 | 0.967 | 1168 |
| 16 | `hyb_bgem3` |  | 656/788 (0.832) | 0.805–0.857 | 0.733 | 0.555 | 0.975 | 703 |
| 17 | `bgem3` |  | 640/788 (0.812) | 0.784–0.839 | 0.712 | 0.536 | 0.942 | 99 |
| 18 | `hyb_bkai_raw` | có | 638/788 (0.810) | 0.780–0.835 | 0.702 | 0.522 | 0.964 | 702 |
| 19 | `hyb_bkai_seg+mminilm` | có | 637/788 (0.808) | 0.779–0.835 | 0.709 | 0.524 | 0.988 | 816 |
| 19 | `hyb_minilm+bgererank` |  | 637/788 (0.808) | 0.780–0.835 | 0.728 | 0.585 | 0.882 | 1022 |
| 21 | `hyb_minilm+mminilm` |  | 631/788 (0.801) | 0.772–0.826 | 0.693 | 0.520 | 0.882 | 796 |
| 22 | `hyb_bkai_raw+mminilm` | có | 629/788 (0.798) | 0.768–0.825 | 0.697 | 0.523 | 0.964 | 813 |
| 23 | `hyb_aiteam+mminilm` |  | 616/788 (0.782) | 0.753–0.810 | 0.693 | 0.524 | 0.984 | 823 |
| 24 | `hyb_e5base+mminilm` |  | 611/788 (0.775) | 0.746–0.802 | 0.689 | 0.520 | 0.967 | 812 |
| 25 | `hyb_bgem3+mminilm` |  | 609/788 (0.773) | 0.742–0.801 | 0.692 | 0.523 | 0.975 | 818 |
| 26 | `bm25_seg` |  | 606/788 (0.769) | 0.739–0.798 | 0.650 | 0.452 | 0.931 | 357 |
| 26 | `hyb_e5base` |  | 606/788 (0.769) | 0.740–0.797 | 0.668 | 0.482 | 0.967 | 699 |
| 28 | `bm25` |  | 596/788 (0.756) | 0.726–0.784 | 0.636 | 0.438 | 0.897 | 501 |
| 29 | `bkai_raw` | có | 563/788 (0.714) | 0.683–0.746 | 0.610 | 0.433 | 0.870 | 95 |
| 30 | `e5base` |  | 542/788 (0.688) | 0.654–0.718 | 0.597 | 0.431 | 0.905 | 96 |
| 31 | `tfidf` |  | 442/788 (0.561) | 0.527–0.595 | 0.484 | 0.315 | 0.810 | 469 |
| 32 | `hyb_minilm` |  | 284/788 (0.360) | 0.327–0.393 | 0.320 | 0.181 | 0.882 | 694 |
| 33 | `minilm` |  | 153/788 (0.194) | 0.168–0.220 | 0.166 | 0.112 | 0.261 | 91 |

Mọi reranker chạy ở 512 token. RQ3 sau đó thấy `aiteamrr` được train ở 2.304 token, và đọc 1.024 token tăng nDCG@10 trên dev thêm 0,060 (xem `../rq3/README.md`); các số trên vì vậy là của reranker bị cắt ở 512.

## Chạy

Cần GPU (Kaggle T4). Trên CPU riêng phần mã hoá 61.425 điều bằng bge-m3 mất nhiều giờ.

```bash
python artifacts/trunglam/rq1/tools/zalo.py /tmp/zalo          # tải dữ liệu đã ghim, viết 4 file như RQ1
python artifacts/zalo-legal/rq1/run.py --dataset-root /tmp/zalo --output-root runs
```

## Thay đổi sau khi chạy

(chưa có)
