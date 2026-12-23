# RQ5: Tài liệu doanh nghiệp qua toàn bộ luồng upload

> **BẢN NHÁP 23/12/2026.** Đã có 100 tài liệu, 100 câu hỏi (AI viết, ba người duyệt hai vòng) và script; chưa có nhãn và kết quả. Thiết kế phải được nhóm chốt và commit trước khi chạy.

## Câu hỏi

Khi tài liệu doanh nghiệp nhiều định dạng đi qua luồng upload thật của hệ thống (đọc chữ, OCR, cắt chunk), thứ hạng các cấu hình truy hồi ở RQ1–RQ4 có còn giữ không, và hệ thống trả lời đúng, có nguồn, đúng quyền tới mức nào?

## Khác gì RQ4

RQ4 đã thử ngoài miền luật, nhưng trên các bộ công khai có sẵn văn bản sạch. RQ5 bắt đầu từ file gốc, nên tính cả lỗi đọc file, OCR, bảng và cắt chunk. RQ5 cũng thử hai việc RQ1–RQ4 không đo: từ chối khi không có đáp án và chặn theo role.

## Dữ liệu

100 tài liệu công khai (chính sách, manual, hỗ trợ khách hàng, quy trình nội bộ), nằm trong [`files/`](files/), 100 câu hỏi, 3 người gán nhãn. Chỉ để test, không train. Cách làm: [HUONG_DAN.md](HUONG_DAN.md).

## Phần 1: tìm kiếm, 7 cấu hình

Mọi cấu hình dùng cùng 3.147 chunk do luồng upload thật tạo ra (512 token, gối 256; SHA-256 của file chunk: `4810e97f0ad56f5c…`), cùng câu hỏi gốc, cùng máy. Chỉ khác model.

| Mã | Embedding | Reranker | Vai trò |
|---|---|---|---|
| S0 | multilingual-e5-base | mMiniLM gốc | Model công khai mặc định |
| G | e5-small RQ2 | không | Gọn nhất |
| D | e5-small RQ2 | mMiniLM RQ3 | Pipeline nhỏ của nhóm |
| E | e5-small RQ2 | aiteamrr | Embedding nhỏ, reranker mạnh |
| F | aiteam | không | Embedding công khai mạnh |
| C | aiteam | mMiniLM RQ3 | Embedding mạnh, reranker nhỏ |
| B | aiteam | aiteamrr | Tốt nhất ở RQ4, cần GPU |

B đến G giữ mã của bảng độ trễ RQ4. RQ2 và RQ3 dùng seed 42, là bản đã khai báo trên hệ thống.

[`run_retrieval.py`](run_retrieval.py) gọi thẳng `RetrievalService` của `main` (commit `bd9dde3f`): chuẩn hóa số tiền, lấy 100 chunk gần nhất, giữ 30, rerank MaxP. Chỉ bảng vector được thay bằng bản trong bộ nhớ với cùng luật phân quyền. Vì vậy thời gian đo **không gồm** mạng, database và LLM. Phần này không gọi API nào.

**Chất lượng** (85 câu có đáp án):

- **Chính: nDCG@10.** So sánh chính: **D với S0** (fine-tune có giúp trên tài liệu doanh nghiệp không).
- **FE@5:** top 5 có, cho **mỗi** trích đoạn bằng chứng, ít nhất một chunk chứa nó ([`evidence.json`](evidence.json)). Chunk gối nhau nên một trích đoạn có thể nằm ở vài chunk.
- **hit@1:** đoạn đứng đầu có liên quan không.
- **recall@30:** số phụ. Đoạn từ hạng 11 có thể chưa ai chấm và bị tính là 0.

Hiệu hai cấu hình: bootstrap theo cặp, gom cụm theo tài liệu, CI 95%. Tách thêm PDF có chữ với scan/ảnh.

