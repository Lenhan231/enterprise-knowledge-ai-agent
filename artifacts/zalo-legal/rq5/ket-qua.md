# RQ5: bảng chung 9 cấu hình

| Mã | Model tìm | Model xếp hạng lại | nDCG@10, không → có rewrite | FE@5, không → có rewrite | hit@1, không → có rewrite | recall@30, không → có rewrite | GPU nhà (giây) | CPU nhà (giây) | VPS (giây) | VRAM (MB) | Mã hóa kho từ VPS (phút) | Vector (MB) |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **V2** | voyage-4-large | rerank-3 | 0.843 → 0.880 | 0.894 → 0.953 | 0.741 → 0.800 | 0.974 → 0.971 | – | – | 1.71 | – | 2.5 | 6.15 |
| **V1** | voyage-4-large | không có | 0.744 → 0.747 | 0.847 → 0.859 | 0.588 → 0.576 | 0.974 → 0.971 | – | – | 0.36 | – | 2.5 | 6.15 |
| **B** | aiteam | aiteamrr | 0.736 → 0.767 | 0.824 → 0.882 | 0.706 → 0.682 | 0.846 → 0.903 | 0.82 | 50.00 | 132.19 | 2219 | 163.2 | 6.15 |
| **C** | aiteam | mMiniLM RQ3 | 0.698 → 0.738 | 0.788 → 0.847 | 0.612 → 0.647 | 0.846 → 0.903 | 0.23 | 5.16 | 12.15 | 1336 | 163.2 | 6.15 |
| **E** | e5-small RQ2 | aiteamrr | 0.664 → 0.718 | 0.729 → 0.800 | 0.612 → 0.635 | 0.768 → 0.861 | 0.81 | 51.36 | 172.71 | 1362 | 23.8 | 2.30 |
| **D** | e5-small RQ2 | mMiniLM RQ3 | 0.621 → 0.698 | 0.694 → 0.776 | 0.553 → 0.612 | 0.768 → 0.861 | 0.22 | 5.06 | 10.97 | 480 | 23.8 | 2.30 |
| **S0** | e5-base gốc | mMiniLM gốc | 0.599 → 0.643 | 0.671 → 0.741 | 0.494 → 0.529 | 0.763 → 0.814 | 0.22 | 5.16 | 13.33 | 799 | 62.4 | 4.61 |
| **F** | aiteam | không có | 0.526 → 0.567 | 0.612 → 0.682 | 0.412 → 0.447 | 0.846 → 0.877 | 0.02 | 0.15 | 0.43 | 1092 | 163.2 | 6.15 |
| **G** | e5-small RQ2 | không có | 0.453 → 0.520 | 0.576 → 0.624 | 0.318 → 0.388 | 0.768 → 0.857 | 0.01 | 0.04 | 0.14 | 234 | 23.8 | 2.30 |

- **V1, V2 là model trả phí của Voyage, đo thêm sau khi đã biết điểm 7 cấu hình kia, nên chỉ để tham khảo** và không tham gia luật chọn cấu hình. Số giây của chúng có tính đường mạng; số giây của V2 không so được. Chi tiết ở phần cuối.
- Dấu – là không đo được, vì model nằm trên máy của Voyage.

---

# RQ5 phần 1: kết quả 7 cấu hình tìm kiếm

Chạy ngày 23/12/2026. 100 tài liệu, 3147 đoạn (512 token, gối 256), 100 câu hỏi, seed 42, code `main` ở commit `bd9dde3f`.

## Kết luận ngắn

