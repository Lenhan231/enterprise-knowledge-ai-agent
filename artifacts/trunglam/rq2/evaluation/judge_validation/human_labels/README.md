# Phiếu chấm người cho RQ2

- **Phiếu gốc:** [Nhân](individual/phieu-rq2-nhan.csv), [An](individual/phieu-rq2-an.csv), [Huy](individual/phieu-rq2-huy.csv), [Lan](individual/phieu-rq2-lan.csv), [Anh Thư](individual/phieu-rq2-anh-thu.csv), [Dũng](individual/phieu-rq2-dung.csv), [Lộc](individual/phieu-rq2-loc.csv), [Tài](individual/phieu-rq2-tai.csv).
- **Đầu ra:** [Phiếu gộp 8 người, 50 ca](rq2-nhan-gop-8-nguoi-50-ca.csv).
- **Thang điểm:** 0/1/2 theo [rubric](../rubric.md); không dùng điểm citation.

**Định dạng chung (mẫu Nhân):** ID, Câu hỏi, Đáp án chuẩn, Câu LLM sinh, Độ đúng so với đáp án, Liên quan, Đủ ý, Rõ ràng, Ghi chú. Nếu phiếu có lý do riêng cho từng tiêu chí, các lý do được giữ nguyên trong cột Ghi chú, có tên tiêu chí đi kèm.

## Cách gộp

**Mỗi câu có 4 tiêu chí. Gộp từng tiêu chí riêng.** Ví dụ, để chốt *độ đúng* của một câu, chỉ nhìn 8 điểm *độ đúng* mà 8 người đã cho câu đó.

- Nếu tám điểm là `0, 0, 1, 1, 2, 2, 2, 2`, chốt **2** vì có 4 người chọn, nhiều nhất.
- Nếu hai hoặc ba mức điểm cùng có nhiều phiếu nhất, nhóm quy ước chốt **1**. Đây không phải phép tính trung bình.

Ba trường hợp hòa trong bộ 50 câu:

| Câu | Tiêu chí | Số người cho 0 | Số người cho 1 | Số người cho 2 | Điểm gộp |
|---|---|---:|---:|---:|---:|
| H26 | Rõ ràng | 0 | 4 | 4 | 1 |
| H32 | Liên quan | 4 | 4 | 0 | 1 |
| H48 | Liên quan | 3 | 2 | 3 | 1 |

[Script Python](merge_labels.py) kiểm đủ H01–H50 và điểm hợp lệ của mỗi người. Từ thư mục này, chạy:

```sh
python merge_labels.py
python merge_labels.py --out phieu-gop-kiem-tra.csv
```

Lệnh đầu in EDA; lệnh sau in EDA và tạo CSV gộp. Không cần cài thêm thư viện và không ghi đè file đã có.

## EDA: tám người chấm giống và khác nhau ở đâu?

**8 phiếu để gộp điểm; 28 cặp để đo mức đồng thuận.** So mỗi người với từng người còn lại, không đếm đảo thứ tự: **7 + 6 + 5 + 4 + 3 + 2 + 1 = 28 cặp**.

Ở mỗi tiêu chí, mỗi cặp so điểm trên 50 câu, nên có **28 × 50 = 1.400 lượt so**. Cột **Cả tám khớp** đếm số câu mà cả 8 người cho cùng điểm ở tiêu chí đó, nên mỗi tiêu chí có mẫu số 50, không phải 1.400.

| Tiêu chí | Khớp | Khác | Lệch 1 điểm | Lệch 2 điểm (0↔2) | Cả tám khớp |
|---|---:|---:|---:|---:|---:|
| Độ đúng | 1.160/1.400 (82,9%) | 240/1.400 (17,1%) | 207/1.400 (14,8%) | 33/1.400 (2,4%) | 26/50 (52,0%) |
| Liên quan | 1.177/1.400 (84,1%) | 223/1.400 (15,9%) | 182/1.400 (13,0%) | 41/1.400 (2,9%) | 30/50 (60,0%) |
| Đủ ý | 1.213/1.400 (86,6%) | 187/1.400 (13,4%) | 179/1.400 (12,8%) | 8/1.400 (0,6%) | 27/50 (54,0%) |
| Rõ ràng | 1.228/1.400 (87,7%) | 172/1.400 (12,3%) | 143/1.400 (10,2%) | 29/1.400 (2,1%) | 31/50 (62,0%) |
| Tổng | 4.778/5.600 (85,3%) | 822/5.600 (14,7%) | 711/5.600 (12,7%) | 111/5.600 (2,0%) | 114/200 (57,0%) |

- **Độ đúng khó thống nhất nhất:** 1.160/1.400 (82,9%) khớp theo cặp và 26/50 ca cả tám cùng điểm.
- **Bất đồng chủ yếu chỉ lệch một mức:** 711/822 (86,5%) lượt bất đồng.
- **Tỷ lệ khớp không phải độ chính xác.** Rõ ràng và liên quan có nhiều điểm 2 (358/400 và 351/400 lượt chấm), nên đọc mức khớp cùng phân bố điểm. Số liệu này mô tả nhãn người, không phải điểm của LLM judge.
