# Bộ test tài liệu doanh nghiệp

50 tài liệu, 100 câu hỏi, 3 người gán nhãn. Chỉ dùng để test, không train và không chỉnh hệ thống theo điểm của bộ này.

## 1. Chọn 50 tài liệu

| Định dạng | Số file | | Chủ đề | Số file |
|---|---|---|---|---|
| PDF có chữ | 15 | | Chính sách nhân sự, nội quy | 14 |
| PDF scan | 10 | | Manual sản phẩm, thiết bị | 12 |
| DOCX | 10 | | Hỗ trợ khách hàng (bảo hành, đổi trả, FAQ) | 12 |
| XLSX, CSV | 6 | | Quy trình nội bộ, IT, bảo mật | 12 |
| PPTX | 5 | | | |
| Ảnh chụp | 2 | | | |
| MD, TXT | 2 | | | |
| **Tổng** | **50** | | **Tổng** | **50** |

- Lấy từ ít nhất 10 tổ chức. Ghi nguồn và quyền sử dụng vào `documents.csv`.
- Ưu tiên tài liệu thật, công khai. Tài liệu tự soạn phải ghi `synthetic=yes`.
- Không dùng tài liệu mật hoặc có dữ liệu cá nhân. File tối đa 50 MiB.
- Không dùng tài liệu đã từng dùng để chỉnh hệ thống.
- Gán `roles` cho mỗi file: `employee`, `customer`, hoặc cả hai.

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
- Mỗi tài liệu có tối đa 4 câu. Ít nhất 20 câu lấy từ PDF scan hoặc ảnh.
- `evidence_quote` chép đúng nguyên văn từ file gốc, không chép từ kết quả OCR.
- Câu `multi`: các trích đoạn và số trang cách nhau bằng ` || `.
- Câu `none`: để trống phần evidence, và tìm trong cả 50 file để chắc là không có.
- Người viết câu không được là người duy nhất duyệt câu đó.

## 3. Gán nhãn liên quan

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

Commit `documents.csv`, `questions.csv` và mã băm SHA-256 của từng file trước khi xem điểm. File gốc để trong `files/` và không commit, vì repo công khai. Sau đó chỉ sửa lỗi nhãn rõ ràng và ghi lại lý do.

Báo cáo: recall@30, nDCG@10 kèm khoảng tin cậy 95% (bootstrap theo câu hỏi); độ đúng của câu trả lời và trích dẫn; tỷ lệ từ chối đúng ở `none`; số lần lộ thông tin ở `forbidden`. Tách riêng nhóm PDF có chữ và nhóm scan.
Recall chỉ tính trên các đoạn đã gộp để chấm, nên phải ghi rõ hạn chế này.
