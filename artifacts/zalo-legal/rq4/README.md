# RQ4: cấu hình chốt trên Zalo Legal có chuyển sang tri thức doanh nghiệp luật không?

Trạng thái: **kế hoạch, chưa chạy** (ghi 2026-12-14). Mọi quyết định dưới đây chốt trước khi xem bất kỳ số test nào của RQ4.

Thay kế hoạch ghi ngày 2026-12-12 (Zalo + Trung Lâm A/B). Lý do: doanh nghiệp của đề tài là doanh nghiệp luật, vừa trả lời câu hỏi pháp luật vừa trả lời tri thức nội bộ, nên bộ "enterprise" phải là tài liệu của đơn vị pháp lý. Trung Lâm không còn dùng ở RQ4; `artifacts/trunglam/` vẫn đóng băng như cũ.

## Vai trò của từng phần

- **Zalo Legal** là nơi chọn và chốt. RQ1 chọn baseline, RQ2 fine-tune embedding, RQ3 reranker, tất cả chọn trên dev và mở test một lần. Zalo là baseline của đề tài.
- **Bộ tri thức doanh nghiệp luật** (mục "Dữ liệu doanh nghiệp") là phép thử ngoài miền. Không train, không chỉnh siêu tham số trên nó. Cấu hình đã đóng băng chạy một lần.
- Hệ thống sản phẩm đã có truy hồi top 5 và LLM sinh câu trả lời. RQ4 **chỉ đo truy hồi**, không đo chất lượng câu trả lời do LLM sinh.

## Câu hỏi

1. **Cộng dồn.** Embedding fine-tune (RQ2) và reranker (RQ3) có cộng dồn không, hay cái này làm cái kia hết việc? (Bảng 2×2 trên Zalo.)
2. **Chuyển miền.** Lợi ích của fine-tune so với model công khai trên Zalo có giữ nguyên trên tri thức doanh nghiệp luật không? (Cùng bảng 2×2 trên bộ doanh nghiệp, so với Zalo.)
3. **Chunking chung.** Một quy tắc chunk dựa trên cấu trúc (`structural`, bên dưới) có tốt hơn chunker mặc định cũ trên tài liệu doanh nghiệp không? (Phép so phụ.)

### Dự đoán (ghi trước khi chạy, chỉ nêu hướng)

- D1. Trên Zalo, "cả hai" cho nDCG@10 cao hơn mỗi thành phần riêng, nhưng mức tăng thêm nhỏ hơn tổng hai mức tăng riêng (hai cải tiến chồng nhau một phần).
- D2. Mức tăng của model fine-tune trên bộ doanh nghiệp **nhỏ hơn** trên Zalo, vì model học từ điều luật, không học từ văn phong tư vấn và biểu mẫu.
- D3. `structural` cho nDCG@10 không thấp hơn chunker mặc định cũ trên bộ doanh nghiệp, nhờ không cắt vụn đoạn văn. Cơ sở: trên một bài thử, chunker cũ ra 115 chunk (trung vị 43 token), `structural` ra 24 chunk (trung vị 147 token). Một bài chưa đủ kết luận, nên D3 vẫn là dự đoán.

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

Triển khai ở sản phẩm (repo chính, nhánh `chunking/structural`, chưa gộp vào `main`; commit `c1ef6cbe` snapshot chunker cũ và `00a9fd21` chiến lược mới). Bật bằng `DOCUMENT_CHUNKING_STRATEGY=structural`; mặc định của sản phẩm (`sentence`, 1100 ký tự, chồng lấn 120) giữ nguyên.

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

## Dữ liệu doanh nghiệp

Bộ tri thức doanh nghiệp luật mô phỏng, **chưa dựng**. Các mục tiêu dưới đây là kế hoạch, không phải kết quả.

**Nguồn.** Bài tư vấn, quy trình, hướng dẫn thủ tục và biểu mẫu trên website công ty luật Việt Nam, lấy từ 2–3 trang để có nhiều kiểu nội dung. Ứng viên theo khảo sát ngày 2026-12-14 (robots.txt cho phép, chưa nguồn nào có giấy phép tái sử dụng): Luật Dương Gia, Luật Việt An, Luật Long Phan PMT, Luật ACC, Luật Hùng Sơn. Không dùng Luật Minh Khuê (điều khoản yêu cầu đồng ý bằng văn bản cho khai thác ngoài phạm vi; trang chủ chặn yêu cầu thử) và Apolat Legal (thông báo bản quyền chỉ cho lưu/in cá nhân). Mỗi tài liệu ghi URL, ngày truy cập và hash nội dung. Chỉ cào ở tốc độ thấp, tôn trọng robots.txt. Giảng viên hướng dẫn cho phép dùng tài liệu PDF và HTML công khai trên mạng (theo lời nhóm, 2026-12-14; chưa có văn bản). Việc này không thay điều khoản sử dụng của từng website; nguồn nào cấm rõ thì loại.

