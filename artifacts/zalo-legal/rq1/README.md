# RQ1 · Phương pháp truy hồi công khai trên Zalo Legal

> Trong báo cáo, thư mục này là phần **chọn baseline** (mục IV.3.1 và VI.1), làm nền cho ba câu hỏi nghiên cứu. Nó không phải RQ1 của báo cáo ([bảng đối chiếu](../README.md#đối-chiếu-với-báo-cáo)).

**Câu hỏi.** Với một GPU T4, các phương pháp truy hồi công khai đánh đổi chất lượng và chi phí ra sao trên văn bản luật tiếng Việt, và mỗi phương pháp hỏng ở loại câu nào?

**Trả lời ngắn** (thêm 25/12/2026, số lấy từ các bảng bên dưới). Baseline được chọn là `aiteam`, tức embedding AITeamVN đứng riêng: 211/240 câu dev và 715/788 câu test có đủ điều đúng trong top 5. BM25 đạt 596/788. Gộp BM25 vào `aiteam` mà không xếp lại thì điểm giảm (685/788). Thêm reranker AITeamVN thì thứ tự trong top 10 tốt hơn, đổi lại mất thêm khoảng nửa giây mỗi câu trên T4. Nhóm lỗi lớn nhất là điều luật dài dạng liệt kê: hai người đọc xếp 15 và 21 trong 50 câu trượt vào nhóm này.

**Từ dùng trong file** (thêm 25/12/2026). Chỉ số và cách kiểm định dùng chung (nDCG@10, hit@1, recall@30, CI95, Holm) được giải thích ở [README chung](../README.md#từ-và-ký-hiệu-dùng-chung). Riêng ở đây:
- **full_evidence@5 (viết tắt FE@5):** số câu, hoặc tỉ lệ câu, có đủ mọi điều đúng trong top 5. "Điều đúng" là điều luật mà bộ dữ liệu gán nhãn là trả lời câu hỏi.
- **RRF:** cách gộp hai bảng xếp hạng (ở đây là BM25 và dense): mỗi bảng cộng cho điều luật 1/(60 + hạng).
- **McNemar:** kiểm định so hai hệ thống trên cùng các câu, chỉ dựa vào những câu mà một bên đạt còn bên kia trượt.
- **RQ1 cũ, RQ1 Trung Lâm:** thí nghiệm trước đó ở [`../../trunglam/rq1/`](../../trunglam/rq1/README.md). **Pipeline cũ:** cấu hình đứng đầu ở đó, `hyb_minilm+mminilm`.
- **NĐ 100:** Nghị định 100/2019/NĐ-CP về xử phạt vi phạm giao thông, chiếm 206/788 câu test.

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

**Rerank (18)**: lấy top 30 của mỗi hybrid, xếp lại bằng từng reranker, giữ 5. Tên: `hyb_<dense>+<reranker>`. Bản 2 thêm 18 cấu hình rerank top 30 của dense đứng riêng, tên `<dense>+<reranker>` (xem "Thay đổi sau khi chạy").

| Mã | Model | Revision |
|---|---|---|
| `mminilm` | cross-encoder/mmarco-mMiniLMv2-L12-H384-v1 (reranker của RQ1 cũ) | 1427fd65 |
| `bgererank` | BAAI/bge-reranker-v2-m3 | 953dc6f6 |
| `aiteamrr` | AITeamVN/Vietnamese_Reranker | f5369762 |

Tổng 33 cấu hình (bản 2: 51). Trên GPU, model chạy FP16; ghi lại trong `run_config.json`.

Tham số không tune: RRF k = 60 là giá trị của bài đề xuất RRF (Cormack và cộng sự, 2009), hầu hết hệ thống dùng nguyên; BM25 k1 = 1,2, b = 0,75 là mặc định kinh điển (Lucene, Elasticsearch).

**Chọn baseline tốt nhất cho RQ2–RQ4:** cấu hình có full_evidence@5 cao nhất, **bỏ qua mọi cấu hình dùng bkai** (rò rỉ). Hoà thì chọn cái có độ trễ mỗi câu thấp hơn. Bản 1 áp luật này trên test; bản 2 áp trên 240 câu dev (xem "Chọn baseline trên dev").

## Bốn câu hỏi con

| Câu con | Đo gì |
|---|---|
| 1a. Họ phương pháp | Cả 33 cấu hình: full_evidence@5, Acc@1 (hit@1), recall@5, MRR@10, nDCG@10, recall@30 và recall@100; CI 95% bootstrap 2.000 mẫu theo câu, seed 42 |
| 1b. Tách từ | `bm25_seg` so với `bm25`; `bkai_seg` so với `bkai_raw` |
| 1c. Phân tích lỗi | Mức trùng từ của câu hỏi = tỉ lệ từ (cùng cách tách token BM25) của câu hỏi có mặt trong điều luật đúng (gộp nếu có hai điều). Chia 788 câu thành ba nhóm bằng nhau theo mức này (cắt theo tam phân vị; chỉ dùng dữ liệu, không dùng kết quả). Báo full_evidence@5 của mọi cấu hình trong từng nhóm. Sau đó người đọc tay 50 câu mà baseline tốt nhất trượt |
| 1d. Chi phí | Thời gian mã hoá kho, mili giây mỗi câu (mã hoá câu hỏi và tìm, rerank riêng), bộ nhớ GPU đỉnh của mỗi model |

Hai giới hạn tìm ra khi rà soát (2026-12-12):
- **1b bị nhiễu bởi stopword.** BM25 dùng code đóng băng từ RQ1 Trung Lâm, code này bỏ một danh sách stopword của dự án doanh nghiệp trước khi chấm (`src/core/retrieval/lexical.py`: có "năm", "bao", "nhiêu", "được", "về", "của", "vinamilk" và stopword tiếng Anh). Sau khi pyvi tách từ, từ ghép như `bao_nhiêu` không còn khớp danh sách nên không bị bỏ. Vì vậy `bm25_seg` và `bm25` khác nhau ở cả tách từ lẫn lượng stopword bị bỏ. Kiểm tra BM25 không stopword: mục 10 của notebook, chỉ trên dev.
- **ms/câu ở 1d chủ yếu đo code Python.** Với dense, phần lớn thời gian là sắp xếp 61.425 điểm mỗi câu bằng `sorted`, nên model từ 118M đến 568M tham số đều ra 91–103 ms/câu. BM25 là vòng lặp Python trên toàn kho (khoảng 500 ms/câu). Báo cáo chi phí chỉ dùng thời gian mã hoá kho (`corpus_encode_seconds`), thời gian rerank (`rerank_ms_per_query`) và bộ nhớ GPU đỉnh.

**Kiểm định McNemar (chính xác, hai phía).** Holm hiệu chỉnh một lần trên toàn bộ phép thử của bốn họ dưới đây gộp lại (đúng như `run.py` làm; chặt hơn hiệu chỉnh riêng từng họ):
1. mỗi cấu hình (trừ bkai và hai cấu hình kiểm tra `nostop`) so với `bm25`;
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

## Kết quả bản 1 (788 câu test, chạy 2026-12-11; 33 cấu hình, reranker sigmoid FP16, chọn trên test)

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

## Chọn baseline trên dev (bản 2, 2026-12-12)

240 câu dev theo [`../split.py`](../split.py), 51 cấu hình, code `a526d0a` (reranker trả logit). Kaggle kernel `letrongnhan/zalo-rq1-dev-selection` (bản 4). Luật chọn giữ nguyên: full_evidence@5 cao nhất, bỏ bkai, hoà thì nhanh hơn.

**Baseline cho RQ2–RQ4: `aiteam`** (AITeamVN/Vietnamese_Embedding đứng riêng, không hybrid, không rerank).

| Cấu hình | FE@5 | nDCG@10 | hit@1 | recall@30 |
|---|---|---|---|---|
| `hyb_bkai_seg+aiteamrr` (rò rỉ, loại) | 212/240 | 0,817 | 0,700 | 0,971 |
| **`aiteam`** | **211/240** | 0,783 | 0,637 | 0,912 |
| `hyb_aiteam+bgererank` | 209/240 | 0,767 | 0,608 | 0,950 |
| `aiteam+aiteamrr` | 208/240 | 0,805 | 0,696 | 0,912 |
| `hyb_aiteam+aiteamrr` (baseline bản 1) | 207/240 | 0,805 | 0,688 | 0,950 |
| `hyb_aiteam` | 201/240 | 0,735 | 0,579 | 0,950 |
| `bm25` | 183/240 | 0,653 | 0,463 | 0,894 |

Các cấu hình đầu chỉ cách nhau 3–4 câu, trong mức nhiễu (`aiteam` so với hạng hai: 8 và 6 câu lệch nhau, McNemar p = 0,79). Reranker không tăng full_evidence@5, nhưng tăng thứ tự trong top 5: `aiteamrr` trên `aiteam` tăng nDCG@10 thêm 0,022 và hit@1 thêm 0,058. full_evidence@5 không tính thứ tự bên trong top 5 nên không thấy phần này.

## Kết quả bản 2 trên test (51 cấu hình, chỉ để báo bảng)

Kaggle kernel `anquocc/commit-6e30506` (T4, notebook ghim `6e30506`), chạy 2026-12-12. Số đầy đủ ở [`results/v2-test/`](results/v2-test/) (`metrics.json`, `run_config.json`, `collapsed_duplicates.json`); băm dữ liệu trùng với bản 1. Không chọn gì trên test: baseline vẫn là `aiteam` (chọn trên dev). Trường `selection` trong `results/v2-test/metrics.json` (`hyb_aiteam+aiteamrr`) là luật chọn áp lên test, chỉ để tham khảo.

Ba cột cuối chấm lại sau khi gộp điều luật trùng chữ (`eval/score.py --collapse-duplicates` trên top 30 đã lưu). Gộp trùng gần như không đổi full_evidence@5 (thêm 0–5 câu), nhưng tăng hit@1 khoảng 0,02–0,03 và nDCG@10 khoảng 0,01 ở các cấu hình có reranker, vì bản trùng không còn chiếm hạng 1. Thứ tự các cấu hình đầu bảng không đổi.

| Hạng | Cấu hình | Rò rỉ | FE@5 | CI95 | nDCG@10 | hit@1 | recall@30 | rerank ms/câu | FE@5 gộp trùng | nDCG@10 gộp | hit@1 gộp |
|---|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `hyb_bkai_seg+aiteamrr` | có | 732/788 | 0,910–0,945 | 0,867 | 0,760 | 0,988 | 500 | 733 | 0,878 | 0,787 |
| 2 | `bkai_seg+aiteamrr` | có | 731/788 | 0,909–0,944 | 0,869 | 0,772 | 0,968 | 435 | 732 | 0,879 | 0,797 |
| 2 | `hyb_aiteam+aiteamrr` |  | 731/788 | 0,909–0,944 | 0,862 | 0,754 | 0,984 | 525 | 731 | 0,872 | 0,780 |
| 4 | `hyb_bkai_raw+aiteamrr` | có | 730/788 | 0,907–0,944 | 0,857 | 0,751 | 0,964 | 490 | 731 | 0,867 | 0,778 |
| 5 | `hyb_e5base+aiteamrr` |  | 729/788 | 0,905–0,942 | 0,859 | 0,755 | 0,967 | 506 | 729 | 0,869 | 0,782 |
| 5 | `hyb_bgem3+aiteamrr` |  | 729/788 | 0,905–0,942 | 0,861 | 0,756 | 0,975 | 518 | 729 | 0,871 | 0,782 |
| 7 | `aiteam+aiteamrr` |  | 726/788 | 0,901–0,939 | 0,852 | 0,746 | 0,962 | 496 | 726 | 0,863 | 0,773 |
| 8 | `bkai_seg` | có | 721/788 | 0,895–0,933 | 0,843 | 0,720 | 0,968 |  | 721 | 0,851 | 0,740 |
| 9 | `bgem3+aiteamrr` |  | 717/788 | 0,888–0,929 | 0,847 | 0,744 | 0,942 | 490 | 717 | 0,857 | 0,770 |
| 10 | `aiteam` |  | 715/788 | 0,887–0,926 | 0,832 | 0,708 | 0,962 |  | 716 | 0,841 | 0,732 |
| 11 | `hyb_bkai_seg` | có | 711/788 | 0,881–0,923 | 0,822 | 0,676 | 0,988 |  | 712 | 0,832 | 0,701 |
| 12 | `bkai_seg+bgererank` | có | 710/788 | 0,879–0,920 | 0,796 | 0,638 | 0,968 | 438 | 711 | 0,805 | 0,659 |
| 13 | `e5base+aiteamrr` |  | 699/788 | 0,864–0,909 | 0,825 | 0,730 | 0,905 | 464 | 699 | 0,835 | 0,758 |
| 14 | `hyb_aiteam` |  | 685/788 | 0,845–0,892 | 0,774 | 0,614 | 0,984 |  | 687 | 0,784 | 0,637 |
| 15 | `bkai_seg+mminilm` | có | 683/788 | 0,841–0,890 | 0,749 | 0,561 | 0,968 | 118 | 684 | 0,757 | 0,580 |
| 16 | `hyb_bkai_seg+bgererank` | có | 681/788 | 0,839–0,886 | 0,770 | 0,609 | 0,988 | 501 | 683 | 0,779 | 0,631 |
| 17 | `aiteam+bgererank` |  | 678/788 | 0,834–0,883 | 0,766 | 0,605 | 0,962 | 498 | 680 | 0,774 | 0,627 |
| 18 | `hyb_minilm+aiteamrr` |  | 676/788 | 0,831–0,882 | 0,802 | 0,717 | 0,882 | 353 | 676 | 0,812 | 0,741 |
| 19 | `bkai_raw+aiteamrr` | có | 674/788 | 0,830–0,881 | 0,799 | 0,714 | 0,870 | 425 | 675 | 0,808 | 0,737 |
| 19 | `hyb_bkai_raw+bgererank` | có | 674/788 | 0,829–0,879 | 0,761 | 0,604 | 0,964 | 495 | 675 | 0,770 | 0,627 |
| 21 | `hyb_aiteam+bgererank` |  | 671/788 | 0,826–0,874 | 0,764 | 0,607 | 0,984 | 529 | 673 | 0,773 | 0,628 |
| 22 | `bgem3+bgererank` |  | 666/788 | 0,819–0,869 | 0,754 | 0,604 | 0,942 | 494 | 667 | 0,762 | 0,626 |
| 23 | `hyb_bgem3+bgererank` |  | 665/788 | 0,819–0,867 | 0,759 | 0,607 | 0,975 | 521 | 667 | 0,767 | 0,627 |
| 24 | `hyb_e5base+bgererank` |  | 661/788 | 0,813–0,863 | 0,759 | 0,603 | 0,967 | 511 | 663 | 0,767 | 0,624 |
| 25 | `hyb_bgem3` |  | 656/788 | 0,805–0,857 | 0,733 | 0,555 | 0,975 |  | 659 | 0,742 | 0,575 |
| 26 | `e5base+bgererank` |  | 653/788 | 0,803–0,853 | 0,742 | 0,598 | 0,905 | 467 | 654 | 0,751 | 0,619 |
| 27 | `bkai_raw+bgererank` | có | 645/788 | 0,791–0,845 | 0,727 | 0,590 | 0,870 | 426 | 645 | 0,734 | 0,609 |
| 28 | `bgem3` |  | 640/788 | 0,784–0,839 | 0,712 | 0,536 | 0,942 |  | 644 | 0,720 | 0,553 |
| 29 | `hyb_bkai_raw` | có | 638/788 | 0,780–0,835 | 0,702 | 0,522 | 0,964 |  | 638 | 0,711 | 0,538 |
| 30 | `hyb_bkai_seg+mminilm` | có | 637/788 | 0,779–0,835 | 0,709 | 0,524 | 0,988 | 131 | 641 | 0,717 | 0,543 |
| 30 | `hyb_minilm+bgererank` |  | 637/788 | 0,780–0,835 | 0,729 | 0,586 | 0,882 | 358 | 638 | 0,737 | 0,605 |
| 32 | `aiteam+mminilm` |  | 635/788 | 0,777–0,832 | 0,704 | 0,529 | 0,962 | 128 | 637 | 0,713 | 0,548 |
| 33 | `hyb_minilm+mminilm` |  | 631/788 | 0,772–0,826 | 0,693 | 0,520 | 0,882 | 111 | 633 | 0,701 | 0,538 |
| 34 | `hyb_bkai_raw+mminilm` | có | 629/788 | 0,768–0,825 | 0,697 | 0,523 | 0,964 | 133 | 634 | 0,706 | 0,542 |
| 35 | `hyb_aiteam+mminilm` |  | 616/788 | 0,753–0,810 | 0,693 | 0,524 | 0,984 | 134 | 619 | 0,701 | 0,543 |
| 36 | `bkai_raw+mminilm` | có | 612/788 | 0,745–0,807 | 0,687 | 0,536 | 0,870 | 119 | 612 | 0,696 | 0,556 |
| 36 | `bgem3+mminilm` |  | 612/788 | 0,746–0,805 | 0,692 | 0,525 | 0,942 | 125 | 615 | 0,700 | 0,546 |
| 38 | `hyb_e5base+mminilm` |  | 611/788 | 0,746–0,802 | 0,689 | 0,520 | 0,967 | 125 | 614 | 0,698 | 0,539 |
| 39 | `hyb_bgem3+mminilm` |  | 609/788 | 0,742–0,801 | 0,692 | 0,523 | 0,975 | 126 | 613 | 0,700 | 0,542 |
| 40 | `bm25_seg` |  | 606/788 | 0,739–0,798 | 0,650 | 0,452 | 0,931 |  | 607 | 0,659 | 0,471 |
| 40 | `hyb_e5base` |  | 606/788 | 0,740–0,797 | 0,668 | 0,482 | 0,967 |  | 609 | 0,677 | 0,501 |
| 42 | `e5base+mminilm` |  | 605/788 | 0,739–0,797 | 0,680 | 0,519 | 0,905 | 122 | 608 | 0,689 | 0,541 |
| 43 | `bm25` |  | 596/788 | 0,726–0,784 | 0,636 | 0,438 | 0,897 |  | 598 | 0,645 | 0,458 |
| 44 | `bkai_raw` | có | 563/788 | 0,683–0,746 | 0,610 | 0,433 | 0,870 |  | 566 | 0,617 | 0,444 |
| 45 | `e5base` |  | 542/788 | 0,654–0,718 | 0,597 | 0,431 | 0,905 |  | 545 | 0,604 | 0,448 |
| 46 | `tfidf` |  | 442/788 | 0,527–0,595 | 0,484 | 0,315 | 0,810 |  | 444 | 0,492 | 0,332 |
| 47 | `hyb_minilm` |  | 284/788 | 0,327–0,393 | 0,320 | 0,181 | 0,882 |  | 289 | 0,326 | 0,192 |
| 48 | `minilm+mminilm` |  | 205/788 | 0,230–0,289 | 0,241 | 0,212 | 0,261 | 101 | 205 | 0,246 | 0,225 |
| 48 | `minilm+aiteamrr` |  | 205/788 | 0,230–0,289 | 0,247 | 0,227 | 0,261 | 230 | 205 | 0,254 | 0,244 |
| 48 | `minilm+bgererank` |  | 205/788 | 0,230–0,289 | 0,247 | 0,227 | 0,261 | 234 | 205 | 0,253 | 0,241 |
| 51 | `minilm` |  | 153/788 | 0,168–0,220 | 0,166 | 0,112 | 0,261 |  | 155 | 0,167 | 0,115 |

Những điểm chính:
- `aiteam` (baseline chọn trên dev) đạt 715/788 trên test. Không tính bkai, có năm cấu hình đứng trên nó, cả năm đều dùng reranker `aiteamrr` (717 đến 731 câu). Hai cấu hình trong số đó lấy ứng viên từ chính `aiteam`: `hyb_aiteam+aiteamrr` 731 (30 câu hơn, 14 câu kém, McNemar p = 0,023 chưa hiệu chỉnh) và `aiteam+aiteamrr` 726 (26 và 15, p = 0,12). Trên test, rerank `aiteam` bằng `aiteamrr` tăng nDCG@10 thêm 0,020 (CI95 bootstrap ghép cặp 0,007–0,033) và hit@1 (71 câu hơn, 41 câu kém, p = 0,006). Tức là trên test reranker có giúp, rõ nhất ở thứ tự trong top 5; trên 240 câu dev thì không thấy ở full_evidence@5.
- `aiteam` đứng riêng hơn hybrid của nó (`hyb_aiteam` 685; 57 câu hơn, 27 câu kém, p = 0,001). Gộp BM25 bằng RRF làm hại dense mạnh.
- `aiteam` hơn pipeline cũ `hyb_minilm+mminilm` (631/788): 104 câu hơn, 20 câu kém, p ≈ 7·10⁻¹⁵; nDCG@10 hơn 0,139.
- `bge-reranker-v2-m3` vẫn làm `hyb_aiteam` tệ đi (685 → 671) cả khi dùng logit, nên không phải do hoà điểm. Mức này giống bản 1 (671).
- Mã hoá kho (61.425 điều, T4, FP16): `minilm` 132 s, `bkai` 200–225 s, `e5base` 266 s, `bgem3` và `aiteam` khoảng 758 s. Rerank 30 ứng viên mỗi câu: `aiteamrr` và `bgererank` khoảng 430–530 ms, `mminilm` khoảng 100–135 ms. Riêng ứng viên lấy từ `minilm` thì hai reranker lớn chỉ mất 230–358 ms.

## Chạy

Cần GPU (Kaggle T4). Trên CPU riêng phần mã hoá 61.425 điều bằng bge-m3 mất nhiều giờ.

```bash
python artifacts/trunglam/rq1/tools/zalo.py /tmp/zalo          # tải dữ liệu đã ghim, viết 4 file như RQ1
python artifacts/zalo-legal/rq1/run.py --dataset-root /tmp/zalo --output-root runs
```

## Lịch sử dùng test

Không thể nói RQ1 "mở test một lần" (tóm tắt ở [README chung](../README.md#chia-traindev-chung-cho-rq2-và-rq3)). Thứ tự thực tế:

1. **Bản 1 (11/12):** 33 cấu hình chạy trên 788 câu test và baseline được **chọn trên test** (`hyb_aiteam+aiteamrr`, 731/788).
2. **Bản 2 (12/12):** sửa lỗi (logit, thêm rerank trên dense, gộp trùng) rồi chọn lại baseline **trên dev** (`aiteam`, 211/240). Quy tắc chọn và tập cấu hình bản 2 được viết **sau khi đã xem số test của bản 1**, nên dev-selection của bản 2 không độc lập hoàn toàn với test. 51 cấu hình được chấm lại trên test chỉ để báo bảng.
3. **Sau RQ1:** RQ2, RQ3, RQ4 và các kiểm tra hậu kiểm (bỏ NĐ 100, CI theo cụm) tiếp tục chấm trên cùng 788 câu.

Cách đọc: thứ hạng giữa các cấu hình đầu bảng (cách nhau 2–3 câu) có thể lạc quan; chênh lệch lớn (dense mạnh so với pipeline cũ, so với BM25) không phụ thuộc vào việc chọn. Kết luận "chọn `aiteam` làm baseline" dựa trên dev, nhưng dev chỉ có 240 câu và đã được thiết kế sau khi thấy test.

## CI95 theo cụm điều luật (hậu kiểm 17/12)

Các câu dùng chung điều đúng không độc lập (788 câu gom thành 442 cụm, cùng cách gom với RQ3). Kernel [anquocc/rq-cluster-check](https://www.kaggle.com/code/anquocc/rq-cluster-check), bảng đầy đủ [results/v2-test/cluster-ci.md](results/v2-test/cluster-ci.md). Làm sau khi đã xem test.

| So sánh | Δ FE@5 (788) | CI95 theo cụm | Δ FE@5 bỏ NĐ 100 (582) | CI95 theo cụm | Δ nDCG@10 (788) | CI95 theo cụm |
|---|---:|---|---:|---|---:|---|
| `aiteam+aiteamrr` − `aiteam` | +0,014 | [−0,004; +0,031] | +0,005 | [−0,012; +0,023] | +0,020 | [+0,003; +0,038] |
| `hyb_aiteam+aiteamrr` − `aiteam` | +0,020 | [−0,002; +0,043] | +0,005 | [−0,013; +0,024] | +0,030 | [+0,009; +0,054] |
| `aiteam` − `hyb_aiteam` | +0,038 | [0,000; +0,078] | +0,072 | [+0,044; +0,101] | +0,058 | [+0,025; +0,089] |
| `aiteam` − `hyb_minilm+mminilm` (pipeline cũ) | +0,107 | [+0,040; +0,164] | +0,098 | [+0,067; +0,131] | +0,139 | [+0,061; +0,199] |
| `aiteam` − `bm25` | +0,151 | [+0,091; +0,205] | +0,189 | [+0,151; +0,230] | +0,196 | [+0,135; +0,240] |
| `hyb_aiteam+aiteamrr` − `aiteam+aiteamrr` | +0,006 | [−0,003; +0,016] | 0,000 | [−0,009; +0,009] | +0,010 | [+0,002; +0,020] |

Cách đọc:
- Kết luận chính đứng vững: `aiteam` hơn pipeline cũ và BM25 rõ ràng, cả khi tính cụm và khi bỏ NĐ 100.
- `aiteam` hơn `hyb_aiteam` trên FE@5: CI theo cụm trên 788 câu chạm 0 (do một cụm lớn của NĐ 100/2019), nhưng rõ ràng khi bỏ NĐ 100 và trên nDCG@10. Nên viết "hybrid không giúp", không viết mạnh hơn.
- Thêm reranker vào `aiteam`: FE@5 không có ý nghĩa theo cụm; nDCG@10 có. Khớp với lý do RQ3/RQ4 đổi chỉ số chính sang nDCG@10.

## Thay đổi sau khi chạy

Ghi ngày 2026-12-12, sau khi đã xem kết quả bản 1 trên test.

1. **Điều luật trùng chữ.** Kho có 715 nhóm điều luật giống hệt nhau về chữ nhưng khác ID (1.452 điều; 379 là bản `nd-cp`/`nđ-cp` của cùng một nghị định, còn lại là các điều chung chung lặp giữa nhiều văn bản), xem [`../dups.py`](../dups.py). Chỉ một bản có nhãn, và bản không nhãn hay đứng trên vì hoà điểm được phá theo thứ tự chữ cái của ID. Bảng chính giữ cách chấm định trước; notebook chấm thêm một bảng coi mỗi nhóm là một điều (`eval/score.py --collapse-duplicates`, mục 8).
2. **Chọn baseline chuyển từ test sang dev.** Bản 1 chọn trên chính test, trong khi bốn cấu hình đầu chỉ cách nhau 2–3 câu (`hyb_aiteam+aiteamrr` so với `hyb_e5base+aiteamrr`: McNemar p = 0,83). Chọn trên test vừa làm số baseline lạc quan, vừa trái quy ước "chỉ chọn trên dev" của RQ2–RQ3. Bản 2 chọn trên 240 câu dev, ra `aiteam` (mục "Chọn baseline trên dev").
3. **Reranker trả logit thay cho sigmoid** (commit `a526d0a`). Ở FP16, sigmoid bão hoà gần 1 nên nhiều điều trong top 30 bị hoà điểm. Trên dev, `aiteamrr` có 42 câu bị hoà điểm trong top 5 khi dùng sigmoid, còn 16 khi dùng logit; nDCG@10 từ 0,801 lên 0,805 (Nhân đo khi sửa). Trên test, số gần như không đổi: `hyb_aiteam+aiteamrr` 731 → 731/788, nDCG@10 0,863 → 0,862; `hyb_aiteam+bgererank` 671 → 671.
4. **Thêm rerank trên dense đứng riêng** (18 cấu hình, tổng 51). Lý do: ở bản 1, `aiteam` đứng riêng (715/788) hơn hybrid của nó (`hyb_aiteam`, 685/788), nên chỉ rerank trên hybrid là thiếu.
5. **Kiểm tra BM25 không stopword** (`run.py --nostop-check`, chỉ trên dev; hai cấu hình `bm25_nostop`, `hyb_nostop_aiteam` không được chọn và không vào họ Holm). Cách đọc định trước: nếu `hyb_nostop_aiteam` vẫn thua hoặc ngang `aiteam` thì kết luận "gộp BM25 không giúp dense mạnh" đứng vững; nếu thắng rõ thì ghi vào hạn chế "BM25 chỉnh cho văn bản luật có thể giúp hybrid". Kết quả trên dev (kernel `anquocc/commit-6e30506`, [`results/v2-dev-nostop/`](results/v2-dev-nostop/)): `bm25_nostop` 187/240 so với `bm25` 183 (7 câu hơn, 3 câu kém, p = 0,34). `hyb_nostop_aiteam` 203/240, hơn `hyb_aiteam` 2 câu (201) nhưng vẫn kém `aiteam` đứng riêng (211; 4 câu hơn, 12 câu kém, p = 0,08; nDCG@10 thấp hơn 0,039, CI95 −0,067 đến −0,010). **Kết luận đứng vững:** bỏ stopword chỉ nhích BM25 lên một chút, và hybrid với BM25 sạch vẫn thua dense mạnh đứng riêng.
6. **Độ trễ:** chỉ báo thời gian mã hoá kho, thời gian rerank và bộ nhớ GPU (xem ghi chú dưới bảng câu con).
7. **Holm:** sửa câu mô tả cho khớp code (hiệu chỉnh chung bốn họ), code không đổi.
8. **Độ dài 512 token giữ nguyên** cho mọi model (bkai 256), dù AITeamVN train ở 2.048 (embedding) và 2.304 token (reranker), và 401/793 cặp câu hỏi và điều đúng của test dài quá 512. Số RQ1 vì vậy là "ở ngân sách 512 token"; RQ3 đo riêng ảnh hưởng của độ dài.
9. **Ghi chú tái lập:** ở revision ghim `5617a9f6` của bge-m3 chỉ có `pytorch_model.bin`; khi chạy, thư viện tải `model.safetensors` từ commit `9a0624b8` (bản chuyển định dạng của cùng trọng số), như `__huggingface_repos__.json` của kernel ghi lại.

## Kết luận các dự đoán (theo bản 2 trên test, kèm dev)

- **P1: đúng một nửa.** Trên test (bản 1 và bản 2), cấu hình cao nhất không rò rỉ là `hyb_aiteam+aiteamrr` (731/788), hơn pipeline cũ có ý nghĩa (111 câu so với 11, p Holm ≈ 2·10⁻²⁰). Nhưng theo luật chọn trên dev, baseline là `aiteam` đứng riêng, không phải hybrid có reranker: trên dev reranker không tăng full_evidence@5, chỉ tăng nDCG@10 và hit@1. `aiteam` vẫn hơn pipeline cũ có ý nghĩa trên test (104 câu so với 20, p ≈ 7·10⁻¹⁵); trên dev là 28 so với 8 (p 0,001, p Holm 0,06).
- **P2: đúng.** Test bản 1: `aiteam` 715 ≥ `bgem3` 640 > `e5base` 542 > `minilm` 153; `bgem3` hơn `bm25` (640 so với 596; p Holm 0,018 ở bản 2). Trên dev `bgem3` và `bm25` ngang nhau (184 và 183/240).
- **P3: đúng, nhưng 1b bị nhiễu stopword** (xem trên). `bm25_seg` hơn `bm25` 10 câu (1,3 điểm, p Holm 1,0). `bkai_raw` thấp hơn `bkai_seg` 158 câu (20 điểm).
- **P4: đúng.** Ở nhóm trùng từ thấp, `bm25` đạt 156/283 so với `aiteam` 248/283 (cách 92 câu); nhóm vừa cách 17, nhóm cao cách 10. Dev cho cùng hình dạng (19, −1, 10).
- **P5: đúng.** Reranker lớn thêm khoảng 430–530 ms mỗi câu trên T4 (30 cặp, 512 token), mMiniLM khoảng 100–135 ms.
- **P6: yếu.** `bkai_seg` chỉ hơn `aiteam` 6 câu trên test (721 so với 715) và thua trên dev (206 so với 211/240), không "cao bất thường". Mặt khác, lời "không train trên Zalo" của AITeamVN chỉ là lời tác giả: model card không công bố dữ liệu train, và tác giả tự đánh giá trên toàn bộ tập train Zalo 2021, nơi GreenNode cắt test ra.

## Kiểm độ nhạy: bỏ câu Nghị định 100/2019 (16/12, sau khi đóng băng)

Nghị định 100/2019/NĐ-CP chiếm 26,1% test (206/788) nhưng chỉ 8,5% train và 9,6% dev (xem [`../README.md`](../README.md)). Chấm lại file xếp hạng test đã lưu trên 582 câu còn lại, không chạy lại model: [`results/v2-test/nd100-sensitivity.md`](results/v2-test/nd100-sensitivity.md).

| Cấu hình | FE@5 cả test (788) | FE@5 bỏ NĐ 100 (582) | nDCG@10 cả test | nDCG@10 bỏ NĐ 100 |
|---|---|---|---|---|
| `aiteam+aiteamrr` | 726 (0,921) | 545 (0,936) | 0,852 | 0,873 |
| `hyb_aiteam+aiteamrr` | 731 (0,928) | 545 (0,936) | 0,862 | 0,876 |
| **`aiteam`** (baseline) | 715 (0,907) | 542 (0,931) | 0,832 | 0,858 |
| `hyb_aiteam` | 685 (0,869) | 500 (0,859) | 0,774 | 0,776 |
| `hyb_minilm+mminilm` (pipeline cũ) | 631 (0,801) | 485 (0,833) | 0,693 | 0,748 |
| `bm25` | 596 (0,756) | 432 (0,742) | 0,636 | 0,651 |

Kết luận RQ1 không đổi: khi bỏ NĐ 100, ba cấu hình đầu (không tính bkai) chỉ cách nhau 3 câu (545, 545 và 542); `aiteam` vẫn hơn hybrid của nó (khoảng cách còn rộng hơn: 542 so với 500) và hơn pipeline cũ. `aiteam` tăng từ 0,907 lên 0,931 khi bỏ nhóm này, khớp với phân tích lỗi: điều dài của Nghị định 100/2019 là chỗ model đọc 512 token thiệt nhất.

## Đọc tay các câu trượt (câu con 1c)

Mẫu 50 trong 73 câu `aiteam` trượt full_evidence@5 trên test (seed 42), xuất bằng [`failures.py`](failures.py): [`results/v2-test/failures-aiteam.md`](results/v2-test/failures-aiteam.md). Thiết kế ở câu con 1c yêu cầu người đọc tay 50 câu. Việc này diễn ra theo ba bước:

1. **13/12:** Claude đọc và phân loại trước (bảng thứ hai bên dưới, giữ để đối chiếu). Đến 16/12 vẫn chưa có người nào đọc lại.
2. **17/12:** Nhân và Huy đọc độc lập cả 50 câu trên phiếu không kèm nhãn của AI ([results/v2-test/human-read/](results/v2-test/human-read/)). Bảng ngay dưới là kết quả của hai người.
3. **18/12:** 12 câu hai người xếp lệch nhau được thống nhất: Claude đề xuất nhóm, chủ đề tài chốt.

**Hai người đọc (17/12/2026).** Nhân (người đọc 1) và Huy (người đọc 2) đọc độc lập cả 50 câu trên [bản toàn văn](results/v2-test/human-read/failures-aiteam-fulltext.md); kết quả ở [phiếu đọc](results/v2-test/human-read/phieu-doc.csv). **Đồng ý 38/50 câu (76%), Cohen's κ = 0,698** (`kappa.py`). Không ai đánh dấu "nhãn gốc sai". Cột `nhom_thong_nhat` (18/12): 12 câu lệch do Claude đề xuất, chủ đề tài chốt 18/12; phân bố sau thống nhất A 16, K 8, D 7, B 6, C 9, M 3, E 1 (xem [README phiếu](results/v2-test/human-read/README.md)). Bảng này thay bảng của Claude khi đưa vào luận văn.

| Nhóm | Nhân | Huy | Cả hai cùng xếp | Ít nhất một người xếp |
|---|---:|---:|---:|---:|
| A. Đáp án nằm sâu trong điều dài dạng liệt kê | 15 | 21 | 15 | 21 |
| B. Đúng văn bản, sai điều | 9 | 2 | 2 | 9 |
| C. Nhãn đáng ngờ | 7 | 9 | 7 | 9 |
| D. Câu hỏi đời thường, phải suy luận | 8 | 8 | 5 | 11 |
| M. Nhiều điều đúng, chỉ tìm được một phần | 3 | 3 | 3 | 3 |
| E. Bản trùng chữ của điều đúng đứng trên | 1 | 1 | 1 | 1 |
| K. Khác (lệch ngữ cảnh, câu hỏi rộng hoặc thiếu chủ thể) | 7 | 6 | 5 | 8 |
| **Tổng** | **50** | **50** | **38** | |

- **Nhóm A lớn nhất với cả hai người: 15 đến 21 câu trên 50.** Cả 21 câu từng được xếp A đều có điều đúng dài hơn 510 token; 15 câu cả hai cùng xếp A thì 12 câu thuộc Nghị định 100/2019. Người đọc không ghi vị trí đoạn trả lời, nên "đáp án nằm sau token 512" vẫn là suy luận, chưa đo từng câu.
- **Nhãn đáng ngờ: 7 câu cả hai cùng xếp C** (stt 8, 11, 24, 28, 30, 35, 48), Huy thêm 2 câu (21, 40).
- **Chỗ lệch chủ yếu quanh nhóm B:** trong 12 câu lệch, 7 câu có một người chọn B. Cả 7 câu đều do Nhân chọn B, còn Huy chọn A ở 3 câu, D ở 3 câu và K ở 1 câu. (Bản trước ngày 18/12 đếm nhầm thành 9 câu.) Ranh giới "đúng văn bản, sai điều" với "điều dài" và "cần suy luận" là chỗ phiếu mô tả chưa đủ rõ.
- So với phân loại của Claude (bảng dưới, 13/12, trên bản cắt 700 ký tự): Claude xếp 25 câu vào A, nhiều hơn cả hai người; C, M, E gần như trùng số; hai người dùng nhóm K thay cho G. Phân loại từng câu của Claude không được lưu, nên chỉ so được số đếm.

Phân loại của Claude (13/12, giữ để đối chiếu):

| Nhóm | Số câu | Điều đúng nằm trong top 30 | Ví dụ |
|---|---|---|---|
| A. Đáp án nằm sâu trong một điều dài dạng liệt kê (khoản, điểm); phần đầu điều chỉ là câu chung | 25 | 15 | 14 câu "Mức phạt hành vi ..." đều có điều đúng là Điều 15 Nghị định 100/2019/NĐ-CP (quản lý, bảo trì kết cấu hạ tầng giao thông đường bộ), thêm 5 câu vào Điều 5, 6 của cùng nghị định; "Khu kinh tế ven biển là gì?" nằm trong điều "Giải thích từ ngữ" |
| B. Đúng văn bản, sai điều (điều lân cận cùng văn bản) | 6 | 5 | hỏi về đình chỉ hoạt động khám chữa bệnh: trả về Điều 32–34 thay vì Điều 28 của Nghị định 50/2019 |
| C. Nhãn đáng ngờ: điều được trả về trả lời được câu hỏi, hoặc khớp hơn điều có nhãn | 7 | 5 | "Xử lý người được tha tù trước thời hạn vi phạm nghĩa vụ": hạng 1 là Điều 69 Luật Thi hành án hình sự, tên điều trùng gần nguyên câu hỏi, nhưng nhãn là Điều 66 |
| D. Câu hỏi đời thường, phải suy luận mới nối được với điều luật | 7 | 1 | "Phạt cọc gấp đôi có đúng luật?" → Điều 328 Bộ luật Dân sự (đặt cọc); "Đốt vàng mã có bị cấm?" |
| M. Câu có hai điều đúng, chỉ tìm được một | 3 | 1 | |
| E. Bản trùng chữ của điều đúng đứng trên | 1 | 1 | `146/2018/nð-cp+27` (chữ ð) đứng hạng 5, bản có nhãn hạng 6 |
| G. Câu hỏi chung chung, nhiều văn bản có điều gần như giống hệt | 1 | 1 | "Nguồn kinh phí của ngân sách trung ương ..." |

Nhận xét:
- **Theo hai người đọc (17/12, κ = 0,698): nhóm A lớn nhất nhưng là 15–21/50, không phải 25/50**; 7 câu nhãn đáng ngờ cả hai cùng xếp. Các nhận xét dưới đây là của bản đọc bằng Claude.
- Nhóm A lớn nhất (25/50) và gắn với giới hạn 512 token: phần nói đúng hành vi thường nằm sau token 512 nên bị cắt. _Ghi chú 17/12 (sau audit ngoài): đây là phân loại của Claude trên bản cắt 700 ký tự (45/53 điều đúng bị cắt, ở 42/50 câu), chưa có bằng chứng vị trí token. Đã đếm: 29/50 câu có điều đúng dài hơn 510 token ([gold-token-length.md](results/v2-test/human-read/gold-token-length.md), kernel [anquocc/rq1-fulltext-review](https://www.kaggle.com/code/anquocc/rq1-fulltext-review)); điều bị cắt chưa có nghĩa đoạn trả lời nằm sau token 512. Sau đó hai người đọc trên [bản toàn văn](results/v2-test/human-read/failures-aiteam-fulltext.md) chỉ xếp 15 và 21 câu vào nhóm A; vị trí của đoạn trả lời trong từng câu vẫn chưa được ghi lại._ Riêng Nghị định 100/2019 chiếm 19/50 câu; tập test có nhiều câu sinh từ từng điểm của cùng một điều dài.
- 29/50 câu có mọi điều đúng nằm trong top 30, nên một reranker đọc được nội dung có thể cứu; khớp với việc rerank bằng `aiteamrr` tăng điểm trên test.
- Nhóm C (7/50) và E (1/50) cho thấy 8/50 câu trượt có thể không phải lỗi của model mà do nhãn chỉ có một điều đúng hoặc do bản trùng.
