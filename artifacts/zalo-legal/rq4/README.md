# RQ4: pipeline nhỏ sau chưng cất có giữ chất lượng khi chuyển sang văn bản luật khác nguồn và miền ngoài luật không?

Trạng thái: **đã chạy, đóng băng 16/12/2026** (xem [Kết quả](#kết-quả) và [Kiểm định](#kiểm-định-theo-kế-hoạch-audit-1612)). Cấu hình model được khoá trước đánh giá chính. Các mục ghi "sau audit", "hậu kiểm" là phân tích bổ sung sau đánh giá, làm khi đã thấy số test; mọi thay đổi ghi ở [Thay đổi sau khi chạy](#thay-đổi-sau-khi-chạy).

> **Cách đọc (ghi chú 25/12/2026).** Trong báo cáo, thư mục này gồm phần ghép hai model nhỏ của RQ1 và toàn bộ RQ2 ([bảng đối chiếu](../README.md#đối-chiếu-với-báo-cáo)). Tên model, chỉ số và cách kiểm định được giải thích ở [Từ và ký hiệu dùng chung](../README.md#từ-và-ký-hiệu-dùng-chung). Thêm ở đây: **ns** = không có ý nghĩa thống kê; **s42, s43, s44** = seed 42, 43, 44; **gold** = điều luật hoặc đoạn được gán nhãn đúng; **multi-gold** = một câu hỏi có thể có nhiều đáp án đúng; **pool** = 30 ứng viên đưa vào reranker; **trimmed** = bản RQ3 đã cắt bớt từ vựng, 25 triệu tham số thay vì 118 triệu; **Δ** = hiệu số.

Thay kế hoạch ghi ngày 2026-12-12 (Zalo + Trung Lâm A/B). Lý do: doanh nghiệp của đề tài là doanh nghiệp luật, vừa trả lời câu hỏi pháp luật vừa trả lời tri thức nội bộ, nên bộ "enterprise" phải là tài liệu của đơn vị pháp lý. Trung Lâm không còn dùng ở RQ4; `artifacts/trunglam/` vẫn đóng băng như cũ.

## Vai trò của từng phần

- **Zalo Legal** là nơi chọn và chốt. RQ1 chọn baseline, RQ2 fine-tune embedding, RQ3 reranker. Cấu hình khoá trước đánh giá chính, nhưng test Zalo không còn sạch: RQ1 V1 chọn baseline trên test (V2 chọn lại trên dev sau khi đã thấy test), RQ2 chấm test thêm một lần cho đối chứng, RQ3 dùng benchmark RQ1 đã xem, RQ4 có nhiều phân tích bổ sung sau đánh giá (xem [Lịch sử dùng test](../rq1/README.md#lịch-sử-dùng-test)). Zalo là baseline của đề tài.
- **Bộ ngoài Zalo** (mục "Dữ liệu ngoài Zalo") là phép thử ngoài miền. Không train, không chỉnh siêu tham số trên nó. Các lần chấm lại (thêm seed, multi-gold, đối chứng MaxP) ghi ở [Thay đổi sau khi chạy](#thay-đổi-sau-khi-chạy).
- Hệ thống sản phẩm đã có truy hồi top 5 và LLM sinh câu trả lời. RQ4 **chỉ đo truy hồi**, không đo chất lượng câu trả lời do LLM sinh.

## Câu hỏi

1. **Cộng dồn.** Embedding fine-tune (RQ2) và reranker (RQ3) có cộng dồn không, hay cái này làm cái kia hết việc? (Bảng 2×2 trên Zalo.)
2. **Chuyển miền.** Lợi ích của fine-tune so với model công khai trên Zalo có giữ nguyên trên tri thức doanh nghiệp luật không? (Cùng bảng 2×2 trên bộ doanh nghiệp, so với Zalo.)

**Câu 2 sau khi đổi dữ liệu (14/12):** bộ doanh nghiệp luật đã bị bỏ (xem [Thay đổi sau khi chạy](#thay-đổi-sau-khi-chạy)). Không bộ nào trong 7 bộ đang dùng là tài liệu nội bộ hay biểu mẫu của công ty luật. Vì vậy câu 2 được đọc là: pipeline nhỏ sau chưng cất (RQ2 e5-small + RQ3 mMiniLM) có giữ được chất lượng khi chuyển sang **văn bản luật khác nguồn** (ALQAC 2023–2025, ViRE) và **ba miền ngoài luật** (CSConDa, EduCoQA, ViHealthQA) không. Kết quả không nói được gì về tài liệu nội bộ của doanh nghiệp luật.

RQ4 **không** so sánh các cách chunking với nhau. Quy tắc chunk ở mục "Quy tắc chunking chung" là một phần của hệ thống, được dùng cho cả hai bộ dữ liệu.

### Dự đoán (ghi trước khi chạy, chỉ nêu hướng)

- D1. Trên Zalo, "cả hai" cho nDCG@10 cao hơn mỗi thành phần riêng, nhưng mức tăng thêm nhỏ hơn tổng hai mức tăng riêng (hai cải tiến chồng nhau một phần).
- D2. Mức tăng của model fine-tune trên bộ doanh nghiệp **nhỏ hơn** trên Zalo, vì model học từ điều luật, không học từ văn phong tư vấn và biểu mẫu.

## Bảng chính: 2×2 trên mỗi bộ dữ liệu

| | reranker công khai | reranker RQ3 |
|---|---|---|
| **embedding công khai** | baseline RQ1 | RQ3 |
| **embedding RQ2** | RQ2 | **cả hai** |

Chạy bảng này hai lần:

| Bộ | Model | Ghi chú |
|---|---|---|
| **Zalo** (test 788) | model RQ2/RQ3 như đã chốt | không train gì thêm; ô baseline và ô RQ3 tái dùng kết quả đã đóng băng |
| **Doanh nghiệp luật** (test của bộ mới) | dùng nguyên model đã train trên Zalo | không train gì trên bộ này (đã chấm lại khi sửa lỗi, xem Thay đổi sau khi chạy) |

Đã bỏ phương án fine-tune tiếp trên dữ liệu doanh nghiệp (Trung Lâm B cũ): bộ mới sẽ nhỏ, và train trên nhãn nhiễu làm kết quả khó diễn giải.

"Công khai" = các thành phần của baseline RQ1 (`DENSE`, `BASE` trong `rq1/config.py`, theo baseline chọn trên dev; hiện là `aiteam` dense riêng, không BM25). Cấu trúc pipeline (top-30, rerank rồi lấy top 5) giống hệt baseline; chỉ thay embedding và/hoặc reranker. Reranker RQ3 dùng đúng cấu hình đã chốt ở RQ3 (xem [README RQ3](../rq3/README.md)).

## Quy tắc chunking chung

Đây là cấu hình chunking của hệ thống; RQ4 không đo nó so với cách khác. Triển khai ở sản phẩm (repo chính, nhánh `chunking/structural`, chưa gộp vào `main`, gồm 4 commit: snapshot chunker cũ, chiến lược `structural`, sửa lỗi gộp chunk, gom nhóm qua trang). Bật bằng `DOCUMENT_CHUNKING_STRATEGY=structural`; mặc định của sản phẩm (`sentence`, 1100 ký tự, chồng lấn 120) giữ nguyên.

1. **Đơn vị tự nhiên là đơn vị nhãn.** Điều luật với văn bản luật; section (theo tiêu đề) với tài liệu doanh nghiệp. Chỉ cắt ở ranh giới `Điều N.`; không cắt theo độ dài.
2. **Đơn vị vượt giới hạn token** (512 với model e5 của sản phẩm, trừ chỗ cho tiền tố) được tầng token cắt thành các cửa sổ, mỗi cửa sổ giữ dòng `Section:`.
3. **Chấm ở mức đơn vị tự nhiên.** Mỗi chunk mang `parent_id` (điều hoặc section); xếp hạng cha theo điểm lớn nhất của các chunk con (MaxP), như RQ3.

Đo trên 61.425 điều Zalo (2026-12-14, tokenizer XLM-R, tiêu đề ghép vào nội dung):

| Chỉ số | Giá trị |
|---|---|
| Độ dài điều (token): trung vị / p90 / p99 / lớn nhất | 223 / 692 / 1.933 / 67.395 |
| Điều vượt 512 token | 10.792 (17,6%) |
| Điều vượt 1.024 token | 2.558 (4,2%) |
| Token bị bỏ khi dense chỉ đọc 512 token đầu (RQ1) | 23,9% tổng số token của kho |
| `structural` cắt nhầm điều ở tầng ký tự | 0 / 61.425 |
| Chunker cũ (sentence 1100) cắt điều | 24.851 điều (40,5%) |

**Điều đã biết là lệch giữa thí nghiệm RQ1–RQ3 và sản phẩm** (chỉ liên quan 17,6% điều dài; điều ngắn thì khớp):

- RQ1 dense chỉ đọc 512 token đầu của điều; sản phẩm đưa mọi cửa sổ vào index (ước tính khoảng 78.954 chunk, so với 61.425 điều, chưa chạy `split_text` thật và chưa tính dòng `Section:`).
- RQ3 dùng MaxP với cửa sổ 512 gối nửa, chỉ ở reranker; sản phẩm cắt cửa sổ với chồng lấn tối đa 32 token ở bước tạo vector.
- Sản phẩm dành 4 token cho tiền tố `passage: `, nên giới hạn nội dung là 506 chứ không phải 510: 153 điều dài 507–510 token bị cắt ở sản phẩm mà không bị cắt ở RQ.
- Số RQ1–RQ3 không đổi (code của chúng không import `core.chunking`). RQ4 phải nêu rõ chênh lệch này khi nói số đo áp dụng được cho sản phẩm.

Ghi chú đối chiếu: README RQ1 viết khoảng 1/4 điều dài hơn giới hạn đầu vào; phép đo ở trên ra 17,6% số điều (23,9% số token). README RQ1 đã đóng băng, không sửa; RQ4 dùng số đo mới này.

## Dữ liệu ngoài Zalo (đã chạy)

Bảy bộ công khai thay cho bộ web công ty luật (xem [Thay đổi sau khi chạy](#thay-đổi-sau-khi-chạy)). Không bộ nào được train thêm. Câu hỏi do người viết, không do LLM sinh.

| Bộ | Lĩnh vực | Câu hỏi | Kho (đơn vị) | Nguồn, giấy phép |
|---|---|---:|---|---|
| ALQAC 2023 | Pháp luật | 305 | 2.249 điều | [nguyenlab/ALQAC](https://huggingface.co/datasets/nguyenlab/ALQAC), gated trên HF; chỉ dùng nội bộ |
| ALQAC 2024 | Pháp luật | 402 | 2.249 điều | như trên |
| ALQAC 2025 | Pháp luật | 809 | 3.363 điều | như trên |
| ALQAC ViRE (đối chiếu) | Pháp luật | 529 (530 trước khi gộp) | 304 điều | [ViRE](https://github.com/longstnguyen/ViRE), CC BY-NC |
| CSConDa | Chăm sóc khách hàng | 953 (mẫu 1.000 từ 8.349, seed 42, trước khi gộp) | 8.349 đoạn | ViRE, CC BY-NC |
| EduCoQA | Giáo dục | 509 (511 trước khi gộp) | 248 đoạn | ViRE, CC BY-NC |
| ViHealthQA | Y tế | 2.013 (test) | 9.885 câu trả lời chuyên gia | [tarudesu/ViHealthQA](https://huggingface.co/datasets/tarudesu/ViHealthQA); chưa kiểm giấy phép |

Cột "Câu hỏi" là số câu được chấm, khớp cột Questions ở Bảng 6.3 của báo cáo. Ở ba bộ của ViRE, các câu trùng nhau được gộp làm một và mọi đoạn đúng của chúng đều được tính (xem [Sửa sau audit ngoài](#sửa-sau-audit-ngoài-rq4-fix-1712)).

Cách dựng: kernel [anquocc/crossdomain-data-prep](https://www.kaggle.com/code/anquocc/crossdomain-data-prep) (v12). ALQAC: kho là `law.json` của từng năm, mỗi Điều một đơn vị; câu hỏi là train + public test GOLD + private test GOLD (2025 không có public test), bỏ câu trùng chữ trong cùng năm. File ALQAC gốc tải từ HF rồi đưa lên Kaggle dataset private [anquocc/alqac-hf](https://www.kaggle.com/datasets/anquocc/alqac-hf), vì Kaggle không chuyển được token HF vào kernel chạy qua API. Kiểm rò rỉ với Zalo train: 1 câu ALQAC 2025 gần trùng một câu Zalo train (Jaccard ≥ 0,8). Số "0 điều đúng trùng văn bản" ghi trước đây là sai: prep.py băm "tiêu đề + nội dung" của Zalo nhưng chỉ băm nội dung của ALQAC, nên không bao giờ khớp. Kiểm lại ngày 16/12 (kernel [anquocc/rq4-fix](https://www.kaggle.com/code/anquocc/rq4-fix), so tập từ sau khi bỏ "Điều N.", Jaccard ≥ 0,8; ở ngưỡng 0,95 ra cùng số): câu có điều đúng trùng một điều đúng của Zalo train là 26/305 (ALQAC 2023), 31/402 (2024), 33/809 (2025), 19/530 (ViRE), tức 4–9%. Các câu này không bị bỏ; kết quả ALQAC vì vậy hơi lạc quan cho model đã fine-tune trên Zalo.

Đã loại: web công ty luật (điều khoản TVPL và LuatVietnam cấm thu thập tự động và dùng cho AI, câu hỏi phải do LLM soạn); Trung Lâm (câu hỏi do máy sinh, kappa người chấm 0,175); ViDAR (codebook ghi câu hỏi do model sinh).

## Cách chấm

- Tái dùng `rq3/pools.py`, `rq3/rerank.py`, `eval/score.py` (chỉ thêm chọn embedding RQ2). Bộ ngoài Zalo phải ở định dạng 4 file mà `trunglam/rq1/tools/data.py:load` đọc được (`corpus.jsonl`, `queries.jsonl`, `qrels.tsv`, `evidence_bundles.jsonl`; mỗi đơn vị có `metadata.source_page_id`).
- Truy hồi trên chunk, rồi gộp về cha bằng điểm lớn nhất, ghi file xếp hạng theo ID cha, chấm với `eval/score.py`.
- **Chính:** nDCG@10. **Phụ:** full_evidence@5 (khớp 5 kết quả sản phẩm hiển thị), hit@1, recall@30, ms/câu.
- Zalo: thêm `--collapse-duplicates`, báo cả hai bản.
- So sánh định trước, một họ cho mỗi bộ dữ liệu, hiệu chỉnh Holm trong họ:
  - "cả hai" so với baseline; "cả hai" so với RQ2 (reranker còn thêm gì); "cả hai" so với RQ3 (embedding còn thêm gì).
- nDCG@10: hiệu trung bình, CI95 bootstrap ghép cặp (2.000 lần, seed 42), p hoán vị đổi dấu (10.000). hit@1 và full_evidence@5: McNemar chính xác.
- **Chuyển miền (câu hỏi 2):** hai bộ có tập câu hỏi khác nhau nên không ghép cặp được. So "mức tăng của model fine-tune" giữa hai bộ bằng bootstrap không ghép cặp: lấy mẫu lại từng bộ riêng, báo CI95 của chênh lệch hai mức tăng.
- "Tương đương": ngưỡng của RQ3 (TOST, Δ = 0,03 nDCG@10, CI90 trong ±0,03). Không đạt thì không viết "ngang".

## Kết quả

Kernel: [anquocc/crossdomain-eval-2x2](https://www.kaggle.com/code/anquocc/crossdomain-eval-2x2) (v3, 15/12) cho 7 bộ ngoài Zalo; [anquocc/zalo-rq2rq3-test](https://www.kaggle.com/code/anquocc/zalo-rq2rq3-test) (16/12) cho ô RQ2 + RQ3 trên Zalo test. Log đầy đủ: [results/](results/). Số là nDCG@10, trung bình 3 seed (42, 43, 44); ± là độ lệch chuẩn giữa 3 seed; Δ là so với cùng embedding không rerank.

**Ngoài Zalo**

| Bộ | aiteam | + aiteamrr | + RQ3 MaxP | + RQ3 trimmed | RQ2 | RQ2 + aiteamrr | RQ2 + RQ3 | RQ2 − aiteam |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| ALQAC 2023 (305) | 0,911 | 0,930 | 0,949 ± 0,004 | 0,949 ± 0,004 | 0,877 ± 0,003 | 0,927 ± 0,002 | 0,944 ± 0,003 | −0,034 |
| ALQAC 2024 (402) | 0,907 | 0,925 | 0,921 ± 0,005 | 0,920 ± 0,005 | 0,866 ± 0,003 | 0,924 ± 0,002 | 0,917 ± 0,002 | −0,041 |
| ALQAC 2025 (809) | 0,894 | 0,924 | 0,926 ± 0,002 | 0,926 ± 0,002 | 0,858 ± 0,003 | 0,927 ± 0,001 | 0,925 ± 0,001 | −0,036 |
| ALQAC ViRE, đối chiếu (530) | 0,956 | 0,967 | 0,977 ± 0,002 | 0,977 ± 0,002 | 0,953 ± 0,002 | 0,970 | 0,978 ± 0,001 | −0,003 (ns) |
| CSConDa (1.000) | 0,264 | 0,325 | 0,317 ± 0,002 | 0,303 ± 0,003 | 0,203 ± 0,001 | 0,282 ± 0,006 | 0,271 ± 0,010 | −0,061 |
| EduCoQA (511) | 0,330 | 0,338 | 0,387 ± 0,003 | 0,390 ± 0,002 | 0,378 ± 0,004 | 0,338 | 0,394 ± 0,004 | +0,048 |
| ViHealthQA (2.013) | 0,511 | 0,510 | 0,511 ± 0,008 | 0,512 ± 0,007 | 0,476 ± 0,003 | 0,503 | 0,499 ± 0,008 | −0,036 |

Recall@30 của `aiteam` là 0,47–0,73 ở CSConDa, EduCoQA, ViHealthQA và 0,98–1,00 ở ALQAC. RQ2 có recall@30 cao hơn `aiteam` ở ViRE và EduCoQA, thấp hơn ở 5 bộ còn lại. CI95 của Δ RQ2 − aiteam không chứa 0 ở 6/7 bộ; ViRE là bộ duy nhất không có ý nghĩa (−0,003). Chi tiết CI và p trong log của kernel.

Ba dòng ALQAC ViRE, CSConDa và EduCoQA ở bảng trên chấm trước khi gộp câu trùng, mỗi câu một gold; số sau khi gộp câu hỏi trùng (multi-gold) ở mục [Sửa sau audit ngoài](#sửa-sau-audit-ngoài-rq4-fix-1712). Hướng kết luận không đổi.

**Zalo test (788 câu)**

| Cấu hình | nDCG@10 | FE@5 | hit@1 | recall@30 |
|---|---:|---:|---:|---:|
| `aiteam` không rerank (baseline RQ1) | 0,832 | 715 | 0,708 | 0,962 |
| `aiteam` + `aiteamrr` 512 | 0,852 | 726 | 0,746 | 0,962 |
| `aiteam` + RQ3 MaxP (3 seed) | 0,840 ± 0,004 | 731 | 0,704 | 0,962 |
| RQ2 không rerank (3 seed) | 0,787 ± 0,003 | 698 | 0,630 | 0,977–0,982 |
| RQ2 + `aiteamrr` 512 (3 seed) | 0,864 ± 0,001 | 732 | 0,755 | 0,977–0,982 |
| **RQ2 + RQ3 MaxP (3 seed)** | **0,854 ± 0,005** | 747 | 0,715 | 0,977–0,982 |

`aiteam` 0,832 và `aiteamrr` 0,852 khớp RQ1 và RQ3; `aiteam` + RQ3 0,840 khớp RQ3; RQ2 0,785–0,792 khớp RQ2 (sai khác ≤ 0,001). Gộp điều trùng (`--collapse-duplicates`): `aiteam` 0,841, `aiteamrr` 0,863, `aiteam` + RQ3 0,845–0,853, RQ2 0,792–0,799, RQ2 + RQ3 0,857–0,868; kết luận không đổi.

### Kiểm định theo kế hoạch (audit 16/12)

Kernel [anquocc/rq4-audit](https://www.kaggle.com/code/anquocc/rq4-audit), script [scripts/rq4_audit.py](scripts/rq4_audit.py), log [results/rq4-audit-20261216.md](results/rq4-audit-20261216.md). Chấm lại đúng các run đã lưu, không chạy lại model (trừ e5-small gốc). "Cả hai" = RQ2 seed s + RQ3 seed s.

**Họ so sánh của "cả hai", Holm trên 9 phép/bộ (3 đối thủ × 3 seed).** Có ý nghĩa sau Holm:

| Bộ | Cả hai − `aiteam`+`aiteamrr` | Cả hai − RQ2+`aiteamrr` | Cả hai − `aiteam`+RQ3 |
|---|---|---|---|
| Zalo test | ns (−0,004 đến +0,006) | ns | +0,011 / +0,012 / +0,017; chỉ s44 qua Holm |
| ALQAC 2023, 2024, 2025, ViRE | ns | ns (s44 ALQAC 2023 p=0,014, mất sau Holm) | ns |
| CSConDa | **−0,047 đến −0,065** | ns ở s42, s43; s44 −0,015 qua Holm (p 0,043; sửa 25/12) | **−0,040 đến −0,055** |
| EduCoQA | **+0,052 đến +0,058** | **+0,052 đến +0,059** | ns |
| ViHealthQA | ns | ns | −0,010 đến −0,013; chỉ s43 qua Holm |

**RQ3 so với `aiteamrr` 512 (cùng pool `aiteam`), TOST ±0,03, CI90; xem đối chứng MaxP ở mục sau, đổi kết luận trên Zalo.** Tương đương ở cả 3 seed trên Zalo, ALQAC 2024, ALQAC 2025, ViRE, CSConDa, ViHealthQA. ALQAC 2023: RQ3 cao hơn +0,018 và +0,023 (s42, s44; không tương đương), s43 tương đương. EduCoQA: RQ3 cao hơn +0,047 đến +0,052 (CI90 không chạm 0). Trên Zalo RQ3 thấp hơn `aiteamrr` 0,009–0,016, vẫn trong biên.

**Chuyển miền (mức tăng trên bộ − mức tăng trên Zalo, bootstrap không ghép cặp, CI95).**
- RQ2 − `aiteam`: không khác Zalo ở ALQAC 2023–2025, CSConDa, ViHealthQA; tốt hơn ở EduCoQA (+0,09) và ViRE (+0,04).
- RQ3 − `aiteamrr`: lớn hơn Zalo ở ALQAC 2023 (+0,03), EduCoQA (+0,06), ViRE (+0,02 ở 2/3 seed); các bộ khác ns.
- Cả hai − `aiteam`+`aiteamrr`: kém hơn Zalo ở CSConDa (−0,04 đến −0,07), tốt hơn ở EduCoQA (+0,05); còn lại ns (ViHealthQA s44 −0,024, sát 0).

**Đối chứng e5-small gốc (post-hoc, không có trong kế hoạch).** `intfloat/multilingual-e5-small` rev `614241f6`, MaxP 512, tiền tố `query: `/`passage: ` giống RQ2.

> Ghi chú 18/12: bảng đối chứng e5-small gốc dưới đây chấm trên qrels single-gold cũ; không ghép với số multi-gold của bảng sửa (CSConDa 0,221 so với 0,203). Phép RQ2 − gốc được tính cùng single-gold.

| Bộ | e5-small gốc nDCG@10 | RQ2 − gốc (s42 / s43 / s44) |
|---|---:|---|
| Zalo test | 0,701 | +0,086 / +0,090 / +0,084 |
| ALQAC 2023 | 0,834 | +0,040 / +0,045 / +0,044 |
| ALQAC 2024 | 0,826 | +0,038 / +0,043 / +0,042 |
| ALQAC 2025 | 0,812 | +0,044 / +0,049 / +0,047 |
| ViRE | 0,951 | ns (+0,001 đến +0,004) |
| CSConDa | 0,179 | +0,024 / +0,026 / +0,023 |
| EduCoQA | 0,364 | +0,010 / +0,018 / +0,014 (chỉ s43 có ý nghĩa) |
| ViHealthQA | 0,480 | ns (−0,002 đến −0,007) |

e5-small gốc trên Zalo test khớp số của RQ2 (0,701). Quy trình fine-tune kết hợp chưng cất cải thiện e5-small trên một số miền ngoài Zalo, ít hơn trên Zalo. Đóng góp riêng của chưng cất khi chuyển miền chưa được xác định: đối chứng này so e5-small gốc với model đã qua cả fine-tune lẫn chưng cất, còn đối chứng tách riêng chưng cất của RQ2 chỉ chạy trên Zalo. Khoảng cách RQ2 với `aiteam` phù hợp với giả thuyết model nhỏ hơn, chưa phải kết luận nhân quả.

### Sửa sau audit ngoài (rq4-fix, 17/12)

Kernel [anquocc/rq4-fix](https://www.kaggle.com/code/anquocc/rq4-fix) (v3, public), script [scripts/rq4_fix.py](scripts/rq4_fix.py), log [results/rq4-fix-20261217.md](results/rq4-fix-20261217.md). Bốn việc, đều sau khi đã thấy số của audit 16/12.

**1. Multi-gold cho bộ ViRE.** CSConDa có câu hỏi lặp lại với đoạn ngữ cảnh khác nhau, mỗi dòng chỉ giữ một gold nên một đoạn đúng khác bị chấm sai. Gộp theo câu hỏi đã chuẩn hoá: CSConDa 1.000 → 953 câu (311 câu có hơn một gold, thêm 590 gold); EduCoQA 511 → 509 (thêm 1 gold); ALQAC ViRE 530 → 529.

| Bộ (multi-gold) | aiteam | + aiteamrr | + RQ3 | + RQ3 trimmed | RQ2 | RQ2 + aiteamrr | RQ2 + RQ3 |
|---|---:|---:|---:|---:|---:|---:|---:|
| CSConDa (953) | 0,280 | 0,352 | 0,338 | 0,326 | 0,221 | 0,306 | 0,291 |
| EduCoQA (509) | 0,330 | 0,339 | 0,388 | 0,390 | 0,379 | 0,338 | 0,395 |

Số tăng đều khoảng 0,02 ở CSConDa; thứ tự giữa các cấu hình giữ nguyên. RQ3 trimmed thấp hơn bản đủ vocab 0,0125 ở CSConDa (văn bản hỗ trợ khách hàng nhiều từ tiếng Anh, ký hiệu); ở các bộ khác hai bản lệch nhau tối đa 0,003 (sửa 25/12, câu cũ ghi "bằng nhau").

**2. Kiểm rò rỉ ALQAC → Zalo train làm lại.** Kiểm cũ ghi "0 trùng" là do lỗi băm. Kiểm mới: Jaccard trên tập từ, bỏ tiền tố "Điều N.", so gold ALQAC với gold của Zalo train. Câu có gold trùng (≥ 0,8, và cũng ≥ 0,95): ALQAC 2023 26/305, 2024 31/402, 2025 33/809, ViRE 19/530 (4–9%). Đây là kiểm tra gần trùng dựa trên tập ứng viên: với mỗi gold, script chỉ tính Jaccard trên 20 điều Zalo train có nhiều từ chung nhất (`most_common(20)`), nên không bảo đảm tìm được điều có Jaccard lớn nhất; số trên là cận dưới, không phải loại bỏ rò rỉ hoàn toàn. Các câu này không bị bỏ; số ALQAC vì vậy có thể hơi lạc quan cho RQ2/RQ3, vốn train trên Zalo.

**3. Đối chứng MaxP.** RQ3 chạy MaxP còn `aiteamrr` ở audit chỉ đọc 512 token đầu, nên so sánh chưa công bằng. Thêm `aiteamrr` MaxP (cùng cửa sổ 510, bước 256) trên pool `aiteam`, và pool `aiteam` MaxP.

Zalo test (788 câu):

| Cấu hình | nDCG@10 | FE@5 | hit@1 | recall@30 |
|---|---:|---:|---:|---:|
| `aiteam` (512) | 0,832 | 0,907 | 0,708 | 0,962 |
| `aiteam` + `aiteamrr` 512 | 0,852 | 0,921 | 0,746 | 0,962 |
| `aiteam` + `aiteamrr` MaxP | 0,869 | 0,948 | 0,751 | 0,962 |
| `aiteam` + RQ3 MaxP (3 seed) | 0,840 | 0,927 | 0,704 | 0,962 |
| RQ2 + RQ3 MaxP (3 seed) | 0,854 | 0,948 | 0,715 | 0,980 |
| `aiteam` MaxP, không rerank | 0,854 | 0,945 | 0,716 | 0,986 |
| `aiteam` MaxP + RQ3 MaxP (3 seed) | 0,857 | 0,948 | 0,716 | 0,986 |
| **`aiteam` MaxP + `aiteamrr` MaxP** | **0,887** | **0,968** | **0,767** | 0,986 |

Riêng việc cho `aiteam` đọc hết điều (MaxP) đã đưa nDCG@10 từ 0,832 lên 0,854, ngang RQ2 + RQ3. Khi áp dụng MaxP cho cả hai embedding, lợi thế quan sát được của RQ2 biến mất. Kết quả cho thấy khác biệt về ngân sách đọc là một yếu tố gây nhiễu quan trọng; phần đóng góp riêng của recall, của thứ hạng ứng viên và của chất lượng embedding chưa được tách (ghi chú 17/12 sau audit ngoài). Ngoài Zalo, MaxP gần như không đổi gì: đoạn của CSConDa, EduCoQA, ViHealthQA ngắn hơn 512 token; ALQAC tăng 0,003–0,009 ở pool, ≤ 0,002 sau rerank.

**RQ3 so với `aiteamrr`, TOST ±0,03 trên trung bình 3 seed (CI90).**

| Bộ | RQ3 − `aiteamrr` 512 | RQ3 − `aiteamrr` MaxP |
|---|---|---|
| Zalo test | −0,012, tương đương | **−0,029 [−0,038; −0,019], chưa chứng minh được tương đương trong ±0,03** (CI90 cắt −0,03; pool MaxP: −0,031) |
| ALQAC 2023 | +0,018, RQ3 hơn | +0,008, tương đương |
| ALQAC 2024 | −0,004, tương đương | −0,014, tương đương |
| ALQAC 2025 | +0,002, tương đương | −0,007, tương đương |
| ALQAC ViRE | +0,010, tương đương | +0,002, tương đương |
| CSConDa (multi-gold) | −0,014, tương đương | −0,014, tương đương |
| ViHealthQA | +0,001, tương đương | 0,000, tương đương |
| EduCoQA (multi-gold) | +0,049, RQ3 hơn | +0,043 [+0,027; +0,059], RQ3 hơn |

Khi hai reranker cùng đọc MaxP, trên Zalo RQ3 kém `aiteamrr` khoảng 0,03, khớp kết quả riêng của RQ3. Ngoài Zalo RQ3 tương đương `aiteamrr` MaxP ở pháp luật (ALQAC), CSConDa, ViHealthQA, và hơn ở EduCoQA. Bốn bộ ALQAC cùng một miền nên chỉ đếm là một miền, không phải bốn bằng chứng độc lập.

**4. Kiểm định trên trung bình seed.** Audit 16/12 làm Holm trên 9 phép/bộ (3 đối thủ × 3 seed), coi mỗi seed như một phép. Nay chấm trên trung bình 3 seed, Holm trên 3 phép/bộ, kèm số seed có p < 0,05 cùng dấu.

| Bộ | Cả hai − `aiteam`+`aiteamrr` 512 | Cả hai − RQ2+`aiteamrr` | Cả hai − `aiteam`+RQ3 |
|---|---|---|---|
| Zalo test | +0,001, ns | −0,010, ns | **+0,014**, p_holm 0,031, 3/3 seed |
| ALQAC 2023, 2024, 2025, ViRE | ns | ns | ns |
| CSConDa (multi-gold) | **−0,061**, 3/3 | **−0,016**, 3/3 | **−0,047**, 3/3 |
| EduCoQA (multi-gold) | **+0,056**, 3/3 | **+0,056**, 3/3 | ns |
| ViHealthQA | ns | ns | **−0,011**, p_holm 0,012, 3/3 |

Chuyển miền (mức tăng trên bộ − mức tăng trên Zalo, CI95): RQ2 − `aiteam` không khác Zalo trừ ViRE (+0,042) và EduCoQA (+0,093). RQ3 − `aiteamrr` MaxP lớn hơn Zalo ở ALQAC 2023 (+0,036), 2025 (+0,021), ViRE (+0,031), EduCoQA (+0,071), ViHealthQA (+0,028); ns ở ALQAC 2024, CSConDa. Cả hai − `aiteam`+`aiteamrr`: CSConDa −0,063, EduCoQA +0,055, còn lại ns.

### Hậu kiểm theo cụm điều luật (17/12, sau rà soát học thuật)

Kernel [anquocc/rq-cluster-check](https://www.kaggle.com/code/anquocc/rq-cluster-check) (CPU, chỉ chấm lại ranking đã lưu), script [scripts/rq_cluster.py](scripts/rq_cluster.py), log [results/rq-cluster-check-20261217.md](results/rq-cluster-check-20261217.md). Cụm = các câu dùng chung ít nhất một điều đúng, kể cả bắc cầu (Zalo test 442 cụm, giống RQ3). nDCG@10 trung bình 3 seed theo câu, rồi bootstrap theo cụm. Làm sau khi đã xem test.

**Tương tác 2×2.** Embedding (0 = `aiteam`, 1 = RQ2) × reranker (0 = `aiteamrr` 512, 1 = RQ3 MaxP), `I = Y11 − Y10 − Y01 + Y00` trên từng câu:

| Bộ | Y00 | Y01 | Y10 | Y11 | I | CI95 theo cụm |
|---|---:|---:|---:|---:|---:|---|
| Zalo test | 0,852 | 0,840 | 0,864 | 0,854 | +0,002 | [−0,012; +0,024] |
| ALQAC 2023 | 0,930 | 0,949 | 0,927 | 0,944 | −0,002 | [−0,006; +0,002] |
| ALQAC 2024 | 0,925 | 0,921 | 0,924 | 0,917 | −0,002 | [−0,006; +0,002] |
| ALQAC 2025 | 0,924 | 0,926 | 0,927 | 0,925 | −0,004 | [−0,009; 0,000] |
| ALQAC ViRE | 0,967 | 0,977 | 0,970 | 0,978 | −0,002 | [−0,005; +0,002] |
| CSConDa | 0,352 | 0,338 | 0,306 | 0,291 | −0,002 | [−0,012; +0,009] |
| EduCoQA | 0,339 | 0,388 | 0,338 | 0,395 | +0,007 | [−0,006; +0,021] |
| ViHealthQA | 0,510 | 0,511 | 0,503 | 0,499 | −0,005 | [−0,012; +0,002] |

Chưa phát hiện bằng chứng thống kê về tương tác giữa hai thành phần trên cả tám bộ dữ liệu. Các ước lượng điểm gần 0 (I ≈ +0,0023 trên Zalo), nhưng khoảng tin cậy vẫn cho phép tồn tại hiệu ứng tương tác nhỏ (ghi chú 17/12: câu cũ "không bộ nào có tương tác" đã nói quá). Bảng này trộn hai ngân sách đọc (`aiteamrr` 512, RQ3 MaxP); bảng 2×2 cùng MaxP thiếu ô RQ2 + `aiteamrr` MaxP (xem Hạn chế).

**Ba so sánh chính với CI theo cụm (Zalo test).** Cả hai − `aiteam`+`aiteamrr`: +0,002 [−0,047; +0,070]. Cả hai − RQ2+`aiteamrr`: −0,010 [−0,056; +0,050]. Cả hai − `aiteam`+RQ3: **+0,014 [−0,006; +0,047]**, có ý nghĩa theo câu nhưng **không còn ý nghĩa theo cụm**; kết luận "+0,014" ở rq4-fix không đứng vững khi tính câu chung điều luật. RQ3 − `aiteamrr` MaxP: −0,029 [−0,045; −0,010], vẫn có ý nghĩa. Ngoài Zalo, CI theo cụm gần CI theo câu và không đổi kết luận nào (CSConDa mỗi câu là một cụm).

**ALQAC bỏ câu có gold trùng Zalo train (Jaccard ≥ 0,8).**

| Bộ | Câu trước → sau | RQ2 − `aiteam` (sau) | RQ3 − `aiteamrr` MaxP (sau) | Cả hai − `aiteam`+`aiteamrr` (sau) |
|---|---|---|---|---|
| ALQAC 2023 | 305 → 279 | −0,045 [−0,067; −0,022] | +0,008 [−0,005; +0,021] | +0,008 [−0,009; +0,025] |
| ALQAC 2024 | 402 → 371 | −0,049 [−0,070; −0,030] | −0,013 [−0,029; +0,002] | −0,012 [−0,031; +0,005] |
| ALQAC 2025 | 809 → 776 | −0,041 [−0,060; −0,022] | −0,008 [−0,018; +0,002] | −0,002 [−0,016; +0,011] |
| ALQAC ViRE | 529 → 510 | −0,002 [−0,015; +0,012] | +0,002 [−0,006; +0,011] | +0,011 [−0,002; +0,026] |

Bỏ câu rò rỉ không đổi hướng kết luận nào; RQ2 kém `aiteam` thêm khoảng 0,005–0,011, đúng hướng nếu câu trùng Zalo train từng giúp RQ2.

**Câu hỏi trùng giữa các năm ALQAC.** Cả 305 câu của ALQAC 2023 đều có trong ALQAC 2025, 303 câu có trong ALQAC 2024; 2024 và 2025 chung 303 câu. Ba bộ chỉ có 908 câu khác nhau, nên ALQAC phải đếm là **một** bằng chứng về luật khác nguồn, không phải ba.

### Kết luận RQ4

Theo số sau rq4-fix (17/12):

1. **Reranker quyết định nhiều hơn embedding.** Sau rerank, khoảng cách giữa RQ2 và `aiteam` gần như biến mất ở ALQAC và Zalo.
2. **RQ3 gần bằng `aiteamrr` chứ không hơn.** Khi cả hai đọc MaxP, RQ3 kém `aiteamrr` 0,029 trên Zalo (chưa chứng minh được tương đương trong ±0,03), tương đương ở ALQAC, CSConDa, ViHealthQA, hơn ở EduCoQA (+0,043). Không viết "RQ3 ≥ `aiteamrr`". Lợi thế thực tế của RQ3 là model nhỏ hơn (chưa đo độ trễ toàn pipeline; riêng bước rerank RQ3 đã đo trên T4: 225 so với 1.258 ms/câu). _Ghi chú 25/12: độ trễ toàn pipeline đã đo ngày 21/12, xem [Hạn chế](#hạn-chế)._
3. **Ngân sách đọc là yếu tố gây nhiễu lớn trên Zalo.** `aiteam` MaxP + `aiteamrr` MaxP cho 0,887, cao nhất trong mọi cấu hình đã chạy; `aiteam` MaxP không rerank (0,854) đã ngang RQ2 + RQ3, nên khi cả hai embedding cùng MaxP thì lợi thế của RQ2 biến mất. Chưa tách được phần do recall, thứ hạng ứng viên hay chất lượng embedding.
4. **RQ2 + RQ3 không hơn `aiteam` + `aiteamrr`** ở Zalo và ALQAC; hơn ở EduCoQA, kém ở CSConDa. Cấu hình nào tốt nhất phụ thuộc miền. Chưa thấy bằng chứng tương tác giữa hai model fine-tune (I gần 0 ở mọi bộ, nhưng CI vẫn cho phép tương tác nhỏ). Mức hơn +0,014 của RQ2 + RQ3 so với `aiteam` + RQ3 trên Zalo không còn ý nghĩa khi bootstrap theo cụm điều luật.
5. **Quy trình fine-tune kết hợp chưng cất cải thiện e5-small trên một số miền ngoài Zalo**, so với e5-small gốc: +0,04 ở ALQAC, +0,02 ở CSConDa, ~0 ở ViRE và ViHealthQA, so với +0,09 trên Zalo. Đóng góp riêng của chưng cất khi chuyển miền chưa được xác định (đối chứng gộp fine-tune và chưng cất). RQ3 tụt so với `aiteamrr` trên Zalo nhiều hơn ngoài Zalo.

### So với dự đoán

- **D1 (cả hai cao hơn từng thành phần, mức tăng thêm nhỏ hơn tổng hai mức tăng riêng):** chưa được ủng hộ đầy đủ. Phân rã 2×2 trên Zalo, so với `aiteam` + `aiteamrr` 512 (Y00 0,8522): đổi embedding sang RQ2 +0,0113 (Y10 0,8635), đổi reranker sang RQ3 −0,0121 (Y01 0,8401), tổng hai mức −0,0008; đổi cả hai +0,0015 (Y11 0,8537); I = +0,0023. Pipeline kết hợp không hơn cả hai cấu hình chỉ đổi một thành phần (kém RQ2 + `aiteamrr`), và không phát hiện tương tác âm như dự đoán. (Câu cũ "không kiểm được vì RQ2 đơn lẻ kém baseline 0,045" sai: phép kiểm dùng bảng 2×2 sau rerank, ghi chú 17/12.)
- **D2 (mức tăng của model fine-tune ngoài Zalo nhỏ hơn trên Zalo):** đúng cho RQ2 khi so với e5-small gốc (+0,09 trên Zalo, 0 đến +0,05 ngoài Zalo); mức tăng này gộp fine-tune và chưng cất, không tách được phần của chưng cất. Sai cho RQ3 so với `aiteamrr` MaxP: trên Zalo RQ3 kém 0,029, ngoài Zalo khoảng cách nhỏ hơn hoặc đảo chiều (có ý nghĩa ở ALQAC 2023, 2025, ViRE, EduCoQA, ViHealthQA). So với `aiteam`, RQ2 kém ở cả Zalo lẫn ngoài Zalo với mức tương đương, trừ EduCoQA.

## Hạn chế

- Mỗi cấu hình chạy một lần cho mỗi seed (3 seed). Holm áp dụng trong từng bộ (3 phép trên trung bình seed), không áp dụng xuyên 8 bộ.
- Đối chứng e5-small gốc là post-hoc, chỉ một lần chạy, không có trong kế hoạch, và gộp fine-tune với chưng cất (đối chứng tách chưng cất chỉ có trên Zalo).
- Kiểm rò rỉ ALQAC → Zalo train là kiểm tra gần trùng dựa trên tập ứng viên (20 điều nhiều từ chung nhất), không bảo đảm tìm hết điều trùng; không kiểm trùng ý với văn bản khác ID.
- Bảng 2×2 chính dùng pool `aiteam` 512 token, còn RQ2 dùng MaxP; so sánh đó nghiêng về RQ2 ở bộ có đơn vị dài. Đối chứng MaxP (17/12) cho thấy điều này trên Zalo; không chạy `aiteam` với ngữ cảnh 2.048 token gốc. _Ghi chú 25/12: đã chạy bổ sung ngày 22/12, chỉ trên Zalo: `aiteam` đọc 2.048 token đầu đạt nDCG@10 0,872 khi không rerank ([kết quả](../extra-voyage/results/latency-20261221.md))._
- Bảng 2×2 cùng ngân sách đọc MaxP chưa đủ: thiếu ô RQ2 + `aiteamrr` MaxP (cùng top 30 của RQ2, 3 seed). Interaction ở trên vì vậy trộn `aiteamrr` 512 với RQ3 MaxP. Ô này cần GPU; không chạy vì RQ4 đã đóng băng. _Ghi chú 25/12: đã chạy bổ sung, chỉ trên Zalo: 0,885, tương tác cùng MaxP −0,001 [−0,005; +0,005] ([kết quả](../extra-voyage/results/rq2-aiteamrr-maxp-20261225.md))._
- RQ4 không đo độ trễ hay bộ nhớ toàn pipeline (p50/p95 từ mã hoá truy vấn đến top 5, VRAM đỉnh, dung lượng index); độ trễ riêng bước rerank đã đo ở RQ3 trên cùng T4 (225 so với 1.258 ms/câu MaxP, 710 ms ở 512). Không được viết pipeline nhỏ "nhanh hơn" khi chưa đo. _Ghi chú 25/12: đã đo bổ sung ngày 21/12 trên T4. Trên Zalo, RQ2 + RQ3 mất 324 ms mỗi câu (median), `aiteam` MaxP + `aiteamrr` MaxP mất 1.661 ms, `aiteam` MaxP không rerank mất 46 ms ([kết quả](../extra-voyage/results/latency-20261221.md))._
- ALQAC 2025 bỏ 1 câu (`train_alqac25_520`) vì gold `Luật Trồng trọt` Điều 64 không có trong `law.json`.
- Ba bộ ALQAC không độc lập: 2023 nằm trọn trong 2025 và gần trọn trong 2024 (908 câu khác nhau trên 1.516). 4–9% câu có gold trùng điều trong Zalo train; bỏ các câu này không đổi kết luận. ALQAC ViRE là tập con 530 câu, gần trần (e5-small gốc đã 0,951).
- CSConDa chỉ lấy mẫu 1.000/8.349 câu (953 sau khi gộp câu trùng). ViHealthQA có nhiều câu trả lời gần trùng nhau.
- Tác giả đoạn ngữ cảnh của CSConDa và EduCoQA chưa kiểm hết.
- Test Zalo đã được RQ1, RQ2, RQ3 mở nhiều lần trước RQ4.
- Giấy phép: ViRE CC BY-NC, ViHealthQA chưa rõ; không phân phối lại dữ liệu.

## Thay đổi sau khi chạy

- **14/12, trước khi chạy:** bỏ bộ web công ty luật, theo quyết định của An. Kế hoạch crawl cũ trong README này không còn hiệu lực. Thêm CSConDa, EduCoQA, ALQAC ViRE và ViHealthQA; bỏ ViDAR vì câu hỏi do LLM sinh.
- **15/12:** ALQAC 2023–2025 đầy đủ thay ALQAC ViRE làm bộ chính; ViRE giữ làm đối chiếu. Chạy 3 seed thay vì 1 seed.
- **15/12:** cùng một bộ test được chấm nhiều lần (14/12 và 15/12) với cùng seed 42 cho số giống nhau. Test không dùng để chọn cấu hình.
- **16/12:** ô RQ2 + RQ3 trên Zalo test được chạy như kế hoạch. Test Zalo đã được RQ2 và RQ3 mở trước đó; lần này chạy lại cùng cấu hình.
- **16/12, audit:** thêm Holm trong họ, TOST RQ3 vs `aiteamrr`, bootstrap không ghép cặp cho chuyển miền, Zalo gộp điều trùng (đều theo kế hoạch, làm sau khi đã thấy số). Thêm đối chứng e5-small gốc (ngoài kế hoạch). Sửa kết luận cũ "RQ3 tăng rõ ở 5/7 bộ": con số đó so với `aiteam` không rerank; so với `aiteamrr` thì RQ3 tương đương ở đa số bộ. Đưa script dựng dữ liệu ([scripts/crossdomain_data_prep.py](scripts/crossdomain_data_prep.py)) và metadata kernel ([scripts/kaggle/](scripts/kaggle/)) vào repo; script đọc HF token qua Kaggle Secret, không có token trong file.
- **17/12, sau audit ngoài:** qrels multi-gold cho CSConDa/EduCoQA/ViRE; kiểm rò rỉ ALQAC làm lại (kiểm cũ có lỗi băm); thêm đối chứng `aiteamrr` MaxP và `aiteam` MaxP; kiểm định chuyển sang trung bình seed. Sửa kết luận "RQ3 tương đương `aiteamrr` trên 6/8 bộ, kể cả Zalo": điều đó chỉ đúng khi `aiteamrr` đọc 512 token. Kernel [anquocc/rq4-fix](https://www.kaggle.com/code/anquocc/rq4-fix).
- **17/12, rà soát học thuật:** interaction 2×2, CI theo cụm điều luật, ALQAC bỏ câu rò rỉ, đếm câu trùng giữa các năm ALQAC (kernel [anquocc/rq-cluster-check](https://www.kaggle.com/code/anquocc/rq-cluster-check), chỉ chấm lại). Hạ kết luận "RQ2 + RQ3 hơn `aiteam` + RQ3" xuống "không có ý nghĩa theo cụm".
- **17/12, sau audit ngoài lần hai (chỉ sửa chữ, không đổi số):** "không có tương tác" → "chưa thấy bằng chứng tương tác"; viết lại D1 bằng phân rã 2×2 (câu cũ "không kiểm được" sai); bỏ khẳng định nhân quả "+0,014 nhờ recall@30 của MaxP", thay bằng "ngân sách đọc là yếu tố gây nhiễu"; giới hạn kết luận chuyển miền của chưng cất (đối chứng gộp fine-tune và chưng cất); ghi rõ kiểm rò rỉ chỉ trên tập ứng viên; sửa câu "chọn trên dev, mở test một lần" thành "khoá cấu hình trước đánh giá chính / phân tích bổ sung sau đánh giá".
- **Không làm:** tập viết tay 40–50 câu. Kế hoạch về chấm nhãn bằng 3 thành viên và kappa chỉ áp dụng cho bộ tự dựng, nay không dùng.

## Trạng thái

**Đóng băng 16/12/2026, cập nhật lần cuối 17/12 (rq4-fix và hậu kiểm theo cụm).** Không chạy thêm thí nghiệm RQ4; mọi số trong báo cáo lấy từ README này và [results/](results/). Việc ngoài phạm vi, nếu có thời gian sau bảo vệ: chạy ô RQ2 + `aiteamrr` MaxP để có 2×2 cùng ngân sách đọc; đo độ trễ toàn pipeline (RQ2 + RQ3 so với `aiteam` MaxP có và không có `aiteamrr` MaxP) trên cùng máy; kiểm chứng trên một tập mới chưa dùng để ra quyết định, với cấu hình và tiêu chí khoá trước; kiểm giấy phép ViHealthQA. _Ghi chú 25/12: việc đo độ trễ toàn pipeline đã làm ngày 21/12, xem [extra-voyage](../extra-voyage/README.md); ô RQ2 + `aiteamrr` MaxP vẫn chưa có điểm chất lượng._