**Đường vào hệ thống.** Parser của sản phẩm nhận PDF, DOC/DOCX, XLS/XLSX, PPT/PPTX, CSV, TXT, MD, ảnh, nhưng **không nhận HTML**. Tài liệu PDF công khai (biểu mẫu, hướng dẫn, quy trình) upload thẳng, không cần đổi định dạng; chưa thử, cần kiểm cách parser dựng `section_path` cho PDF. Với HTML, quy trình: HTML, làm sạch (bỏ mục lục, khối địa chỉ và liên hệ, nút gọi hành động, bài liên quan, chân trang), đổi sang DOCX có kiểu Heading thật, rồi qua parser và chunker của sản phẩm. Bài thử một trang cho thấy đường này ra `section_path` đúng (xem hạn chế bên dưới).

**Nhãn.**
- Câu hỏi do LLM soạn từ đoạn nguồn, rồi người rà. Nhãn ở mức đơn vị tự nhiên (section), để phép so chunking (câu hỏi 3) không phụ thuộc cách cắt.
- **3 thành viên nhóm** chấm độc lập trên một mẫu khoảng 60 câu (giữ, sửa hoặc bỏ). Mỗi người nộp nhãn trước khi xem nhãn người khác; chỉ họp bàn sau đó. Người chạy LLM sinh câu hỏi cho một phần tài liệu không chấm phần đó (phân công xoay vòng). Báo Fleiss' kappa (và Cohen từng cặp) theo từng tiêu chí (đáp án có trong tài liệu, nhãn đúng đơn vị, câu hỏi tự nhiên), không chỉ một số tổng. Nếu có thể, nhờ một người ngoài nhóm chấm chung 30 câu để đối chiếu. Bài học từ bộ Trung Lâm: kappa 0,175 và 346/399 câu do máy sinh.
- Một tập khoảng 40–50 câu do người viết tay, không nhìn đoạn nguồn, để kiểm tra kết luận không phụ thuộc văn phong LLM.
- Có câu cần nhiều section (bộ bằng chứng AND/OR), theo định dạng `evidence_bundles.jsonl` của `trunglam/rq1/tools/data.py:load`.
- Báo mức trùng từ giữa câu hỏi và đáp án (Trung Lâm: 66%), và kiểm đoạn trùng y hệt như `dups.py`.

**Quy mô mục tiêu.** Khoảng 300–400 câu trên vài trăm đến khoảng 1.000 đơn vị. Chia dev/test **theo tài liệu nguồn**, không theo câu hỏi, gom nhóm như `split.py`. Test chỉ mở một lần, sau khi ghi cấu hình cuối vào README này (có ngày) và commit.

**Phân phối.** Dữ liệu cào chỉ để cục bộ hoặc Kaggle riêng tư, không đăng công khai và không commit; code để trên GitHub. Câu hỏi về điều khoản này nằm trong mục "Cần xác nhận".

## Cách chấm

- Tái dùng `rq3/pools.py`, `rq3/rerank.py`, `eval/score.py` (chỉ thêm chọn embedding RQ2). Bộ doanh nghiệp phải ở định dạng 4 file mà `trunglam/rq1/tools/data.py:load` đọc được (`corpus.jsonl`, `queries.jsonl`, `qrels.tsv`, `evidence_bundles.jsonl`; mỗi đơn vị có `metadata.source_page_id`).
- Truy hồi trên chunk, rồi gộp về cha bằng điểm lớn nhất, ghi file xếp hạng theo ID cha, chấm với `eval/score.py`.
- **Chính:** nDCG@10. **Phụ:** full_evidence@5 (khớp 5 kết quả sản phẩm hiển thị), hit@1, recall@30, ms/câu.
- Zalo: thêm `--collapse-duplicates`, báo cả hai bản.
- So sánh định trước, một họ cho mỗi bộ dữ liệu, hiệu chỉnh Holm trong họ:
  - "cả hai" so với baseline; "cả hai" so với RQ2 (reranker còn thêm gì); "cả hai" so với RQ3 (embedding còn thêm gì).
  - Chunking: `structural` so với chunker cũ trên bộ doanh nghiệp, cùng model.
- nDCG@10: hiệu trung bình, CI95 bootstrap ghép cặp (2.000 lần, seed 42), p hoán vị đổi dấu (10.000). hit@1 và full_evidence@5: McNemar chính xác.
- **Chuyển miền (câu hỏi 2):** hai bộ có tập câu hỏi khác nhau nên không ghép cặp được. So "mức tăng của model fine-tune" giữa hai bộ bằng bootstrap không ghép cặp: lấy mẫu lại từng bộ riêng, báo CI95 của chênh lệch hai mức tăng.
- "Tương đương": ngưỡng của RQ3 (TOST, Δ = 0,03 nDCG@10, CI90 trong ±0,03). Không đạt thì không viết "ngang".

## Phụ thuộc (đợi gì)

