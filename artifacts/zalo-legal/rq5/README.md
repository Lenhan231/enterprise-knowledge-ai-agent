# RQ5: Tài liệu doanh nghiệp qua toàn bộ luồng upload

> **BẢN NHÁP 22/12/2026.** Đã có 100 tài liệu; chưa có câu hỏi, nhãn và kết quả. Thiết kế phải được nhóm chốt và commit trước khi chạy.

## Câu hỏi

Khi tài liệu doanh nghiệp nhiều định dạng đi qua luồng upload thật của hệ thống (đọc chữ, OCR, cắt chunk), thứ hạng các cấu hình truy hồi ở RQ1–RQ4 có còn giữ không, và hệ thống trả lời đúng, có nguồn, đúng quyền tới mức nào?

## Khác gì RQ4

RQ4 đã thử ngoài miền luật, nhưng trên các bộ công khai có sẵn văn bản sạch. RQ5 bắt đầu từ file gốc, nên tính cả lỗi đọc file, OCR, bảng và cắt chunk. RQ5 cũng thử hai việc RQ1–RQ4 không đo: từ chối khi không có đáp án và chặn theo role.

## Dữ liệu

100 tài liệu công khai (chính sách, manual, hỗ trợ khách hàng, quy trình nội bộ), nằm trong [`files/`](files/), 100 câu hỏi, 3 người gán nhãn. Chỉ để test, không train. Cách làm: [HUONG_DAN.md](HUONG_DAN.md).

## Cấu hình so sánh

Mọi cấu hình dùng cùng các chunk do hệ thống tạo ra (512 token, gối 256).

| Mã | Embedding | Reranker | Vai trò |
|---|---|---|---|
| S0 | multilingual-e5-base | mMiniLM gốc | Model công khai mặc định |
| G | e5-small RQ2 | không | Gọn nhất |
| D | e5-small RQ2 | mMiniLM RQ3 | Pipeline nhỏ của nhóm |
| F | aiteam | không | Embedding công khai mạnh |
| B | aiteam | aiteamrr | Tốt nhất ở RQ4, cần GPU |

G, D, F, B giữ mã của bảng độ trễ RQ4.

## Đo

- **Chính:** nDCG@10 trên 85 câu có đáp án. So sánh chính: **D với S0** (fine-tune có giúp trên tài liệu doanh nghiệp không). Bootstrap theo cặp, gom cụm theo tài liệu, CI 95%.
- **Phụ:** recall@30; các cặp cấu hình còn lại; tách PDF có chữ với scan/ảnh.
- **Trả lời**, chỉ trên cấu hình đang triển khai: độ đúng, trích dẫn đúng, tỷ lệ từ chối đúng (10 câu), số lần lộ thông tin sai role (5 câu).
- **Upload:** số file đọc thành công trên 100, theo từng định dạng.

## Hạn chế biết trước

- 100 câu chỉ thấy được chênh lệch lớn. Không kết luận "tương đương" từ việc không thấy khác biệt.
- Recall tính trên các đoạn được gộp để chấm, nên có thể sót đoạn đúng.
- 5 câu phân quyền chỉ để phát hiện lỗi, không chứng minh an toàn.
- Tài liệu lấy từ cơ quan nhà nước, Odoo và Wikimedia, không phải của doanh nghiệp tư nhân. PPTX, XLSX, CSV và phần lớn bản scan được dựng lại từ trang web.
- Tài liệu có sẵn trên mạng, nên model công khai có thể đã thấy khi pretrain.

## Cần chốt trước khi chạy

- [ ] So sánh chính D với S0
- [ ] Ba người gán nhãn
- [ ] Dự đoán kết quả, ghi ngày
