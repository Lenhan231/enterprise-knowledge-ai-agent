# RQ4: cấu hình chốt trên Zalo Legal có chuyển sang tri thức doanh nghiệp luật không?

Trạng thái: **đã chạy** (15–16/12/2026; xem [Kết quả](#kết-quả)). Mọi quyết định dưới đây được chốt trước khi xem số test; mọi thay đổi sau đó ghi ở [Thay đổi sau khi chạy](#thay-đổi-sau-khi-chạy).

Thay kế hoạch ghi ngày 2026-12-12 (Zalo + Trung Lâm A/B). Lý do: doanh nghiệp của đề tài là doanh nghiệp luật, vừa trả lời câu hỏi pháp luật vừa trả lời tri thức nội bộ, nên bộ "enterprise" phải là tài liệu của đơn vị pháp lý. Trung Lâm không còn dùng ở RQ4; `artifacts/trunglam/` vẫn đóng băng như cũ.

## Vai trò của từng phần

- **Zalo Legal** là nơi chọn và chốt. RQ1 chọn baseline, RQ2 fine-tune embedding, RQ3 reranker, tất cả chọn trên dev và mở test một lần. Zalo là baseline của đề tài.
- **Bộ ngoài Zalo** (mục "Dữ liệu ngoài Zalo") là phép thử ngoài miền. Không train, không chỉnh siêu tham số trên nó. Cấu hình đã đóng băng chạy một lần.
- Hệ thống sản phẩm đã có truy hồi top 5 và LLM sinh câu trả lời. RQ4 **chỉ đo truy hồi**, không đo chất lượng câu trả lời do LLM sinh.

## Câu hỏi

1. **Cộng dồn.** Embedding fine-tune (RQ2) và reranker (RQ3) có cộng dồn không, hay cái này làm cái kia hết việc? (Bảng 2×2 trên Zalo.)
2. **Chuyển miền.** Lợi ích của fine-tune so với model công khai trên Zalo có giữ nguyên trên tri thức doanh nghiệp luật không? (Cùng bảng 2×2 trên bộ doanh nghiệp, so với Zalo.)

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
| **Doanh nghiệp luật** (test của bộ mới) | dùng nguyên model đã train trên Zalo | không train gì trên bộ này; chạy một lần |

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
| ALQAC ViRE (đối chiếu) | Pháp luật | 530 | 304 điều | [ViRE](https://github.com/longstnguyen/ViRE), CC BY-NC |
| CSConDa | Chăm sóc khách hàng | 1.000 (mẫu seed 42 từ 8.349) | 8.349 đoạn | ViRE, CC BY-NC |
| EduCoQA | Giáo dục | 511 | 248 đoạn | ViRE, CC BY-NC |
| ViHealthQA | Y tế | 2.013 (test) | 9.885 câu trả lời chuyên gia | [tarudesu/ViHealthQA](https://huggingface.co/datasets/tarudesu/ViHealthQA); chưa kiểm giấy phép |

Cách dựng: kernel [anquocc/crossdomain-data-prep](https://www.kaggle.com/code/anquocc/crossdomain-data-prep) (v12). ALQAC: kho là `law.json` của từng năm, mỗi Điều một đơn vị; câu hỏi là train + public test GOLD + private test GOLD (2025 không có public test), bỏ câu trùng chữ trong cùng năm. File ALQAC gốc tải từ HF rồi đưa lên Kaggle dataset private [anquocc/alqac-hf](https://www.kaggle.com/datasets/anquocc/alqac-hf), vì Kaggle không chuyển được token HF vào kernel chạy qua API. Kiểm rò rỉ với Zalo train: 0 đơn vị đúng trùng văn bản; 1 câu ALQAC 2025 gần trùng một câu Zalo train (Jaccard ≥ 0,8).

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

**Zalo test (788 câu)**

| Cấu hình | nDCG@10 | FE@5 | hit@1 | recall@30 |
|---|---:|---:|---:|---:|
| `aiteam` không rerank (baseline RQ1) | 0,832 | 715 | 0,708 | 0,962 |
| `aiteam` + `aiteamrr` 512 | 0,852 | 726 | 0,746 | 0,962 |
| `aiteam` + RQ3 MaxP (3 seed) | 0,840 ± 0,004 | 731 | 0,704 | 0,962 |
| RQ2 không rerank (3 seed) | 0,787 ± 0,003 | 698 | 0,630 | 0,977–0,982 |
| RQ2 + `aiteamrr` 512 (3 seed) | 0,864 ± 0,001 | 732 | 0,755 | 0,977–0,982 |
| **RQ2 + RQ3 MaxP (3 seed)** | **0,854 ± 0,005** | 747 | 0,715 | 0,977–0,982 |

RQ2 + RQ3 cao hơn `aiteam` + RQ3 ở cả 3 seed: +0,011, +0,012, +0,017. Chưa tính CI ghép cặp cho chênh lệch này. `aiteam` 0,832 và `aiteamrr` 0,852 khớp RQ1 và RQ3; `aiteam` + RQ3 0,840 khớp RQ3; RQ2 0,785–0,792 khớp RQ2 (sai khác ≤ 0,001).

### So với dự đoán

- **D1 (cả hai cao hơn từng thành phần, mức tăng thêm nhỏ hơn tổng hai mức tăng riêng):** đúng về hướng trên Zalo: RQ2 + RQ3 = 0,854 > aiteam + RQ3 = 0,840 và > RQ2 = 0,787. Không kiểm được phần "tổng hai mức tăng" vì RQ2 đơn lẻ kém baseline 0,045.
- **D2 (mức tăng của model fine-tune ngoài Zalo nhỏ hơn trên Zalo):** không đúng cho RQ3. Trên Zalo RQ3 chỉ thêm +0,008 so với `aiteam`; ngoài Zalo thêm +0,014 đến +0,057 ở 5/7 bộ. RQ2 kém `aiteam` cả trên Zalo (−0,045) lẫn ở đa số bộ ngoài Zalo (−0,034 đến −0,061), nên không có chênh lệch rõ giữa Zalo và ngoài Zalo.

## Hạn chế

- Mỗi bộ chạy một lần với 3 seed. Chưa có hiệu chỉnh Holm trong họ, chưa có bootstrap độc lập để so mức chuyển miền giữa các bộ.
- Không tách được RQ2 kém do fine-tune hay do model nhỏ hơn `aiteam` khoảng 5 lần: chưa chạy e5-small gốc làm đối chứng.
- Ba dòng ALQAC không độc lập (câu hỏi trùng nhau giữa các năm). ALQAC ViRE là tập con 530 câu, gần trần.
- CSConDa chỉ lấy mẫu 1.000/8.349 câu. ViHealthQA có nhiều câu trả lời gần trùng nhau.
- Tác giả đoạn ngữ cảnh của CSConDa và EduCoQA chưa kiểm hết.
- Mọi model chỉ đọc tối đa 512 token mỗi cửa sổ; `aiteam` được train với 2.048.
- Dữ liệu ngoài Zalo chưa có giấy phép tái sử dụng rõ cho ViRE (CC BY-NC) và ViHealthQA; không phân phối lại.

## Thay đổi sau khi chạy

- **14/12, trước khi chạy:** bỏ bộ web công ty luật, theo quyết định của An. Kế hoạch crawl cũ trong README này không còn hiệu lực. Thêm CSConDa, EduCoQA, ALQAC ViRE và ViHealthQA; bỏ ViDAR vì câu hỏi do LLM sinh.
- **15/12:** ALQAC 2023–2025 đầy đủ thay ALQAC ViRE làm bộ chính; ViRE giữ làm đối chiếu. Chạy 3 seed thay vì 1 seed.
- **15/12:** cùng một bộ test được chấm nhiều lần (14/12 và 15/12) với cùng seed 42 cho số giống nhau. Test không dùng để chọn cấu hình.
- **16/12:** ô RQ2 + RQ3 trên Zalo test được chạy như kế hoạch. Test Zalo đã được RQ2 và RQ3 mở trước đó; lần này chạy lại cùng cấu hình.
- **Chưa làm theo kế hoạch:** phép so không ghép cặp giữa hai bộ (chuyển miền), hiệu chỉnh Holm trong họ, và tập viết tay 40–50 câu. Kế hoạch về chấm nhãn bằng 3 thành viên và kappa chỉ áp dụng cho bộ tự dựng, nay không dùng.

## Còn lại

1. Chạy e5-small gốc làm đối chứng cho RQ2 trên các bộ ngoài Zalo.
2. Bootstrap độc lập và Holm cho so sánh chuyển miền, nếu cần báo cáo chính thức.
3. Kiểm giấy phép ViHealthQA trước khi nộp.