1. Baseline RQ1 chọn trên dev (kernel `letrongnhan/zalo-rq1-dev-selection`): đã chốt `aiteam` (xem RQ3).
2. Reranker RQ3: đã đóng băng 2026-12-13.
3. Model embedding RQ2 đã chốt (cấu hình và seed, chọn trên dev Zalo): **chưa**; RQ2 đang chạy.
4. Bộ dữ liệu doanh nghiệp: **chưa dựng**.
5. Thứ tự: dựng và kiểm bộ dữ liệu (chỉ dùng dev); chạy thử đường ống bằng model công khai trên dev; đợi RQ2; Zalo 2×2 trên test; bộ doanh nghiệp 2×2 trên test; phép so chunking. Mọi lựa chọn làm trên dev; không chọn trên test.

## Hạn chế phải ghi khi báo cáo

- Dữ liệu doanh nghiệp là **mô phỏng**: bài tư vấn và biểu mẫu công khai của công ty luật, không phải tài liệu nội bộ thật, và không đại diện cho mọi doanh nghiệp.
- Câu hỏi chủ yếu do máy soạn; model có thể ưu ái văn phong đó. Tập viết tay là phép kiểm chứng, nhưng nhỏ.
- Chưa nguồn nào có giấy phép tái sử dụng rõ; không phân phối lại dữ liệu. Sự đồng ý của giảng viên chưa có văn bản.
- Người chấm nhãn đều là thành viên nhóm (3 người), nên không hoàn toàn độc lập với người làm đề tài; giảm bớt bằng chấm riêng, tách người soạn và người chấm, và một mẫu nhỏ do người ngoài chấm nếu có.
- Thử nghiệm đường HTML sang DOCX chỉ mới chạy trên **một bài của một trang**, và mô phỏng đầu ra của parser Docling (một phần tử cho mỗi đoạn văn) chứ chưa chạy Docling thật. Bảng và danh sách lồng nhau chưa được xử lý. Cần kiểm lại trên nhiều trang.
- Chất lượng làm sạch HTML ảnh hưởng trực tiếp đến kết quả: bài thử cho thấy khối địa chỉ và quảng cáo của công ty bị đọc thành chunk riêng nếu không lọc.
- Số chunk và số cửa sổ của sản phẩm trong mục chunking là ước tính theo công thức, chưa chạy `TokenCounter.split_text` thật.
- Bộ doanh nghiệp ngắn (rất ít đơn vị vượt 512 token) nên MaxP có thể không đổi gì ở đó; cần đo thực tế khi dựng xong.
- Nhánh `chunking/structural` của sản phẩm chưa gộp vào `main` và chưa đẩy lên remote; bốn module test (`test_chunking_worker`, `test_document_chunks_repository`, `test_document_processing_chunk_context`, `test_parser_chunks_repository`) cần môi trường đầy đủ gói để chạy và chưa được chạy.

## Cần xác nhận trước khi dựng dữ liệu

- Giảng viên hướng dẫn đã nói nhóm được dùng tài liệu PDF và HTML công khai trên mạng. Còn cần xác nhận chấp nhận "tri thức doanh nghiệp mô phỏng" làm bộ enterprise của đề tài, và nên có xác nhận bằng văn bản (email) cho việc dùng nội dung cào để nghiên cứu, không phân phối lại.
- Đã quyết định: 3 thành viên nhóm chấm nhãn và viết tập câu hỏi tay (cách giữ độc lập ở mục "Nhãn"). Còn mở: có người ngoài nhóm chấm mẫu đối chiếu hay không.

## Việc cần làm

- [ ] Bộ đổi HTML sang DOCX dùng được: lọc rác theo từng trang, ghi URL, ngày truy cập và hash vào metadata.
- [ ] Cào thử vài trang (đếm số bài, độ dài token) trước khi chốt quy mô.
- [ ] Dựng bộ dữ liệu doanh nghiệp ở định dạng 4 file; kiểm bằng `load`.
- [ ] Soạn câu hỏi, rà nhãn, đo kappa; tập viết tay.
- [ ] Chia dev/test theo tài liệu nguồn (code trong `rq4/`).
- [ ] Runner 2×2 dùng lại `rq3/pools.py`, `rq3/rerank.py`, `eval/score.py` (chỉ thêm chọn embedding và gộp về cha).
- [ ] Chạy thử trên dev bằng model công khai (chưa mở test).
- [ ] Zalo 2×2 trên test (sau khi RQ2 chốt).
- [ ] Bộ doanh nghiệp 2×2 trên test.
- [ ] Phép so chunking trên bộ doanh nghiệp.
- [ ] Đưa cấu hình chốt vào sản phẩm (model embedding, reranker, `DOCUMENT_CHUNKING_STRATEGY=structural`).
- [ ] Bảng cuối và mục "Thay đổi sau khi chạy" (ghi mọi thay đổi so với README này, có ngày).

## Thay đổi sau khi chạy

(Chưa có.)
