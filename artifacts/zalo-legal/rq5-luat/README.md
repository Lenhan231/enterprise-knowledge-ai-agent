# RQ5-luật: 100 tài liệu thật của ngành tư pháp

Bộ 100 file thật, cùng một miền là pháp luật, để thử luồng upload giống [RQ5](../rq5/) nhưng không trộn nhiều miền. Thu thập ngày 30/12/2026. Có 100 câu hỏi kèm đáp án (xem mục [Câu hỏi](#câu-hỏi)) và kết quả 7 cấu hình như RQ5 (xem [Kết quả phần 1](#kết-quả-phần-1-7-cấu-hình-như-rq5-31122026)). RQ1 đến RQ4 đã freeze.

## Có gì

- `files/`: 66 văn bản nhà nước, giữ nguyên bản gốc tải về, chỉ đổi tên. 34 tài liệu phổ biến pháp luật còn lại **chỉ để link** (cột `source_url`), không đăng lại vì chưa chắc thuộc Điều 15 Luật SHTT. Đủ bộ là 100 file: 96 PDF (2.5 nghìn trang, có lớp chữ), 2 DOC, 2 DOCX, khoảng 99 MB.
- [`lay_file.py`](lay_file.py): tải các file còn thiếu từ `source_url` vào `files/` và kiểm `sha256`. Ngày 31/12/2026 chạy thử, cả 34 file tải được và khớp `sha256`.
- [`documents.csv`](documents.csv): cùng cột với `rq5/documents.csv` (`doc_id, file_name, sha256, format, kind, topic, organization, source_url, license, conversion, roles`).
- [`LICENSES.md`](LICENSES.md): nguồn và cơ sở phát hành lại.
- [`tai_ve.py`](tai_ve.py): script đã dùng để tải (giãn cách 2 giây mỗi file, ghi status, kích thước, 8 byte đầu).
- [`check.py`](check.py): kiểm tra các file trong `files/` khớp `sha256` trong `documents.csv`.

Tài liệu giống thứ một công ty luật hay phòng pháp chế dùng hằng ngày: quy trình nội bộ giải quyết hồ sơ công chứng, luật sư, thừa phát lại, chứng thực; văn bản hợp nhất Luật Công chứng, Thông tư hướng dẫn Luật Luật sư; tài liệu bồi dưỡng hòa giải viên; hỏi đáp Luật Đất đai, hợp đồng lao động; đề cương giới thiệu luật mới; quy chế, kế hoạch, kết luận thanh tra của Sở Tư pháp.

| Chủ đề (`topic`) | Nội dung | Số file |
|---|---|---|
| `pbgdpl` | Phổ biến pháp luật: đề cương giới thiệu luật, hỏi đáp, tài liệu tuyên truyền | 27 |
| `ho-tich-chung-thuc` | Hộ tịch, chứng thực | 10 |
| `cong-chung` | Công chứng | 9 |
| `tthc` | Thủ tục hành chính lĩnh vực tư pháp | 8 |
| `dat-dai` | Đất đai | 8 |
| `luat-su` | Luật sư, tư vấn pháp luật | 7 |
| `hoa-giai` | Hòa giải ở cơ sở | 7 |
| `van-ban-qppl` | Xây dựng, rà soát văn bản QPPL | 6 |
| `lao-dong` | Lao động | 5 |
| `quan-tri-noi-bo` | Quy chế, kế hoạch nội bộ của Sở Tư pháp | 4 |
| `tro-giup-phap-ly` | Trợ giúp pháp lý | 3 |
| `bo-tro-tu-phap` | Thừa phát lại, quản tài viên, trọng tài thương mại | 3 |
| `xu-ly-vphc` | Xử lý vi phạm hành chính | 3 |

`topic` gán tự động theo từ khóa trong 3 trang đầu (2 file DOC sửa tay), nên có file xếp chưa đúng chủ đề.

## Câu hỏi

`questions.csv` có 100 câu, cùng cột với [`../rq5/questions.csv`](../rq5/questions.csv). Khác RQ5: chỉ có câu **trả lời được**, không có câu `none` (từ chối) hay `forbidden` (RBAC).

| Loại | Số câu | Ý nghĩa |
|---|---:|---|
| fact | 54 | một ý trong văn bản (thời hạn, con số, điều kiện, hiệu lực) |
| table | 16 | ô trong bảng thủ tục hành chính, bảng lưu trữ, mức phạt, giải thưởng |
| procedure | 15 | bước làm hoặc cách xử lý hồ sơ |
| multi | 15 | cần ghép hai tài liệu |

- `asker_role`: `lawyer` 39, `staff` 39, `client` 22, khớp cột `roles` của `documents.csv`.
- `question_styles.csv`: `std` 81, `nodia` (không dấu) 12, `genz` 7; câu không chuẩn có thêm bản chính tả chuẩn.
- Mỗi tài liệu được hỏi tối đa 2 lần. 95/100 tài liệu có câu hỏi. Bỏ L060, L079, L082, L091 vì chữ trích ra bị lỗi font hoặc không có ý cụ thể để hỏi, và L066 vì lạc miền (thủ tục của Sở KH&CN).
- `evidence_quote` là nguyên văn trong trang ghi ở cột `pages` (file .doc/.docx tính là trang 1); với câu nhiều trích dẫn, các trích dẫn và số trang cách nhau bằng ` || `. `python3 check_questions.py` kiểm lại toàn bộ trên file gốc (cần `pdftotext` và LibreOffice).
- Câu hỏi và đáp án do Claude (AI) soạn từ văn bản thật. **Một người duyệt** (Quốc An, 30/12/2026) trên trang duyệt: 90 câu Đạt, 10 câu Cần sửa, 0 câu Loại. Kết quả từng câu: [`duyet.csv`](duyet.csv). Ngày 31/12 Claude sửa 10 câu đó theo góp ý (8 câu kéo dài trích dẫn cho đủ ý đáp án, 2 câu ghi rõ kế hoạch/danh mục nào); 10 câu sửa chưa được duyệt lại.
- Ngày 31/12 thêm quyền xem cho 34 tài liệu (cột `roles`) để người hỏi của mọi câu đều được xem tài liệu của câu đó, vì bộ này không có câu RBAC. `check_questions.py` kiểm điều này.

## Chunk và evidence

- [`make_chunks.py`](make_chunks.py) cắt 100 file bằng đúng hàm cắt của luồng upload trên `main` (`build_embedding_chunks`, `fill=True`: cửa sổ 512 token tính cả `passage: `, bước 256, tokenizer e5-base đã ghim). Ra 5.216 chunk. File [`chunks-512-256-pdftotext.jsonl`](chunks-512-256-pdftotext.jsonl) trong repo chỉ giữ 3.862 chunk của 66 văn bản nhà nước; muốn đủ thì chạy `lay_file.py` rồi `make_chunks.py`.
- **Khác RQ5:** bước đọc file không qua Docling/OCR của luồng upload mà dùng `pdftotext` (PDF) và LibreOffice (DOC/DOCX); dòng trong trang được nối lại thành đoạn. Vì vậy đây không phải "toàn bộ luồng upload" như RQ5, chỉ cùng cách cắt chunk.
- [`make_evidence.py`](make_evidence.py) ra [`evidence.json`](evidence.json): mỗi trích dẫn ứng với mọi chunk chứa trọn nó (bỏ qua khoảng trắng và dấu ` | `). 119 trích dẫn, đều tìm được chunk.

## Kết quả phần 1: 7 cấu hình như RQ5 (31/12/2026)

> Chạy **sau** khi RQ1–RQ4 đã freeze, là phần bổ sung. Cùng 7 cấu hình, cùng `run_retrieval.py`, `score.py` của [`../rq5`](../rq5/README.md) và `RetrievalService` của `main` ở `bd9dde3f`; GPU **T4** trên Kaggle (kernel riêng tư `anquocc/rq5-luat-7-cau-hinh`, script [`kaggle_run.py`](kaggle_run.py)), nên thời gian không so được với RQ5 (RTX 2060). 100 câu, không rewrite. CI 95%: bootstrap theo cặp, gom cụm theo tài liệu (80 cụm).

| Mã | nDCG@10 | FE@5 | hit@1 | recall@30 | Median ms/câu (T4) | RQ5 (doanh nghiệp), nDCG@10 |
|---|---|---|---|---|---|---|
| E | 0.628 | 0.72 | 0.57 | 0.744 | 1181 | 0.664 |
| B | 0.623 | 0.74 | 0.55 | 0.769 | 1191 | 0.736 |
| C | 0.611 | 0.74 | 0.49 | 0.769 | 346 | 0.698 |
| D | 0.600 | 0.72 | 0.47 | 0.744 | 337 | 0.621 |
| S0 | 0.557 | 0.66 | 0.47 | 0.735 | 334 | 0.599 |
| F | 0.493 | 0.64 | 0.37 | 0.769 | 34 | 0.526 |
| G | 0.433 | 0.57 | 0.27 | 0.744 | 21 | 0.453 |

Hiệu nDCG@10 (CI 95%):

- **D − S0** (so sánh chính của RQ5): +0.042 [−0.025; 0.109]. Như RQ5 (+0.023), chưa xác nhận được D hơn S0.
- **B − C**: +0.012 [−0.020; 0.044]; **C − D**: +0.012 [−0.029; 0.049]; **B − E**: −0.005 [−0.046; 0.035]. Chưa phân biệt được.
- **E − D**: +0.028 [0.000; 0.057], vừa sát 0. **E − C**: +0.017 [−0.028; 0.065].
- **Reranker giúp rõ:** C − F +0.118 [0.065; 0.173], D − G +0.167 [0.112; 0.223], B − F +0.131, E − G +0.195 (đều có CI không chứa 0). F − G +0.060 [0.001; 0.119].
- **Thứ tự gần giống RQ5:** có reranker > S0 > chỉ embedding; `aiteam` > e5-small khi không rerank. Khác RQ5: B không đứng đầu, E ngang B.
- **Câu viết kiểu chat (19 câu không dấu/genz) gần như hỏng ở mọi cấu hình:** nDCG@10 0.12–0.19, so với 0.64–0.75 ở 81 câu viết chuẩn. Phần này chưa thử rewrite.
- Theo loại câu (nDCG@10 của B / D): fact 0.585 / 0.591, table 0.627 / 0.602, procedure 0.757 / 0.690, multi 0.624 / 0.536.

Giới hạn: câu hỏi do AI soạn, một người duyệt; trích dẫn lấy từ cùng bản chữ `pdftotext` dùng để cắt chunk (không qua Docling/OCR như RQ5), nên không đo lỗi đọc file; không chạy rewrite, CPU, VPS hay phần 3 (câu trả lời LLM). Số đầy đủ: [`results/scores.json`](results/scores.json), [`results/pairs.json`](results/pairs.json), thứ hạng từng câu: [`results/t4/`](results/t4/).

## Lấy từ đâu

| Trang | Số file |
|---|---|
| pbgdpl.tuyenquang.gov.vn | 27 |
| storage-vnportal.vnpt.vn | 15 |
| tuphap.hatinh.gov.vn | 15 |
| datafiles.chinhphu.vn | 12 |
| laichau.gov.vn | 11 |
| stp.angiang.gov.vn | 6 |
| sotuphap.daklak.gov.vn | 3 |
| sotp.laichau.gov.vn | 3 |
| angiang.gov.vn | 2 |
| stp.laichau.gov.vn | 2 |
| pbgdpl.daklak.gov.vn | 1 |
| congbao.hatinh.gov.vn | 1 |
| donghung.angiang.gov.vn | 1 |
| kdpm.khanhhoa.gov.vn | 1 |

## Cách chọn

1. Tìm file qua công cụ tìm kiếm, chỉ lấy link file có sẵn trên trang `*.gov.vn`, không dò hay đoán đường dẫn.
2. Tải từng file, giãn cách 2 giây, bỏ file lỗi, trả HTML, hoặc trùng `sha256`.
3. Đọc chữ 3 trang đầu bằng `pdftotext` (DOC đọc bằng LibreOffice). Bỏ 17 file: 1 PDF ảnh scan không có lớp chữ, 7 file lạc đề (an ninh trật tự, quy chuẩn kỹ thuật, thông tin đối ngoại, ôn thi công chức...), 1 file trùng với `rq5/files/`, 5 bản tin pháp luật của Công đoàn VNPT, 1 tờ rơi của Hội Luật gia, 1 bài dự thi của học sinh (ba nhóm cuối không phải văn bản của cơ quan nhà nước), 1 file 624 trang 21 MB cho gọn repo.

## Giới hạn

- **Không có PPTX, XLSX, ảnh.** File thật trong miền luật trên trang nhà nước gần như toàn PDF. Khác RQ5, bộ này không chuyển định dạng và không tạo bản scan giả.
- **Không có tài liệu nội bộ của công ty luật thật.** Tài liệu nội bộ của công ty luật không công khai, và bài trên web công ty luật (Dương Gia, Minh Khuê...) có bản quyền nên không đưa vào. Thư Viện Pháp Luật và LuatVietnam cấm thu thập tự động nên không dùng.
- **Các trang trung ương của Bộ Tư pháp** (moj.gov.vn, pbgdpl, tgpl, vbpl) bắt xác minh trình duyệt với máy cloud, nên không lấy được từ đó. Phần lớn file là của Sở Tư pháp các tỉnh, nhiều nhất là Tuyên Quang, Lai Châu, Hà Tĩnh.
- **Văn bản có thể đã hết hiệu lực** (một số từ 2020-2023). Không dùng làm căn cứ pháp lý.
- Có cặp gần trùng nội dung: Thông tư 05/2025/TT-BTP bản gốc và văn bản hợp nhất của nó. Giữ cả hai vì công ty luật cũng lưu như vậy.
