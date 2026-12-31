# RQ5-luật: 100 tài liệu thật của ngành tư pháp

Bộ 100 file thật, cùng một miền là pháp luật, để thử luồng upload giống [RQ5](../rq5/) nhưng không trộn nhiều miền. Thu thập ngày 30/12/2026. Có 100 câu hỏi kèm đáp án (xem mục [Câu hỏi](#câu-hỏi)) và kết quả 7 cấu hình như RQ5 (xem [Kết quả phần 1](#kết-quả-phần-1-7-cấu-hình-như-rq5-31122026)). RQ1 đến RQ4 đã freeze.

## Có gì

- **File gốc không có trong repo**, chỉ có link ở cột `source_url`. Đủ bộ là 100 file: 96 PDF (2.5 nghìn trang, có lớp chữ), 2 DOC, 2 DOCX, khoảng 99 MB. Nhóm nộp kèm bản zip riêng.
- [`lay_file.py`](lay_file.py): tải 100 file từ `source_url` vào `files/` và kiểm `sha256`.
- [`documents.csv`](documents.csv): cùng cột với `rq5/documents.csv` (`doc_id, file_name, sha256, format, kind, topic, organization, source_url, license, conversion, roles`).
- [`LICENSES.md`](LICENSES.md): nguồn và cơ sở phát hành lại.
- [`tai_ve.py`](tai_ve.py): script đã dùng để tải (giãn cách 2 giây mỗi file, ghi status, kích thước, 8 byte đầu).
- [`check.py`](check.py): sau khi tải, kiểm tra 100 file trong `files/` khớp `sha256` trong `documents.csv`.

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
- Câu hỏi và đáp án do Claude (AI) soạn từ văn bản thật. **Hai người duyệt**, kết quả từng câu ở [`duyet.csv`](duyet.csv):
  - Quốc An, đủ 100 câu (30/12/2026): 90 Đạt, 10 Cần sửa, 0 Loại.
  - Lê Trọng Nhân, **chỉ Q001–Q072** (31/12/2026, trên bản câu hỏi trước khi sửa theo An): 55 Đạt (4 câu có góp ý), 17 Cần sửa, 0 Loại. Q073–Q100 chỉ có An duyệt.
- Ngày 31/12 Claude sửa theo cả hai phiếu; các câu sửa chưa được duyệt lại. Phần lớn là kéo dài trích dẫn cho đủ ý. Đáng chú ý:
  - **Q069 sai đáp án:** ghi 2–3 triệu (mức của đất chưa sử dụng), đúng là 3–5 triệu cho đất nông nghiệp.
  - Đổi lời câu hỏi: Q026, Q032 (sau phiếu An); Q035, Q040, Q046, Q069 (sau phiếu Nhân); Q070 (Claude rà thêm, câu cũ không nói loại đất).
  - Q028, Q029, Q036, Q037, Q047: tài liệu khác trong bộ có nguyên văn đoạn trả lời, nên chunk ở đó cũng được tính là đúng (danh sách `SAME` trong `chunk_upload.py`). Q040 cũng vậy với L046.
- Ngày 31/12 thêm quyền xem cho 34 tài liệu (cột `roles`) để người hỏi của mọi câu đều được xem tài liệu của câu đó, vì bộ này không có câu RBAC. `check_questions.py` kiểm điều này.

## Chunk và evidence

- **Đọc file bằng đúng bước parse của luồng upload** trên `main` (`bd9dde3f`): [`parse_upload.py`](parse_upload.py) gọi thẳng các hàm mà `main` gọi khi upload (Docling, PP-DocLayout-M, TableFormer; trang không có lớp chữ thì VietOCR). [`kaggle_parse.py`](kaggle_parse.py) dựng môi trường theo `docker/Dockerfile.document-processing` bản CPU. Đủ 100/100 file, 2.534 trang PDF (69 trang phải OCR) và 4 file Word; từng file: [`results/upload/parse-log.jsonl`](results/upload/parse-log.jsonl).
- **Khác RQ5:** RQ5 upload qua API web rồi lưu vào database. Ở đây bỏ web và database, chỉ chạy bước đọc file, `ChunkingProcessor` và `build_embedding_chunks`.
- [`chunk_upload.py`](chunk_upload.py) cắt chunk (512 token tính cả `passage: `, gối 256) và ghép trích dẫn vào chunk. Ra **6.744 chunk** (SHA-256 `8ec7f1ce12c0…`). [`chunks-512-256-upload.jsonl`](chunks-512-256-upload.jsonl) trong repo chỉ giữ 5.340 chunk của 66 văn bản nhà nước; muốn đủ thì chạy `lay_file.py`, `parse_upload.py` rồi `chunk_upload.py`.
- [`evidence-upload.json`](evidence-upload.json): 121 trích dẫn, 113 cái khớp nguyên văn từng từ. 8 cái còn lại (Q020, Q021, Q032, Q040, Q048, Q049, Q087 hai chỗ) bị xen tên cột của bảng hoặc mất vài chữ, đã xem tay; Q040 và Q048 phải chỉ định chunk (lý do ghi trong `chunk_upload.py`).
- Bản chunk đầu đọc bằng `pdftotext`: [`make_chunks.py`](make_chunks.py), [`make_evidence.py`](make_evidence.py), [`evidence.json`](evidence.json), [`chunks-512-256-pdftotext.jsonl`](chunks-512-256-pdftotext.jsonl) (5.216 chunk, trong repo giữ 3.862). `evidence.json` theo bộ câu trước khi sửa theo phiếu của Nhân.

## Kết quả phần 1: 7 cấu hình như RQ5 (31/12/2026)

> Chạy **sau** khi RQ1–RQ4 đã freeze, là phần bổ sung. Cùng 7 cấu hình, cùng `run_retrieval.py`, `score.py` của [`../rq5`](../rq5/README.md) và `RetrievalService` của `main` ở `bd9dde3f`; GPU **T4** trên Kaggle (script [`kaggle_run_upload.py`](kaggle_run_upload.py)), nên thời gian không so được với RQ5 (RTX 2060). 100 câu, không rewrite. CI 95%: bootstrap theo cặp, gom cụm theo tài liệu (80 cụm). **Đây là bảng số chính**; lượt đọc file bằng `pdftotext` ở mục dưới chỉ để đối chiếu.

| Mã | nDCG@10 | FE@5 | hit@1 | recall@30 | Median ms/câu (T4) | RQ5 (doanh nghiệp), nDCG@10 |
|---|---|---|---|---|---|---|
| B | 0.626 | 0.72 | 0.59 | 0.736 | 1092 | 0.736 |
| E | 0.616 | 0.68 | 0.58 | 0.713 | 1070 | 0.664 |
| C | 0.611 | 0.73 | 0.53 | 0.736 | 340 | 0.698 |
| D | 0.606 | 0.70 | 0.52 | 0.713 | 321 | 0.621 |
| S0 | 0.558 | 0.64 | 0.47 | 0.708 | 324 | 0.599 |
| F | 0.500 | 0.63 | 0.41 | 0.736 | 35 | 0.526 |
| G | 0.426 | 0.58 | 0.30 | 0.713 | 21 | 0.453 |

Hiệu nDCG@10 (CI 95%):

- **D − S0** (so sánh chính của RQ5): +0.048 [−0.023; 0.118]. Như RQ5 (+0.023), chưa xác nhận được D hơn S0.
- **Bốn cấu hình fine-tune có rerank chưa phân biệt được:** B − C +0.015 [−0.014; 0.044], C − D +0.005 [−0.038; 0.048], B − D +0.020 [−0.030; 0.070], B − E +0.010 [−0.035; 0.056], E − D +0.010 [−0.019; 0.039]. So với S0, CI của cả B (+0.068), E (+0.058) và C (+0.053) đều chứa 0.
- **Reranker giúp rõ:** C − F +0.111 [0.057; 0.165], B − F +0.125 [0.075; 0.175], D − G +0.180 [0.122; 0.238], E − G +0.190 [0.127; 0.253]. Không rerank thì aiteam hơn RQ2: F − G +0.074 [0.007; 0.143].
- **Câu viết kiểu chat (19 câu không dấu/genz) gần như hỏng ở mọi cấu hình:** nDCG@10 0.13–0.22, so với 0.49–0.73 ở 81 câu viết chuẩn. Phần này chưa thử rewrite.
- Theo loại câu (nDCG@10 của B / D): fact 0.612 / 0.598, table 0.627 / 0.553, procedure 0.728 / 0.805, multi 0.575 / 0.493.

**Số đã đổi so với lượt trước cùng ngày** (commit `92fce01d`: B 0.596, E 0.592, C 0.586, D 0.586, S0 0.543, F 0.483, G 0.415). Điểm tăng 0.01–0.03 là do sửa câu hỏi và nhãn sau phiếu của Nhân, không phải do mô hình; chunk và mô hình giữ nguyên, thứ hạng chỉ đổi ở 5 câu đổi lời (Q035, Q040, Q046, Q069, Q070). Các câu này được sửa sau khi đã có lượt chấm trước. Kết luận chính không đổi; riêng F − G trước có CI chạm 0, nay vừa qua 0.

### Đối chiếu: đọc file bằng `pdftotext`

Bảng này so trên **bộ câu trước khi sửa theo phiếu của Nhân** (cả hai dòng, số ở commit `92fce01d`), không so với bảng chính ở trên.

| | S0 | G | D | E | F | C | B |
|---|---|---|---|---|---|---|---|
| `pdftotext`, 5.216 chunk | 0.557 | 0.433 | 0.600 | 0.628 | 0.493 | 0.611 | 0.623 |
| Luồng upload, 6.744 chunk | 0.543 | 0.415 | 0.586 | 0.592 | 0.483 | 0.586 | 0.596 |
| Hiệu | −0.014 | −0.018 | −0.014 | −0.036 | −0.010 | −0.025 | −0.027 |

Điểm qua luồng upload thấp hơn ở cả 7 cấu hình, nhưng CI của mọi hiệu đều chứa 0. Trích dẫn của câu hỏi lấy từ bản chữ `pdftotext`, nên phép so này hơi thiên về `pdftotext`. Hai kết luận chính (reranker giúp rõ, D chưa chắc hơn S0) giữ nguyên. Ở lượt `pdftotext`, B và E hơn S0 với CI không chứa 0; qua luồng upload thì không còn.

Giới hạn: câu hỏi do AI soạn; An duyệt đủ 100 câu, Nhân duyệt Q001–Q072; các câu sửa theo góp ý chưa được duyệt lại; không chạy rewrite, CPU, VPS hay phần 3 (câu trả lời LLM). Số đầy đủ: [`results/upload/scores.json`](results/upload/scores.json), [`results/upload/pairs.json`](results/upload/pairs.json), thứ hạng từng câu: [`results/upload/t4/`](results/upload/t4/). Lượt `pdftotext`: [`results/scores.json`](results/scores.json), [`results/pairs.json`](results/pairs.json), [`results/t4/`](results/t4/), script [`kaggle_run.py`](kaggle_run.py).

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
- **Văn bản có thể đã hết hiệu lực** (một số từ 2020-2023, ví dụ tờ gấp mức phạt đất đai của Q069, Q070 theo Nghị định 91/2019, đã được Nghị định 123/2024 thay từ 4/10/2024). Đáp án là theo tài liệu trong bộ. Không dùng làm căn cứ pháp lý.
- Có cặp gần trùng nội dung: Thông tư 05/2025/TT-BTP bản gốc và văn bản hợp nhất của nó. Giữ cả hai vì công ty luật cũng lưu như vậy.
