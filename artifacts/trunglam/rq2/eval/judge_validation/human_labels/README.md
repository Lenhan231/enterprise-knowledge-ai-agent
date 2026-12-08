# Phiếu chấm người cho RQ2

- **Phiếu gốc:** [Nhân](individual/phieu-rq2-nhan.csv), [An](individual/phieu-rq2-an.csv), [Huy](individual/phieu-rq2-huy.csv), [Lan](individual/phieu-rq2-lan.csv), [Anh Thư](individual/phieu-rq2-anh-thu.csv), [Dũng](individual/phieu-rq2-dung.csv).
- **Đầu ra:** [Phiếu gộp 6 người, 50 ca](rq2-nhan-gop-6-nguoi-50-ca.csv).
- **Thang điểm:** 0/1/2 theo [rubric](../rubric.md); không dùng điểm citation.

**Định dạng chung (mẫu Nhân):** ID, Câu hỏi, Đáp án chuẩn, Câu LLM sinh, Độ đúng so với đáp án, Liên quan, Đủ ý, Rõ ràng, Ghi chú. Nếu phiếu có lý do riêng cho từng tiêu chí, các lý do được giữ nguyên trong cột Ghi chú, có tên tiêu chí đi kèm.

## Cách gộp

**Mỗi câu có 4 tiêu chí. Gộp từng tiêu chí riêng.** Ví dụ, để chốt điểm *độ đúng* của một câu, chỉ nhìn 6 điểm *độ đúng* mà 6 người đã cho câu đó.

- Nếu sáu điểm là `0, 1, 1, 2, 2, 2`, điểm **2** xuất hiện nhiều nhất (3 phiếu) nên ghi **2** vào phiếu gộp.
- Nếu hai hoặc ba mức điểm cùng có nhiều phiếu nhất, nhóm quy ước ghi **1**. Đây là quy tắc xử lý hòa, không phải phép tính trung bình.

Ba trường hợp hòa trong bộ 50 câu:

| Câu | Tiêu chí | Số người cho 0 | Số người cho 1 | Số người cho 2 | Điểm gộp |
|---|---|---:|---:|---:|---:|
| H32 | Liên quan | 3 | 3 | 0 | 1 |
| H38 | Rõ ràng | 0 | 3 | 3 | 1 |
| H42 | Độ đúng | 2 | 2 | 2 | 1 |

[Script Python](merge_labels.py) kiểm đủ H01–H50 và điểm hợp lệ của mỗi người. Từ thư mục này, chạy:

```sh
python merge_labels.py
python merge_labels.py --out phieu-gop-kiem-tra.csv
```

Lệnh đầu in EDA; lệnh sau in EDA và tạo CSV gộp. Không cần cài thêm thư viện và không ghi đè file đã có.

## EDA: sáu người chấm giống và khác nhau ở đâu?

**6 phiếu để gộp điểm; 15 cặp để kiểm xem người chấm có đồng ý với nhau không.** Ví dụ, so Nhân với An là một cặp, Nhân với Huy là cặp khác. Nhân–An và An–Nhân là cùng một cặp, nên 6 người tạo ra **5 + 4 + 3 + 2 + 1 = 15 cặp**.

Với một tiêu chí, mỗi cặp so điểm trên 50 câu: **15 × 50 = 750 lượt so**. Ví dụ một người cho 1, người kia cho 2 thì tính là **lệch 1 điểm**. Cột **Cả sáu khớp** đếm số câu mà *cả 6 người* cho cùng điểm ở tiêu chí đó, nên mỗi tiêu chí có mẫu số 50, không phải 750.

| Tiêu chí | Khớp | Khác | Lệch 1 điểm | Lệch 2 điểm (0↔2) | Cả sáu khớp |
|---|---:|---:|---:|---:|---:|
| Độ đúng | 589/750 (78,5%) | 161/750 (21,5%) | 140/750 (18,7%) | 21/750 (2,8%) | 26/50 (52,0%) |
| Liên quan | 613/750 (81,7%) | 137/750 (18,3%) | 109/750 (14,5%) | 28/750 (3,7%) | 31/50 (62,0%) |
| Đủ ý | 631/750 (84,1%) | 119/750 (15,9%) | 114/750 (15,2%) | 5/750 (0,7%) | 28/50 (56,0%) |
| Rõ ràng | 636/750 (84,8%) | 114/750 (15,2%) | 93/750 (12,4%) | 21/750 (2,8%) | 31/50 (62,0%) |
| Tổng | 2.469/3.000 (82,3%) | 531/3.000 (17,7%) | 456/3.000 (15,2%) | 75/3.000 (2,5%) | 116/200 (58,0%) |

- **Độ đúng khó thống nhất nhất:** 78,5% khớp theo cặp và 26/50 ca cả sáu cùng điểm.
- **Khác nhau chủ yếu là lệch một mức:** 456/531 lượt bất đồng (85,9%), không phải hai người chấm ở hai đầu thang.
- **Đừng đọc tỷ lệ khớp như độ chính xác.** Rõ ràng và liên quan có nhiều điểm 2 (268/300 và 261/300 lượt chấm), nên cần xem cả phân bố điểm lẫn độ khớp. Đây là thống kê mô tả nhãn người, không phải điểm của LLM judge và chưa hiệu chỉnh cho trùng hợp ngẫu nhiên.