- **B cao nhất** (nDCG@10 0.736), **C đứng thứ hai** (0.698).
- **D hơn S0 0.023**, nhưng CI 95% là −0.051 đến 0.090, có chứa 0. Dự đoán "D hơn S0" **chưa được xác nhận**.
- **Luật gốc chọn C** (luật ghi trước khi chạy): hiệu B − C có CI chứa 0 và C nhanh hơn B khoảng 3.5 lần trên GPU, gần 10 lần trên CPU. Chọn vì tốc độ, không có nghĩa C ngang B.
- **Luật sửa ngày 25/12/2026 chọn D, và đây là cấu hình chọn cho server.** Sau khi đã biết điểm, nhóm thêm hai điều kiện đo trên CPU của VPS: ít nhất 90 trên 100 file mã hóa xong trong 1 phút, và tìm + xếp hạng lại không quá 60 giây mỗi câu. Chỉ D và G đạt cả hai, và D hơn G 0.168 (CI 95% từ 0.109 đến 0.226). D kém C 0.077 (0.018 đến 0.143). Lý do và giới hạn: [README](README.md#sửa-luật-chọn-cấu-hình-25122026).

## Bảng chính

| Mã | Model tìm | Model xếp hạng lại | nDCG@10 | FE@5 | hit@1 | recall@30 | GPU giây/câu | CPU giây/câu | VRAM (MB) |
|---|---|---|---|---|---|---|---|---|---|
| **B** | aiteam | aiteamrr | **0.736** | **0.824** | **0.706** | **0.846** | 0.82 | 50.00 | 2219 |
| **C** | aiteam | mMiniLM RQ3 (nhóm) | 0.698 | 0.788 | 0.612 | **0.846** | 0.23 | 5.16 | 1336 |
| **E** | e5-small RQ2 (nhóm) | aiteamrr | 0.664 | 0.729 | 0.612 | 0.768 | 0.81 | 51.36 | 1362 |
| **D** | e5-small RQ2 (nhóm) | mMiniLM RQ3 (nhóm) | 0.621 | 0.694 | 0.553 | 0.768 | 0.22 | 5.06 | 480 |
| **S0** | multilingual-e5-base gốc | mMiniLM gốc | 0.599 | 0.671 | 0.494 | 0.763 | 0.22 | 5.16 | 799 |
| **F** | aiteam | không có | 0.526 | 0.612 | 0.412 | **0.846** | 0.02 | 0.15 | 1092 |
| **G** | e5-small RQ2 (nhóm) | không có | 0.453 | 0.576 | 0.318 | 0.768 | 0.01 | 0.04 | 234 |

- `aiteam` và `aiteamrr` là model tìm và model xếp hạng lại công khai của AITeamVN. "(nhóm)" là model nhỏ do nhóm fine-tune trên Zalo Legal.
- Chất lượng tính trên 85 câu có đáp án. Số in đậm là cao nhất cột.
- GPU: RTX 2060, 100 câu. CPU: i5-12400F, 4 luồng, 10 câu. Thời gian là median, chưa gồm mạng, database và LLM.
- **nDCG@10** (chính): đoạn có bằng chứng nằm càng cao trong top 10 thì điểm càng cao. **FE@5**: top 5 có đủ mọi bằng chứng không. **hit@1**: đoạn đầu tiên có bằng chứng không. **recall@30**: tỷ lệ đoạn bằng chứng nằm trong top 30.

## Chênh lệch, CI 95%

Bootstrap theo cặp, 10000 lần, gom cụm theo tài liệu. CI chứa 0 nghĩa là chưa đủ để kết luận, không có nghĩa là hai bên ngang nhau.

| So sánh | Chỉ số | Hiệu | CI 95% | CI chứa 0? | Câu trái hơn / phải hơn / bằng |
|---|---|---|---|---|---|
| D − S0 | nDCG@10 | +0.023 | [−0.051; +0.090] | có | 29 / 23 / 33 |
| D − S0 | FE@5 | +0.024 | [−0.077; +0.124] | có | 9 / 7 / 69 |
| D − S0 | hit@1 | +0.059 | [−0.051; +0.167] | có | 14 / 9 / 62 |
| D − S0 | recall@30 | +0.005 | [−0.063; +0.071] | có | 10 / 9 / 66 |
| B − S0 | nDCG@10 | +0.137 | [+0.053; +0.223] | không | 38 / 16 / 31 |
| B − S0 | FE@5 | +0.153 | [+0.060; +0.256] | không | 14 / 1 / 70 |
| B − S0 | hit@1 | +0.212 | [+0.072; +0.344] | không | 27 / 9 / 49 |
| B − S0 | recall@30 | +0.083 | [+0.013; +0.161] | không | 19 / 8 / 58 |
| C − S0 | nDCG@10 | +0.099 | [+0.020; +0.180] | không | 36 / 19 / 30 |
| C − S0 | FE@5 | +0.118 | [+0.023; +0.220] | không | 13 / 3 / 69 |
| C − S0 | hit@1 | +0.118 | [+0.000; +0.231] | có | 18 / 8 / 59 |
| C − S0 | recall@30 | +0.083 | [+0.013; +0.161] | không | 19 / 8 / 58 |
| E − S0 | nDCG@10 | +0.066 | [−0.022; +0.149] | có | 32 / 20 / 33 |
| E − S0 | FE@5 | +0.059 | [−0.048; +0.165] | có | 11 / 6 / 68 |
| E − S0 | hit@1 | +0.118 | [−0.012; +0.236] | có | 20 / 10 / 55 |
| E − S0 | recall@30 | +0.005 | [−0.063; +0.071] | có | 10 / 9 / 66 |
| F − S0 | nDCG@10 | −0.073 | [−0.142; −0.002] | không | 17 / 40 / 28 |
| F − S0 | FE@5 | −0.059 | [−0.161; +0.049] | có | 7 / 12 / 66 |
| F − S0 | hit@1 | −0.082 | [−0.178; +0.011] | có | 6 / 13 / 66 |
| F − S0 | recall@30 | +0.083 | [+0.013; +0.161] | không | 19 / 8 / 58 |
| G − S0 | nDCG@10 | −0.145 | [−0.218; −0.075] | không | 15 / 47 / 23 |
| G − S0 | FE@5 | −0.094 | [−0.192; +0.000] | có | 6 / 14 / 65 |
| G − S0 | hit@1 | −0.176 | [−0.289; −0.070] | không | 6 / 21 / 58 |
| G − S0 | recall@30 | +0.005 | [−0.063; +0.071] | có | 10 / 9 / 66 |
| B − C | nDCG@10 | +0.038 | [−0.012; +0.086] | có | 25 / 15 / 45 |
| B − C | FE@5 | +0.035 | [−0.034; +0.105] | có | 6 / 3 / 76 |
| B − C | hit@1 | +0.094 | [−0.012; +0.198] | có | 13 / 5 / 67 |
| B − C | recall@30 | +0.000 | [+0.000; +0.000] | có | 0 / 0 / 85 |
| B − E | nDCG@10 | +0.071 | [+0.009; +0.145] | không | 16 / 8 / 61 |
| B − E | FE@5 | +0.094 | [+0.012; +0.184] | không | 10 / 2 / 73 |
| B − E | hit@1 | +0.094 | [+0.023; +0.179] | không | 9 / 1 / 75 |
| B − E | recall@30 | +0.078 | [+0.009; +0.155] | không | 16 / 6 / 63 |
| B − D | nDCG@10 | +0.115 | [+0.048; +0.186] | không | 35 / 11 / 39 |
| B − D | FE@5 | +0.129 | [+0.047; +0.221] | không | 13 / 2 / 70 |
| B − D | hit@1 | +0.153 | [+0.037; +0.263] | không | 18 / 5 / 62 |
| B − D | recall@30 | +0.078 | [+0.009; +0.155] | không | 16 / 6 / 63 |
| B − F | nDCG@10 | +0.210 | [+0.143; +0.273] | không | 51 / 9 / 25 |
| B − F | FE@5 | +0.212 | [+0.128; +0.298] | không | 19 / 1 / 65 |
| B − F | hit@1 | +0.294 | [+0.169; +0.412] | không | 30 / 5 / 50 |
| B − F | recall@30 | +0.000 | [+0.000; +0.000] | có | 0 / 0 / 85 |
| B − G | nDCG@10 | +0.283 | [+0.212; +0.355] | không | 62 / 6 / 17 |
| B − G | FE@5 | +0.247 | [+0.154; +0.342] | không | 22 / 1 / 62 |
| B − G | hit@1 | +0.388 | [+0.279; +0.500] | không | 35 / 2 / 48 |
| B − G | recall@30 | +0.078 | [+0.009; +0.155] | không | 16 / 6 / 63 |

## Theo nhóm câu hỏi

Nhóm nhỏ nên chỉ để tham khảo.

| Nhóm | Số câu | Chỉ số | B | C | E | D | S0 | F | G |
|---|---|---|---|---|---|---|---|---|---|
| file có chữ | 60 | nDCG@10 | 0.750 | 0.732 | 0.639 | 0.616 | 0.598 | 0.558 | 0.449 |
| file có chữ | 60 | FE@5 | 0.867 | 0.817 | 0.733 | 0.700 | 0.683 | 0.650 | 0.600 |
| file có chữ | 60 | hit@1 | 0.700 | 0.633 | 0.583 | 0.550 | 0.500 | 0.433 | 0.300 |
| file có chữ | 60 | recall@30 | 0.872 | 0.872 | 0.746 | 0.746 | 0.739 | 0.872 | 0.746 |
| scan/ảnh | 25 | nDCG@10 | 0.701 | 0.616 | 0.726 | 0.635 | 0.600 | 0.448 | 0.464 |
| scan/ảnh | 25 | FE@5 | 0.720 | 0.720 | 0.720 | 0.680 | 0.640 | 0.520 | 0.520 |
| scan/ảnh | 25 | hit@1 | 0.720 | 0.560 | 0.680 | 0.560 | 0.480 | 0.360 | 0.360 |
| scan/ảnh | 25 | recall@30 | 0.783 | 0.783 | 0.820 | 0.820 | 0.820 | 0.783 | 0.820 |
| viết chuẩn | 50 | nDCG@10 | 0.789 | 0.739 | 0.715 | 0.671 | 0.685 | 0.586 | 0.516 |
| viết chuẩn | 50 | FE@5 | 0.840 | 0.820 | 0.780 | 0.720 | 0.760 | 0.640 | 0.640 |
| viết chuẩn | 50 | hit@1 | 0.740 | 0.640 | 0.640 | 0.600 | 0.600 | 0.500 | 0.360 |
| viết chuẩn | 50 | recall@30 | 0.905 | 0.905 | 0.828 | 0.828 | 0.855 | 0.905 | 0.828 |
| teencode, sai chính tả, không dấu | 35 | nDCG@10 | 0.660 | 0.638 | 0.592 | 0.550 | 0.475 | 0.439 | 0.363 |
| teencode, sai chính tả, không dấu | 35 | FE@5 | 0.800 | 0.743 | 0.657 | 0.657 | 0.543 | 0.571 | 0.486 |
| teencode, sai chính tả, không dấu | 35 | hit@1 | 0.657 | 0.571 | 0.571 | 0.486 | 0.343 | 0.286 | 0.257 |
| teencode, sai chính tả, không dấu | 35 | recall@30 | 0.762 | 0.762 | 0.681 | 0.681 | 0.631 | 0.762 | 0.681 |

## Phần cứng chi tiết

Thời gian tính bằng ms mỗi câu, ghi median / p95.

| Mã | Máy | Tổng | Mã hóa câu hỏi | Tìm | Xếp hạng lại |
|---|---|---|---|---|---|
| B | NVIDIA GeForce RTX 2060 | 817.3 / 857.6 | 20.1 / 30.4 | 2.0 / 6.2 | 792.2 / 835.1 |
| C | NVIDIA GeForce RTX 2060 | 232.5 / 268.4 | 20.1 / 27.1 | 2.1 / 5.1 | 210.3 / 243.2 |
| E | NVIDIA GeForce RTX 2060 | 812.1 / 859.6 | 11.0 / 21.9 | 1.8 / 8.9 | 796.7 / 844.3 |
| D | NVIDIA GeForce RTX 2060 | 223.3 / 253.4 | 11.6 / 19.4 | 1.7 / 4.2 | 208.2 / 236.0 |
| S0 | NVIDIA GeForce RTX 2060 | 215.1 / 257.6 | 11.2 / 19.9 | 1.8 / 4.8 | 200.7 / 238.6 |
| F | NVIDIA GeForce RTX 2060 | 20.9 / 32.6 | 18.3 / 28.4 | 1.9 / 5.0 | 0.0 / 0.0 |
| G | NVIDIA GeForce RTX 2060 | 12.3 / 17.6 | 10.2 / 15.3 | 1.6 / 2.4 | 0.0 / 0.0 |
| B | CPU i5-12400F, 4 luồng | 50001.1 / 51554.2 | 134.2 / 161.4 | 6.5 / 9.4 | 49816.2 / 51405.0 |
| C | CPU i5-12400F, 4 luồng | 5156.6 / 5313.0 | 144.7 / 170.2 | 6.5 / 12.2 | 5006.7 / 5127.6 |
| E | CPU i5-12400F, 4 luồng | 51358.5 / 53236.9 | 31.7 / 87.8 | 5.2 / 8.1 | 51294.8 / 53196.4 |
| D | CPU i5-12400F, 4 luồng | 5061.6 / 5292.1 | 32.8 / 88.0 | 4.8 / 8.1 | 5015.8 / 5195.3 |
| S0 | CPU i5-12400F, 4 luồng | 5163.2 / 5417.1 | 83.8 / 110.9 | 5.2 / 8.2 | 5065.2 / 5336.9 |
| F | CPU i5-12400F, 4 luồng | 146.0 / 192.2 | 136.9 / 186.4 | 6.6 / 9.1 | 0.0 / 0.0 |
| G | CPU i5-12400F, 4 luồng | 35.9 / 72.0 | 31.2 / 68.5 | 3.7 / 8.4 | 0.0 / 0.0 |

| Mã | VRAM đỉnh (MB) | Số cặp xếp hạng lại/câu | Chỉ mục (MB) | Mã hóa kho trên GPU (giây) | Tham số (triệu) |
|---|---|---|---|---|---|
| B | 2219 | 60 | 6.15 | 51.3 | 1135.5 |
| C | 1336 | 60 | 6.15 | 51.3 | 685.4 |
| E | 1362 | 60 | 2.30 | 11.5 | 685.4 |
| D | 480 | 60 | 2.30 | 11.5 | 235.3 |
| S0 | 799 | 60 | 4.61 | 20.6 | 395.7 |
| F | 1092 | 0 | 6.15 | 51.3 | 567.8 |
| G | 234 | 0 | 2.30 | 11.5 | 117.7 |

## Cách chấm và hạn chế

- Đoạn chứa trích đoạn bằng chứng đã duyệt = 1, đoạn khác = 0, giống Zalo Legal. Không chấm tay từng đoạn.
- Đổi sang cách này **sau khi chạy nhưng trước khi tính điểm** (commit `82913805`).
- Đoạn khác cũng chứa đáp án nhưng không phải bằng chứng đã chọn vẫn bị tính 0.
- Không có kappa cho độ liên quan của từng đoạn.
- Chỉ 85 câu tính điểm nên khó thấy chênh lệch nhỏ. CPU chỉ đo 10 câu.
- S0 dùng e5-base, D dùng e5-small, nên hai bên khác cả cỡ model chứ không chỉ khác fine-tune.

## nDCG@10 từng câu

| Câu | Câu hỏi | Loại | Cách viết | B | C | E | D | S0 | F | G |
|---|---|---|---|---|---|---|---|---|---|---|
| Q001 | sao luu cau hinh he thong mang noi bo o xa phuong ben Khanh Hoa thi may lau phai lam 1 lan v | fact | không dấu | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| Q002 | ủa gửi file .exe qua mail cơ quan bên thi hành án Điện Biên có bị cấm hong dạ | fact | teencode/gen Z | 0.61 | 0.24 | 0.61 | 0.24 | 0.00 | 0.26 | 0.00 |
| Q003 | Ở Sở Du lịch Ninh Bình, đi làm thêm đúng ngày lễ thì được tính bao nhiêu phần trăm? | fact | viết chuẩn | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 0.51 | 0.39 |
| Q004 | Sự kiện của lãnh đạo Bộ Nội vụ kết thúc rồi thì tin phải lên cổng chậm nhất khi nào? | fact | viết chuẩn | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 0.92 | 0.92 |
| Q005 | lớp đào tạo bên quản lý thi hành án dân sự bế mạc xog thì bn ngày phải quyết toán kinh phí z | fact | sai chính tả | 1.00 | 1.00 | 1.00 | 1.00 | 0.00 | 0.63 | 0.00 |
| Q006 | Theo quy chế làm việc mẫu của Bộ năm 2005, các đơn vị phải nộp danh mục việc cần trình của năm sau trước ngày nào? | fact | viết chuẩn | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 0.92 | 0.41 |
| Q007 | viên chức Viện Khoa học Tổ chức nhà nước phải check hệ thống văn bản ngày mấy lần mới đủ kpi vậy mn | fact | teencode/gen Z | 1.00 | 0.65 | 1.00 | 0.92 | 0.45 | 0.31 | 0.81 |
| Q008 | Tôi gửi kiến nghị cho Bộ Nội vụ thì lâu nhất bao nhiêu ngày sẽ có trả lời? | fact | viết chuẩn | 0.50 | 0.45 | 0.50 | 0.45 | 0.61 | 0.26 | 0.47 |
| Q009 | Sở Tư pháp Hà Tĩnh: k đủ tiêu chuẩn mà muốn xin xe cơ quan đi công tác thì đoàn phải mấy mống trở lên | fact | teencode/gen Z | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 0.81 |
| Q010 | Khi nộp hồ sơ giấy vào lưu trữ ở Kiên Mộc, Lạng Sơn thì mục lục hồ sơ phải làm mấy bản? | fact | viết chuẩn | 1.00 | 1.00 | 1.00 | 1.00 | 0.92 | 0.80 | 0.85 |
| Q011 | ho sơ lưu trữ có thời hạn ở Sở Nội vụ Lạng Sơn giữ lâu nhât là bao nhiu năm | fact | sai chính tả | 1.00 | 1.00 | 1.00 | 1.00 | 0.69 | 0.22 | 0.65 |
| Q012 | Hằng năm Sở Công Thương Khánh Hòa phải trình mục tiêu chất lượng trước ngày mấy? | fact | viết chuẩn | 0.61 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| Q013 | Tiền thân của Thanh tra tỉnh Khánh Hòa là cơ quan nào, có từ năm bao nhiêu? | fact | viết chuẩn | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 0.82 |
| Q014 | Quy trình QT01.CSGT của Công an Khánh Hòa ban hành ngày nào? | fact | viết chuẩn | 0.72 | 0.58 | 0.62 | 0.59 | 0.66 | 0.57 | 0.37 |
| Q015 | quy trinh dang ky thuong tru cua cong an Khanh Hoa dua tren luat cu tru so may | fact | không dấu | 0.00 | 0.00 | 0.00 | 0.00 | 0.18 | 0.00 | 0.00 |
| Q016 | Ai có quyền ban hành kế hoạch kiểm tra của Tổ công tác kỷ luật lao động Bộ Nội vụ? | fact | viết chuẩn | 1.00 | 0.88 | 1.00 | 0.88 | 0.51 | 1.00 | 0.79 |
| Q017 | trong odoo có mấy cách để quăng cái chi phí lên hệ thống z, kể tui nghe với | fact | teencode/gen Z | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| Q018 | Muốn dùng app giới thiệu ứng viên của Odoo thì phải cài thêm những app nào trước? | fact | viết chuẩn | 1.00 | 0.63 | 1.00 | 1.00 | 1.00 | 0.39 | 1.00 |
| Q019 | kế hoach nghỉ việc (offboarding) mặc đinh của odoo có mấy bước, nếu có cài đội xe thì s | fact | sai chính tả | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 0.65 | 0.65 |
| Q020 | App Phê duyệt của Odoo có sẵn bao nhiêu loại yêu cầu? | fact | viết chuẩn | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| Q021 | tự bỏ tiền túi ra r muốn cty hoàn thì xài mục đơn thanh toán trong app phê duyệt dc hem | fact | teencode/gen Z | 0.61 | 0.61 | 1.00 | 1.00 | 1.00 | 0.61 | 0.00 |
| Q022 | Mặc định thì xe trong app Đội xe đi qua những giai đoạn nào? | fact | viết chuẩn | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 0.39 |
| Q023 | cookie tạm thời của wikimedia khi nào bay màu dạ | fact | teencode/gen Z | 0.88 | 1.00 | 0.88 | 1.00 | 0.57 | 0.41 | 0.79 |
| Q024 | Em 16 tuổi thì có được làm trong nhóm trả lời thư của Wikimedia và xem dữ liệu không công khai không? | fact | viết chuẩn | 1.00 | 0.92 | 1.00 | 0.92 | 1.00 | 0.88 | 0.57 |
| Q025 | tính lấy bản đồ wikimedia gắn vô app bán hàng của shop mình, okela hông | fact | teencode/gen Z | 0.39 | 0.50 | 0.36 | 0.39 | 1.00 | 0.00 | 0.00 |
| Q026 | Shop không muốn cộng thêm phí giao hàng qua bên thứ ba thì điền gì vào ô phí trong Odoo? | fact | viết chuẩn | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| Q027 | odoo ket nối đc vs mấy hãng vận chuyễn nào bên ngoài | fact | sai chính tả | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| Q028 | Đăng nhập xong thì khách xem lại hóa đơn và đơn hàng cũ ở đâu? | fact | viết chuẩn | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 0.50 | 0.69 |
| Q029 | màn hình cho khách xem ở quầy pos tối thiểu bn inch mới xài đc v ad | fact | teencode/gen Z | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 |
| Q030 | Tạo hồ sơ nhân viên mới có cài app Đánh giá thì lịch đánh giá kế tiếp tự đặt cách bao lâu? | fact | viết chuẩn | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 0.50 | 0.63 |
| Q031 | chứng chỉ của nv hiện màu cam là s, toang chưa | fact | teencode/gen Z | 1.00 | 1.00 | 1.00 | 1.00 | 0.00 | 0.49 | 0.56 |
| Q032 | Trong app Đội xe có thêm loại xe tải được không, hay chỉ có sẵn vài loại? | fact | viết chuẩn | 0.65 | 1.00 | 0.65 | 1.00 | 0.61 | 0.61 | 0.31 |
| Q033 | Có người dọa đánh tôi ngay bây giờ trên Wikipedia, tôi gửi thư cho địa chỉ nào? | fact | viết chuẩn | 1.00 | 0.57 | 0.00 | 0.00 | 0.65 | 1.00 | 0.00 |
| Q034 | donate cho wiki xong có bị bán info cho bên khác ko z, sợ quá | fact | teencode/gen Z | 0.77 | 0.37 | 0.47 | 0.20 | 0.77 | 0.77 | 0.17 |
| Q035 | Bản kê khai tài sản ở Sở Kế hoạch và Đầu tư Lạng Sơn phải dán công khai bao nhiêu ngày? | fact | viết chuẩn | 1.00 | 1.00 | 0.00 | 0.00 | 0.39 | 0.22 | 0.00 |
| Q036 | tao phieu dich vu cho xe trong odoo thi bat buoc dien may o, la o nao | fact | không dấu | 1.00 | 1.00 | 0.00 | 0.00 | 0.00 | 0.43 | 0.00 |
| Q037 | Odoo cài sẵn những chương trình khuyến mãi mẫu nào? | fact | viết chuẩn | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 0.63 | 1.00 |
| Q038 | mã ví điên tử có đổi lai đc ko shop oi, lỡ lộ r | fact | sai chính tả | 0.51 | 1.00 | 0.39 | 0.61 | 0.92 | 1.00 | 0.00 |
| Q039 | Khách quét mã QR chỉ để xem món, hay đặt và trả tiền luôn được? | fact | viết chuẩn | 0.50 | 0.43 | 0.50 | 0.43 | 1.00 | 1.00 | 1.00 |
| Q040 | Wikimedia chuyển hẳn sang HTTPS từ năm nào? | fact | viết chuẩn | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 0.92 | 0.80 |
| Q041 | Làm sao để mời một khách tạo tài khoản trên web bán hàng Odoo? | procedure | viết chuẩn | 1.00 | 1.00 | 1.00 | 1.00 | 0.65 | 1.00 | 1.00 |
| Q042 | chỉ tui cách cấp quyền portal cho khách trong odoo vs, tui gà lắm | procedure | teencode/gen Z | 0.88 | 0.47 | 0.88 | 0.51 | 0.52 | 0.43 | 0.31 |
| Q043 | Tôi muốn cho một đồng nghiệp thành quản trị viên Odoo thì chỉnh ở đâu? | procedure | viết chuẩn | 0.63 | 0.63 | 0.63 | 0.63 | 0.50 | 0.50 | 0.33 |
| Q044 | tạo phòg ban mới trog odoo lam sao z ạ | procedure | sai chính tả | 0.61 | 0.61 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| Q045 | Công ty muốn thêm một mục chi phí riêng cho dụng cụ thì thao tác thế nào? | procedure | viết chuẩn | 0.77 | 0.77 | 0.77 | 0.77 | 0.77 | 0.77 | 0.93 |
| Q046 | muon tao yeu cau bao gia moi gui nha cung cap thi bam vao dau | procedure | không dấu | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| Q047 | Đếm kho xong thấy lệch, tôi phải làm gì để số trên hệ thống khớp với thực tế? | procedure | viết chuẩn | 0.65 | 0.41 | 0.65 | 0.41 | 0.47 | 0.20 | 0.31 |
| Q048 | khách trả hàng hư cần sửa thì flow xử lý từ a-z là sao mng | procedure | teencode/gen Z | 0.43 | 0.36 | 0.43 | 0.33 | 1.00 | 0.39 | 1.00 |
| Q049 | Bên tuyển dụng muốn đặt lịch phỏng vấn cho ứng viên thì bắt đầu từ đâu? | procedure | viết chuẩn | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 0.36 | 0.63 |
| Q050 | Đơn khiếu nại của tôi gửi nhầm nơi không có thẩm quyền thì họ sẽ xử lý ra sao? (đơn thư ở Khánh Hòa) | procedure | viết chuẩn | 0.00 | 0.43 | 0.00 | 0.43 | 1.00 | 1.00 | 0.00 |
| Q051 | mai có việc gấp xin nghỉ 1 ngày thì phải báo ai, bên thi hành án Lai Châu á | procedure | teencode/gen Z | 0.39 | 1.00 | 0.82 | 1.00 | 0.69 | 0.00 | 0.31 |
| Q052 | Muốn tạo nhiều yêu cầu báo giá thay thế để so giá giữa các nhà cung cấp trong Odoo thì bật tính năng nào, ở đâu? | procedure | viết chuẩn | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 0.63 |
| Q053 | đăg tin tuyển vị trí mới trên odoo bấm chổ nào | procedure | sai chính tả | 1.00 | 1.00 | 1.00 | 1.00 | 0.63 | 0.63 | 1.00 |
| Q054 | Xe công ty bị tai nạn thì ghi nhận việc sửa chữa trong Odoo bằng cách nào? | procedure | viết chuẩn | 0.87 | 0.62 | 0.87 | 0.62 | 0.68 | 0.67 | 0.68 |
| Q055 | Làm sao để bật theo dõi hạn sử dụng hàng hóa trong kho? | procedure | viết chuẩn | 1.00 | 0.63 | 1.00 | 0.63 | 0.43 | 0.00 | 0.39 |
| Q056 | Theo danh mục cắt giảm thời gian của Sở Nông nghiệp và Môi trường, xin điều chỉnh giấy phép môi trường giờ còn mất bao nhiêu ngày? | table | viết chuẩn | 0.61 | 0.61 | 0.61 | 0.61 | 0.54 | 0.39 | 0.00 |
| Q057 | trong danh muc cat giam thoi gian cua So Nong nghiep va Moi truong, tham dinh bao cao danh gia tac dong moi truong duoc rut tu may ngay xuong may ngay | table | không dấu | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 | 0.00 |
| Q058 | nghỉ việc r, xin trợ cấp thất nghiệp bên Sở Nội vụ bao lâu mới xong v, đang đói | table | teencode/gen Z | 0.61 | 0.88 | 0.00 | 0.31 | 0.00 | 0.62 | 0.00 |
| Q059 | Theo danh mục cắt giảm thời gian của Sở Nội vụ, doanh nghiệp đăng ký nội quy lao động thì còn mấy ngày? | table | viết chuẩn | 1.00 | 1.00 | 0.00 | 0.00 | 0.00 | 0.18 | 0.00 |
| Q060 | Thủ tục giải thể trường mầm non ở An Giang rút còn bao nhiêu ngày làm việc? | table | viết chuẩn | 0.81 | 0.88 | 0.61 | 0.39 | 0.18 | 0.88 | 0.00 |
| Q061 | công nhân trường tiểu hoc đạt chuẩn quôc gia ở An Giang mất bao lâu vậy | table | sai chính tả | 0.63 | 0.50 | 0.63 | 0.50 | 0.00 | 0.50 | 0.50 |
| Q062 | Mẫu email "Không còn quan tâm" dùng cho những lý do từ chối nào? | table | viết chuẩn | 0.69 | 0.69 | 0.69 | 0.69 | 0.92 | 0.83 | 0.44 |
| Q063 | Odoo có sẵn những loại khấu trừ lương nào? | table | viết chuẩn | 0.61 | 0.61 | 0.61 | 0.88 | 0.85 | 0.61 | 0.85 |
| Q064 | Khi tiếp nhận hồ sơ đăng ký xe máy lần đầu ở công an xã Khánh Hòa thì dùng phiếu theo mẫu nào? | table | viết chuẩn | 1.00 | 0.69 | 1.00 | 0.69 | 0.69 | 0.00 | 0.61 |
| Q065 | thời gian trung bình giữa 2 lần máy hư tính bằng giờ hay ngày á | table | teencode/gen Z | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 0.88 |
| Q066 | Khi đo sản phẩm, khai báo mức nhỏ nhất và lớn nhất chấp nhận được ở đâu? | table | viết chuẩn | 1.00 | 1.00 | 0.00 | 0.00 | 1.00 | 0.39 | 0.00 |
| Q067 | cty set 15p có lợi cho cty, tan làm 5h mà 5h14 mới bấm ra thì có đc tính OT ko hay làm từ thiện | table | teencode/gen Z | 1.00 | 0.79 | 1.00 | 0.61 | 0.39 | 0.36 | 0.56 |
| Q068 | Chiến lược xuất kho LIFO lấy hàng theo thứ tự nào? | table | viết chuẩn | 1.00 | 1.00 | 1.00 | 1.00 | 0.97 | 0.74 | 0.95 |
| Q069 | đơn nghỉ phép màu xanh lá vs màu vàng khác j nhau z | table | sai chính tả | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 1.00 | 0.62 |
| Q070 | Nhà đứng tên tôi ở Khánh Hòa, đăng ký thường trú vào đó thì cần giấy tờ gì? | table | viết chuẩn | 0.41 | 0.24 | 0.69 | 0.39 | 0.00 | 0.00 | 0.20 |
| Q071 | Mật khẩu Wi-Fi ở Ban Quản lý Khu kinh tế Khánh Hòa và mật khẩu VPN ở THADS Điện Biên, bên nào phải đổi thường xuyên hơn? | multi | viết chuẩn | 0.64 | 0.20 | 0.96 | 0.56 | 0.00 | 0.39 | 0.60 |
| Q072 | mới tậu 1 con ô tô vs 1 con xe máy ở Khánh Hòa, đki lần đầu mỗi con ra đâu v | multi | teencode/gen Z | 0.00 | 0.00 | 0.11 | 0.00 | 0.25 | 0.17 | 0.00 |
| Q073 | Ở cơ quan BHXH, việc xong bao lâu thì phải nộp hồ sơ vào lưu trữ, và nếu xin giữ lại thì được thêm tối đa bao lâu? | multi | viết chuẩn | 0.42 | 0.54 | 0.25 | 0.27 | 0.52 | 0.33 | 0.41 |
| Q074 | Sở Công Thương và Sở Y tế Khánh Hòa: số lần đánh giá nội bộ tối thiểu mỗi năm có khác nhau không? | multi | viết chuẩn | 0.47 | 0.53 | 0.47 | 0.30 | 0.47 | 0.47 | 0.47 |
| Q075 | Bảng quy trình giải quyết thủ tục hành chính của Sở Công Thương và Sở Y tế Khánh Hòa có số cột khác nhau thế nào? | multi | viết chuẩn | 0.75 | 0.98 | 0.75 | 0.98 | 0.91 | 0.55 | 0.71 |
| Q076 | wikimedia giữ info cá nhân của mình tầm mấy ngày, với lại muốn đổi chính sách thì phải hỏi ý kiến mọi ng ít nhất bao lâu | multi | teencode/gen Z | 0.92 | 0.93 | 0.25 | 0.39 | 0.57 | 0.63 | 0.00 |
| Q077 | Xem kế hoạch mặc định cho người mới vào và người nghỉ việc trong Odoo ở menu nào, có cùng chỗ không? | multi | viết chuẩn | 0.00 | 0.00 | 0.57 | 0.26 | 0.00 | 0.00 | 0.47 |
| Q078 | lái xe đi làm 48 dặm thì odoo tính ra nhiêu tiền, xong cty trả lại qua đường nào đc | multi | teencode/gen Z | 0.61 | 0.26 | 0.61 | 0.24 | 0.00 | 0.00 | 0.22 |
| Q079 | Dữ liệu trên cổng Bộ Nội vụ được sao lưu ít nhất mấy lần một tuần, và tin tức đăng lên thì hiển thị trong bao lâu? | multi | viết chuẩn | 0.97 | 1.00 | 0.97 | 1.00 | 1.00 | 0.91 | 0.59 |
| Q080 | Để được xem dữ liệu cá nhân không công khai của Wikimedia cần bao nhiêu tuổi, và muốn đưa dữ liệu đó cho công an thì phải báo trước mấy ngày? | multi | viết chuẩn | 1.00 | 0.64 | 1.00 | 0.64 | 0.96 | 0.89 | 0.79 |
| Q081 | khiêu nại lần đầu vs lần 2 ở thanh tra Ninh Bình thì hạn giải quyêt bn ngày | multi | sai chính tả | 0.59 | 0.64 | 0.59 | 0.56 | 0.56 | 0.64 | 0.64 |
| Q082 | Vắng mặt mấy ngày thì phải báo cấp trên: người đứng đầu đơn vị theo quy chế mẫu của Bộ (2005) và Phó trưởng THADS Lai Châu? | multi | viết chuẩn | 0.37 | 0.80 | 0.29 | 0.53 | 0.39 | 0.42 | 0.20 |
| Q083 | Bán hàng dễ hỏng trong Odoo: muốn theo dõi hạn dùng thì Loại sản phẩm phải đặt là gì, và chọn chiến lược lấy hàng cho cả một danh mục sản phẩm ở menu nào? | multi | viết chuẩn | 0.00 | 0.00 | 0.30 | 0.00 | 0.00 | 0.00 | 0.00 |
| Q084 | order cơm trưa trên odoo thì bị trừ tiền ở đâu, xong lúc cơm tới thì mình đc báo bằng cách nào | multi | teencode/gen Z | 0.65 | 0.53 | 0.70 | 0.44 | 0.45 | 0.20 | 0.23 |
| Q085 | Khách dùng cổng thông tin có sửa được tài liệu không, và ai được đổi quyền truy cập của người dùng? | multi | viết chuẩn | 0.80 | 0.61 | 0.80 | 0.61 | 0.00 | 0.19 | 0.20 |

---

# RQ5 phần 2: bước rewrite, tắt và bật

LLM viết lại câu hỏi trước khi tìm, theo chỉ dẫn mặc định của `main` ở `bd9dde3f`, model `qwen/qwen3.8-27b`, temperature 0. Mỗi câu viết lại **một lần**, cả 7 cấu hình dùng chung. 51/100 câu bị đổi chữ, 11 câu bị tách làm hai và tìm hai lần (Q019, Q073, Q076, Q077, Q078, Q079, Q080, Q083, Q084, Q085, Q099).

## Tất cả 85 câu có đáp án

| Mã | nDCG@10 tắt → bật | Hiệu | CI 95% | CI chứa 0? | Câu tốt hơn / kém hơn | FE@5 | hit@1 | recall@30 |
|---|---|---|---|---|---|---|---|---|
| **B** | 0.736 → 0.767 | +0.032 | [−0.011; +0.077] | có | 16 / 11 | 0.824 → 0.882 | 0.706 → 0.682 | 0.846 → 0.903 |
| **C** | 0.698 → 0.738 | +0.040 | [+0.003; +0.080] | không | 15 / 10 | 0.788 → 0.847 | 0.612 → 0.647 | 0.846 → 0.903 |
| **E** | 0.664 → 0.718 | +0.054 | [+0.005; +0.107] | không | 18 / 10 | 0.729 → 0.800 | 0.612 → 0.635 | 0.768 → 0.861 |
| **D** | 0.621 → 0.698 | +0.077 | [+0.034; +0.125] | không | 19 / 9 | 0.694 → 0.776 | 0.553 → 0.612 | 0.768 → 0.861 |
| **S0** | 0.599 → 0.643 | +0.045 | [−0.003; +0.100] | có | 13 / 12 | 0.671 → 0.741 | 0.494 → 0.529 | 0.763 → 0.814 |
| **F** | 0.526 → 0.567 | +0.041 | [−0.000; +0.085] | có | 22 / 11 | 0.612 → 0.682 | 0.412 → 0.447 | 0.846 → 0.877 |
| **G** | 0.453 → 0.520 | +0.067 | [+0.024; +0.114] | không | 24 / 9 | 0.576 → 0.624 | 0.318 → 0.388 | 0.768 → 0.857 |

## 35 câu teencode, sai chính tả, không dấu

| Mã | nDCG@10 tắt → bật | Hiệu | CI 95% | CI chứa 0? | Câu tốt hơn / kém hơn | FE@5 | hit@1 | recall@30 |
|---|---|---|---|---|---|---|---|---|
| **B** | 0.660 → 0.703 | +0.044 | [−0.045; +0.141] | có | 11 / 8 | 0.800 → 0.857 | 0.657 → 0.600 | 0.762 → 0.895 |
| **C** | 0.638 → 0.713 | +0.075 | [−0.008; +0.165] | có | 12 / 7 | 0.743 → 0.829 | 0.571 → 0.629 | 0.762 → 0.895 |
| **E** | 0.592 → 0.701 | +0.109 | [+0.001; +0.226] | không | 13 / 6 | 0.657 → 0.800 | 0.571 → 0.629 | 0.681 → 0.881 |
| **D** | 0.550 → 0.690 | +0.140 | [+0.044; +0.244] | không | 14 / 7 | 0.657 → 0.800 | 0.486 → 0.600 | 0.681 → 0.881 |
| **S0** | 0.475 → 0.589 | +0.114 | [+0.001; +0.243] | không | 12 / 8 | 0.543 → 0.714 | 0.343 → 0.457 | 0.631 → 0.755 |
| **F** | 0.439 → 0.558 | +0.119 | [+0.026; +0.212] | không | 20 / 8 | 0.571 → 0.714 | 0.286 → 0.400 | 0.762 → 0.881 |
| **G** | 0.363 → 0.531 | +0.168 | [+0.076; +0.271] | không | 22 / 5 | 0.486 → 0.600 | 0.257 → 0.429 | 0.681 → 0.871 |

## 50 câu viết chuẩn

| Mã | nDCG@10 tắt → bật | Hiệu | CI 95% | CI chứa 0? | Câu tốt hơn / kém hơn | FE@5 | hit@1 | recall@30 |
|---|---|---|---|---|---|---|---|---|
| **B** | 0.789 → 0.812 | +0.023 | [−0.009; +0.064] | có | 5 / 3 | 0.840 → 0.900 | 0.740 → 0.740 | 0.905 → 0.908 |
| **C** | 0.739 → 0.756 | +0.016 | [−0.009; +0.044] | có | 3 / 3 | 0.820 → 0.860 | 0.640 → 0.660 | 0.905 → 0.908 |
| **E** | 0.715 → 0.730 | +0.015 | [−0.020; +0.050] | có | 5 / 4 | 0.780 → 0.800 | 0.640 → 0.640 | 0.828 → 0.847 |
| **D** | 0.671 → 0.704 | +0.033 | [+0.005; +0.064] | không | 5 / 2 | 0.720 → 0.760 | 0.600 → 0.620 | 0.828 → 0.847 |
| **S0** | 0.685 → 0.682 | −0.003 | [−0.017; +0.011] | có | 1 / 4 | 0.760 → 0.760 | 0.600 → 0.580 | 0.855 → 0.855 |
| **F** | 0.586 → 0.573 | −0.013 | [−0.035; +0.006] | có | 2 / 3 | 0.640 → 0.660 | 0.500 → 0.480 | 0.905 → 0.875 |
| **G** | 0.516 → 0.512 | −0.005 | [−0.022; +0.009] | có | 2 / 4 | 0.640 → 0.640 | 0.360 → 0.360 | 0.828 → 0.847 |

## Thời gian tìm mỗi câu (giây, median)

Chưa gồm mạng, database và LLM. GPU đo 100 câu, CPU nhà và CPU VPS 10 câu. CPU nhà: i5-12400F, 4 luồng. VPS: 6 vCPU AMD EPYC, 5 luồng như production, web vẫn chạy cùng lúc.

| Mã | GPU nhà, tắt | GPU nhà, bật | CPU nhà, tắt | CPU nhà, bật | CPU VPS, tắt | CPU VPS, bật |
|---|---|---|---|---|---|---|
| **B** | 0.82 | 0.83 | 50.00 | 51.27 | 132.19 | 134.92 |
| **C** | 0.23 | 0.24 | 5.16 | 5.09 | 12.15 | 13.29 |
| **E** | 0.81 | 0.82 | 51.36 | 51.51 | 172.71 | 157.05 |
| **D** | 0.22 | 0.23 | 5.06 | 5.05 | 10.97 | 10.25 |
| **S0** | 0.22 | 0.25 | 5.16 | 5.09 | 13.33 | 11.00 |
| **F** | 0.02 | 0.02 | 0.15 | 0.16 | 0.43 | 0.45 |
| **G** | 0.01 | 0.02 | 0.04 | 0.04 | 0.14 | 0.15 |

**p95:**

| Mã | GPU nhà, tắt | GPU nhà, bật | CPU nhà, tắt | CPU nhà, bật | CPU VPS, tắt | CPU VPS, bật |
|---|---|---|---|---|---|---|
| **B** | 0.86 | 1.63 | 51.55 | 53.33 | 143.09 | 147.96 |
| **C** | 0.27 | 0.49 | 5.31 | 5.30 | 15.90 | 20.55 |
| **E** | 0.86 | 1.64 | 53.24 | 52.35 | 213.98 | 187.26 |
| **D** | 0.25 | 0.48 | 5.29 | 5.23 | 13.83 | 12.46 |
| **S0** | 0.26 | 0.47 | 5.42 | 5.21 | 18.19 | 15.01 |
| **F** | 0.03 | 0.04 | 0.19 | 0.17 | 0.49 | 0.54 |
| **G** | 0.02 | 0.05 | 0.07 | 0.10 | 0.15 | 0.29 |

**Thời gian LLM viết lại, cộng thêm vào mỗi câu:** median 0.34 giây, p95 1.41 giây, gọi từ máy nhà.

## Hạn chế của phần 2

- Thiết kế sau khi đã xem điểm phần 1 trên cùng bộ câu hỏi, nên chỉ mang tính thăm dò.
- Có 7 phép so, nên một CI lẻ không chứa 0 chưa đủ để kết luận chắc.
- Mỗi câu chỉ viết lại một lần. Lần khác LLM có thể viết hơi khác.
- 10 câu đo CPU không có câu nào bị tách làm hai.
- Chỉ dẫn rewrite mới hơn trên `main` (`51c0064a`) không được dùng, vì có thêm `bn` và `r`, hai chữ có trong đề RQ5.

---

# RQ5 phần thêm: model trả phí của Voyage

Đo ngày 24/12/2026, gọi API từ VPS. **V1** = `voyage-4-large` (1024 chiều). **V2** = V1 + `rerank-3`. Cùng 3147 đoạn, 100 câu hỏi, lấy 100 đoạn giữ 30, cùng cách chấm trên 85 câu. **Đo thêm sau khi đã biết điểm 7 cấu hình kia, nên chỉ để tham khảo.**

## Điểm, không rewrite → có rewrite

| Mã | Model tìm | Model xếp hạng lại | nDCG@10 | FE@5 | hit@1 | recall@30 |
|---|---|---|---|---|---|---|
| **V2** | voyage-4-large | rerank-3 | 0.843 → 0.880 | 0.894 → 0.953 | 0.741 → 0.800 | 0.974 → 0.971 |
| **V1** | voyage-4-large | không có | 0.744 → 0.747 | 0.847 → 0.859 | 0.588 → 0.576 | 0.974 → 0.971 |
| **B** | aiteam | aiteamrr | 0.736 → 0.767 | 0.824 → 0.882 | 0.706 → 0.682 | 0.846 → 0.903 |
| **C** | aiteam | mMiniLM RQ3 | 0.698 → 0.738 | 0.788 → 0.847 | 0.612 → 0.647 | 0.846 → 0.903 |
| **D** | e5-small RQ2 | mMiniLM RQ3 | 0.621 → 0.698 | 0.694 → 0.776 | 0.553 → 0.612 | 0.768 → 0.861 |

## Chênh lệch, CI 95%

Bootstrap theo cặp, 10000 lần, gom cụm theo tài liệu.

| So sánh | Rewrite | Chỉ số | Hiệu | CI 95% | CI chứa 0? | Câu tốt hơn / kém hơn |
|---|---|---|---|---|---|---|
| V2 − V1 | không | nDCG@10 | +0.098 | [+0.058; +0.139] | không | 38 / 13 |
| V2 − V1 | không | FE@5 | +0.047 | [−0.013; +0.107] | có | 6 / 2 |
| V2 − V1 | không | hit@1 | +0.153 | [+0.052; +0.256] | không | 17 / 4 |
| V2 − V1 | không | recall@30 | +0.000 | [+0.000; +0.000] | có | 0 / 0 |
| V2 − V1 | có | nDCG@10 | +0.133 | [+0.091; +0.175] | không | 42 / 8 |
| V2 − V1 | có | FE@5 | +0.094 | [+0.038; +0.150] | không | 8 / 0 |
| V2 − V1 | có | hit@1 | +0.224 | [+0.118; +0.330] | không | 23 / 4 |
| V2 − V1 | có | recall@30 | +0.000 | [+0.000; +0.000] | có | 0 / 0 |
| V2 − B | không | nDCG@10 | +0.107 | [+0.049; +0.167] | không | 35 / 12 |
| V2 − B | không | FE@5 | +0.071 | [+0.012; +0.136] | không | 7 / 1 |
| V2 − B | không | hit@1 | +0.035 | [−0.067; +0.146] | có | 11 / 8 |
| V2 − B | không | recall@30 | +0.128 | [+0.061; +0.199] | không | 17 / 1 |
| V2 − B | có | nDCG@10 | +0.113 | [+0.053; +0.175] | không | 33 / 12 |
| V2 − B | có | FE@5 | +0.071 | [+0.000; +0.141] | có | 7 / 1 |
| V2 − B | có | hit@1 | +0.118 | [+0.000; +0.235] | có | 17 / 7 |
| V2 − B | có | recall@30 | +0.068 | [+0.024; +0.114] | không | 14 / 2 |
| V2 − C | không | nDCG@10 | +0.145 | [+0.088; +0.206] | không | 37 / 8 |
| V2 − C | không | FE@5 | +0.106 | [+0.036; +0.179] | không | 10 / 1 |
| V2 − C | không | hit@1 | +0.129 | [+0.025; +0.237] | không | 16 / 5 |
| V2 − C | không | recall@30 | +0.128 | [+0.061; +0.199] | không | 17 / 1 |
| V2 − C | có | nDCG@10 | +0.142 | [+0.086; +0.202] | không | 35 / 8 |
| V2 − C | có | FE@5 | +0.106 | [+0.043; +0.180] | không | 10 / 1 |
| V2 − C | có | hit@1 | +0.153 | [+0.048; +0.261] | không | 19 / 6 |
| V2 − C | có | recall@30 | +0.068 | [+0.024; +0.114] | không | 14 / 2 |
| V2 − D | không | nDCG@10 | +0.222 | [+0.149; +0.298] | không | 44 / 5 |
| V2 − D | không | FE@5 | +0.200 | [+0.115; +0.294] | không | 18 / 1 |
| V2 − D | không | hit@1 | +0.188 | [+0.086; +0.298] | không | 20 / 4 |
| V2 − D | không | recall@30 | +0.206 | [+0.127; +0.291] | không | 24 / 1 |
| V2 − D | có | nDCG@10 | +0.182 | [+0.114; +0.257] | không | 39 / 7 |
| V2 − D | có | FE@5 | +0.176 | [+0.093; +0.271] | không | 16 / 1 |
| V2 − D | có | hit@1 | +0.188 | [+0.081; +0.300] | không | 21 / 5 |
| V2 − D | có | recall@30 | +0.110 | [+0.053; +0.176] | không | 16 / 2 |
| V1 − B | không | nDCG@10 | +0.009 | [−0.057; +0.076] | có | 27 / 31 |
| V1 − B | không | FE@5 | +0.024 | [−0.046; +0.100] | có | 6 / 4 |
| V1 − B | không | hit@1 | −0.118 | [−0.247; +0.021] | có | 10 / 20 |
| V1 − B | không | recall@30 | +0.128 | [+0.061; +0.199] | không | 17 / 1 |
| V1 − B | có | nDCG@10 | −0.020 | [−0.087; +0.048] | có | 28 / 32 |
| V1 − B | có | FE@5 | −0.024 | [−0.096; +0.049] | có | 4 / 6 |
| V1 − B | có | hit@1 | −0.106 | [−0.244; +0.035] | có | 12 / 21 |
| V1 − B | có | recall@30 | +0.068 | [+0.024; +0.114] | không | 14 / 2 |
| V1 − C | không | nDCG@10 | +0.047 | [−0.022; +0.119] | có | 31 / 25 |
| V1 − C | không | FE@5 | +0.059 | [−0.012; +0.140] | có | 8 / 3 |
| V1 − C | không | hit@1 | −0.024 | [−0.155; +0.111] | có | 14 / 16 |
| V1 − C | không | recall@30 | +0.128 | [+0.061; +0.199] | không | 17 / 1 |
| V1 − C | có | nDCG@10 | +0.009 | [−0.060; +0.081] | có | 28 / 29 |
| V1 − C | có | FE@5 | +0.012 | [−0.063; +0.091] | có | 6 / 5 |
| V1 − C | có | hit@1 | −0.071 | [−0.198; +0.062] | có | 13 / 19 |
| V1 − C | có | recall@30 | +0.068 | [+0.024; +0.114] | không | 14 / 2 |
| V1 − D | không | nDCG@10 | +0.123 | [+0.049; +0.203] | không | 38 / 19 |
| V1 − D | không | FE@5 | +0.153 | [+0.059; +0.259] | không | 16 / 3 |
| V1 − D | không | hit@1 | +0.035 | [−0.081; +0.159] | có | 15 / 12 |
| V1 − D | không | recall@30 | +0.206 | [+0.127; +0.291] | không | 24 / 1 |
| V1 − D | có | nDCG@10 | +0.049 | [−0.028; +0.131] | có | 32 / 26 |
| V1 − D | có | FE@5 | +0.082 | [−0.011; +0.182] | có | 12 / 5 |
| V1 − D | có | hit@1 | −0.035 | [−0.163; +0.096] | có | 14 / 17 |
| V1 − D | có | recall@30 | +0.110 | [+0.053; +0.176] | không | 16 / 2 |

**Bật rewrite trừ tắt rewrite:**

| Mã | Chỉ số | Hiệu | CI 95% | CI chứa 0? | Câu tốt hơn / kém hơn |
|---|---|---|---|---|---|
| V2 | nDCG@10 | +0.038 | [+0.005; +0.074] | không | 13 / 8 |
| V2 | FE@5 | +0.059 | [+0.013; +0.110] | không | 5 / 0 |
| V2 | hit@1 | +0.059 | [+0.000; +0.120] | có | 6 / 1 |
| V2 | recall@30 | −0.003 | [−0.009; +0.000] | có | 0 / 1 |
| V1 | nDCG@10 | +0.003 | [−0.032; +0.038] | có | 11 / 12 |
| V1 | FE@5 | +0.012 | [−0.025; +0.052] | có | 2 / 1 |
| V1 | hit@1 | −0.012 | [−0.064; +0.037] | có | 2 / 3 |
| V1 | recall@30 | −0.003 | [−0.009; +0.000] | có | 0 / 1 |

## nDCG@10 theo nhóm câu, không rewrite → có rewrite

| Nhóm | V2 | V1 | B | C | D |
|---|---|---|---|---|---|
| Viết chuẩn (50) | 0.865 → 0.873 | 0.754 → 0.763 | 0.789 → 0.812 | 0.739 → 0.756 | 0.671 → 0.704 |
| Teencode, sai chính tả (35) | 0.811 → 0.891 | 0.731 → 0.724 | 0.660 → 0.703 | 0.638 → 0.713 | 0.550 → 0.690 |
| File có chữ (60) | 0.865 → 0.892 | 0.778 → 0.782 | 0.750 → 0.787 | 0.732 → 0.770 | 0.616 → 0.690 |
| Scan, ảnh (25) | 0.790 → 0.853 | 0.663 → 0.664 | 0.701 → 0.720 | 0.616 → 0.661 | 0.635 → 0.717 |

## Thời gian mỗi câu, ms, median / p95

| Mã | Rewrite | Tổng | Mã hóa câu hỏi | Tìm | Xếp hạng lại |
|---|---|---|---|---|---|
| V2 | không | 1713 / 2495 | 341 / 716 | 21 / 180 | 1224 / 2135 |
| V2 | có | 1569 / 3583 | 332 / 1011 | 16 / 172 | 1041 / 2722 |
| V1 | không | 362 / 746 | 341 / 716 | 20 / 153 | 0 / 0 |
| V1 | có | 357 / 1037 | 332 / 1011 | 19 / 176 | 0 / 0 |

- Gồm đường mạng từ VPS tới Voyage. Bảy cấu hình kia chạy ngay trên máy, không qua mạng.
- **Thời gian của V2 không so được:** key không gắn thẻ bị giới hạn, nên mỗi lần xếp hạng lại 30 đoạn phải chia làm hai lệnh 15 đoạn. Lúc chờ giới hạn không tính vào thời gian. Điểm vẫn so được.
- Mã hóa cả kho: 151.3 giây tính riêng lúc gọi, không tính lúc chờ giới hạn. Vector cả kho 6.15 MB. Không biết VRAM và số tham số.

## Mã hóa cả kho 3147 đoạn

| Model | Cấu hình | GPU nhà (giây) | CPU VPS (phút) | Vector cả kho (MB) |
|---|---|---|---|---|
| e5-small RQ2 | G, D, E | 11.5 | 23.8 | 2.30 |
| e5-base gốc | S0 | 20.6 | 62.4 | 4.61 |
| aiteam | F, C, B | 51.3 | 163.2 | 6.15 |

CPU VPS: 5 luồng, 16 đoạn mỗi lượt, đo một lần cho mỗi model, web vẫn chạy.

## Token

| Model | Việc | Token | Giá nếu trả tiền |
|---|---|---|---|
| voyage-4-large | Cả kho + 100 câu hỏi | 1,690,466 | $0.20 |
| rerank-3 | 100 câu, không rewrite | 1,660,555 | $0.08 |
| rerank-3 | 100 câu, có rewrite | 1,832,458 | $0.09 |

Khoảng 16,606 token rerank mỗi câu, tức khoảng $0.83 cho 1000 câu. Lần đo này nằm trong phần miễn phí của Voyage.

## Hạn chế của phần thêm

- Tài liệu và câu hỏi phải gửi cho công ty khác. Kho RQ5 là tài liệu công khai nên đo được; tài liệu nội bộ thì phải cân nhắc.
- `rerank-3` đọc nguyên đoạn. Các reranker kia chỉ đọc 512 token mỗi lần nên phải chia cửa sổ (MaxP).
- Tài liệu có sẵn trên mạng, nên model của Voyage có thể đã thấy khi train.
- Model gọi qua API có thể đổi mà không báo, nên chạy lại chưa chắc ra đúng số này.
