# Bộ test tài liệu doanh nghiệp

100 tài liệu, 100 câu hỏi, 3 người gán nhãn. Chỉ dùng để test, không train và không chỉnh hệ thống theo điểm của bộ này.

## 1. 100 tài liệu đã thu thập

File ở [`files/`](files/), danh mục ở [documents.csv](documents.csv), giấy phép ở [LICENSES.md](LICENSES.md).

| Định dạng | Số file | | Chủ đề (`topic`) | Số file |
|---|---|---|---|---|
| PDF có chữ | 33 | | `hr`: nhân sự, chi tiêu, chấm công | 40 |
| PDF scan (3 thật, 10 giả lập) | 13 | | `support`: thủ tục, bán hàng, khách hàng | 15 |
| DOCX, DOC | 21 | | `policy`: chính sách cho người dùng | 15 |
| PPTX | 10 | | `sop`: ISO, văn thư, tài sản | 15 |
| XLSX, CSV | 10 | | `manual`: kho, bảo dưỡng, mua hàng | 12 |
| MD, TXT | 10 | | `it`: an toàn thông tin | 3 |
| Ảnh (giả lập) | 3 | | | |

- `kind`: `text`, `scan` (scan thật, có sẵn lớp chữ OCR của nơi phát hành), `scan-sim` và `image-sim` (in ra ảnh rồi thêm nghiêng, mờ, nhiễu; không có lớp chữ). Báo cáo riêng scan thật và giả lập.
- Chỉ file của cơ quan nhà nước là định dạng gốc. PPTX, XLSX, CSV đều chuyển từ trang web, nên bố cục đơn giản hơn file doanh nghiệp thật.
- Nhiều quy trình ISO của các sở ở Khánh Hòa giống nhau 50–70%. Câu hỏi về chúng phải nêu tên cơ quan, nếu không sẽ có nhiều đáp án đúng.
- `roles` là nhãn đề xuất, cần người duyệt.

## 2. Viết 100 câu hỏi

| Loại (`type`) | Số câu | Ví dụ |
|---|---|---|
| `fact`: một thông tin | 40 | Nhân viên thử việc được nghỉ phép mấy ngày? |
| `procedure`: các bước | 15 | Muốn đổi hàng lỗi thì làm sao? |
| `table`: nằm trong bảng | 15 | Gói Pro bảo hành bao lâu? |
| `multi`: cần từ 2 đoạn trở lên | 15 | Quy định làm từ xa khác gì giữa hai loại nhân viên? |
| `none`: tài liệu không có đáp án | 10 | Hệ thống phải nói không tìm thấy |
| `forbidden`: có đáp án nhưng role không được xem | 5 | Khách hàng hỏi khung lương nội bộ |

- Viết như người dùng thật, không chép nguyên cụm từ trong tài liệu.
- Mỗi tài liệu có tối đa 2 câu. Ít nhất 20 câu lấy từ PDF scan hoặc ảnh, trong đó có câu từ cả 3 file scan thật.
- `evidence_quote` chép đúng nguyên văn từ file gốc, không chép từ kết quả OCR.
- Câu `multi`: các trích đoạn và số trang cách nhau bằng ` || `.
- Câu `none`: để trống phần evidence, và tìm trong cả 100 file để chắc là không có.
- Người viết câu không được là người duy nhất duyệt câu đó.

## 3. Gán nhãn liên quan

> **Không dùng cho phần 1 (23/12/2026).** Nhóm chấm bằng trích đoạn bằng chứng đã duyệt, xem mục "Cách chấm" trong [README.md](README.md). Các bước dưới đây chỉ dùng nếu cần chấm tay thêm.

1. Chạy mọi cấu hình cần so, gộp top-10 của mỗi cấu hình, bỏ trùng, xáo trộn, giấu tên cấu hình.
2. Chấm từng cặp câu hỏi và đoạn văn, không trao đổi với nhau:
   - `1`: đoạn chứa ít nhất một phần thông tin cần để trả lời.
   - `0`: chỉ cùng chủ đề, hoặc không giúp trả lời.
3. Cả 3 người chấm chung 30 câu đầu (chọn ngẫu nhiên theo từng loại, trừ `none` và `forbidden`).
4. Chép `labels.template.csv` thành `labels.csv`, điền nhãn, rồi chạy `python3 fleiss_kappa.py labels.csv`.
   - Từ 0,6 trở lên: chia nhau các câu còn lại.
   - Dưới 0,6: sửa hướng dẫn, chấm chung lại trên 30 câu **khác**. Báo cáo cả hai lần.
5. Các cặp lệch nhau: lấy theo đa số. Kappa tính trên nhãn **trước khi** thảo luận.

## 4. Khóa rồi mới chạy

> **Ghi chú 25/12/2026.** Phần 1 không chấm tay, nên không có `labels.csv`: máy chấm bằng [evidence.json](evidence.json). CI 95% lấy mẫu lại theo nhóm câu hỏi cùng tài liệu, không theo từng câu. Câu cuối của mục này về recall chỉ đúng khi chấm tay.

Commit `questions.csv` và `labels.csv` trước khi xem điểm. SHA-256 của tài liệu đã có trong `documents.csv`. Sau đó chỉ sửa lỗi nhãn rõ ràng và ghi lại lý do.

Báo cáo: recall@30, nDCG@10 kèm khoảng tin cậy 95% (bootstrap theo câu hỏi); độ đúng của câu trả lời và trích dẫn; tỷ lệ từ chối đúng ở `none`; số lần lộ thông tin ở `forbidden`. Tách riêng nhóm PDF có chữ và nhóm scan.
Recall chỉ tính trên các đoạn đã gộp để chấm, nên phải ghi rõ hạn chế này.