**Phần cứng:** tổng thời gian mỗi câu (median, p95); mã hóa câu hỏi; tìm; rerank; số cặp rerank mỗi câu; VRAM đỉnh (không gồm chỉ mục); dung lượng chỉ mục; thời gian mã hóa kho; số tham số. Đo trên GPU (100 câu, FP16) và CPU 4 luồng (10 câu, FP32), từng câu một. Máy chạy là RTX 2060, nên không ghép chung bảng với số T4 của RQ4.

## Phần 2: chốt một cấu hình, rồi thử bước rewrite

1. **Chốt một cấu hình** từ phần 1: nDCG@10 cao nhất. Nếu CI 95% của hiệu với một cấu hình nhanh hơn chứa 0 thì chọn cái nhanh hơn, và ghi rõ đây là lựa chọn vì tốc độ, không phải "tương đương".
2. **Rewrite tắt và bật** trên đúng cấu hình đó. Rewrite dùng nguyên chỉ dẫn mặc định của `main` ở commit trên, không sửa theo câu hỏi RQ5. Các câu viết lại được tạo một lần và lưu lại.
3. Bốn chỉ số chất lượng như phần 1, báo riêng nhóm câu teencode/sai chính tả/không dấu và nhóm viết chuẩn, kèm thời gian LLM thêm vào.
4. Đoạn mới do rewrite tìm ra được chấm bổ sung (`pool.py --known`), cũng giấu nguồn.

Cấu hình được chốt sau khi xem điểm phần 1 trên cùng bộ câu hỏi, nên phần này chỉ mang tính thăm dò.

## Phần 3: câu trả lời của LLM

Đủ 100 câu, trên cấu hình đã chốt: độ đúng (đúng, một phần, sai), trích dẫn đúng, tỷ lệ từ chối đúng (10 câu), số lần lộ thông tin sai role (5 câu). Ghi lại model LLM, nút rewrite và các cài đặt khác trước khi chạy.

**Upload:** số file đọc thành công trên 100, theo từng định dạng.

## Gán nhãn

- Danh sách chấm: top 10 của cả 7 cấu hình, cộng các chunk chứa bằng chứng, bỏ trùng, xáo trộn, giấu tên cấu hình ([`pool.py`](pool.py)).
- Đoạn chứa đáp án nhưng không ghi tên cơ quan: chấm `1`. Tên file hiện ở đầu đoạn.
- Ba người chấm chung 30 câu, bốc theo tỷ lệ từng loại (seed 42).
- `questions.csv` và `labels.csv` commit trước khi chạy [`score.py`](score.py).

## Hạn chế biết trước

- 100 câu chỉ thấy được chênh lệch lớn. Không kết luận "tương đương" từ việc không thấy khác biệt.
- Recall tính trên các đoạn được gộp để chấm, nên có thể sót đoạn đúng.
- 5 câu phân quyền chỉ để phát hiện lỗi, không chứng minh an toàn.
- Tài liệu lấy từ cơ quan nhà nước, Odoo và Wikimedia, không phải của doanh nghiệp tư nhân. PPTX, XLSX, CSV và phần lớn bản scan được dựng lại từ trang web.
- S0 dùng e5-base, D dùng e5-small, nên hai bên khác cả cỡ model chứ không chỉ khác fine-tune.
- Câu hỏi do AI viết từ chính tài liệu, người chỉ duyệt lại. Ở nhiều câu, tên cơ quan hoặc năm có trong câu hỏi nhưng không có trong chunk trả lời.
- Q070: phần giấy tờ sở hữu bị OCR đọc mất, nên không chunk nào chứa đủ trích đoạn.
- Tài liệu có sẵn trên mạng, nên model công khai có thể đã thấy khi pretrain.

## Cần chốt trước khi chạy

- [ ] 7 cấu hình, seed 42; so sánh chính D với S0
- [ ] Cách tính FE@5 và quy tắc chấm `1` ở trên
- [ ] Cách chốt một cấu hình cho phần 2 và 3
- [ ] Ba người gán nhãn: Huy, An, Nhân
- [x] Dự đoán (23/12/2026, ghi trước khi chạy và trước khi có nhãn): **D hơn S0** ở nDCG@10
