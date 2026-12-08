# Phiếu chấm người cho RQ2

- **Phiếu gốc:** [Nhân](phieu-rq2-nhan.csv), [An](phieu-rq2-an.csv), [Huy](phieu-rq2-huy.csv), [Lan](phieu-rq2-lan.csv), [Anh Thư](phieu-rq2-anh-thu.csv), [Dũng](phieu-rq2-dung.csv).
- **Đầu ra:** [Phiếu gộp 6 người, 50 ca](rq2-nhan-gop-6-nguoi-50-ca.csv).
- **Thang điểm:** 0/1/2 theo [rubric](../rubric.md); không dùng điểm citation.

## Cách gộp

Với mỗi ID và mỗi tiêu chí, đếm sáu phiếu. Lấy mức có nhiều phiếu nhất. Nếu hòa ở mức cao nhất thì chốt **1**. Ba ô hòa: H32 (liên quan, 3–3), H38 (rõ ràng, 3–3) và H42 (độ đúng, 2–2–2).

[Script Python](merge_labels.py) kiểm đủ H01–H50 và điểm hợp lệ của mỗi người. Từ thư mục này, chạy:

```sh
python merge_labels.py
python merge_labels.py --out phieu-gop-kiem-tra.csv
```

Lệnh đầu in EDA; lệnh sau in EDA và tạo CSV gộp. Không cần cài thêm thư viện và không ghi đè file đã có.

## EDA: sáu người chấm giống và khác nhau ở đâu?

Mỗi ca có **15 cặp người chấm**. Mỗi tiêu chí có **50 × 15 = 750** so sánh; bốn tiêu chí có 3.000 so sánh. Hai người khớp nếu cho đúng cùng mức điểm. Cột cuối dùng mẫu số khác: tỷ lệ ô mà **cả sáu người** cho cùng điểm.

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
