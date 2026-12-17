# Phân công rà soát học thuật RQ1–RQ4 (17/12/2026)

Mốc đối chiếu `be46cd1b`. P0 cần xử lý trước khi chốt kết luận, P1 củng cố bằng chứng, P2 dành cho nghiên cứu tiếp theo. Đánh dấu hoàn thành khi có liên kết đến bảng kết quả hoặc đoạn kết luận đã sửa. Với thí nghiệm chưa chạy, ghi rõ giới hạn của bằng chứng hiện có.

Giữ nguyên kết quả đóng băng. Ghi riêng mọi phân tích bổ sung sau khi xem test, kèm commit, seed, dữ liệu và lệnh tái lập. Chỉ chọn cấu hình trên dev. Các lượt chạy mới cho RQ4 là đề xuất nếu nhóm mở lại thí nghiệm.

## [RQ1 · Truy hồi công khai](../rq1/README.md) — Quốc An phụ trách V2, Nhân đối chiếu V1

- [ ] **P0 · Kiểm tra lỗi bằng người đọc.** _Chờ thành viên đọc: phiếu đọc mù và script κ ở [human-read/](../rq1/results/v2-test/human-read/)._ Đọc lại [50 câu trượt](../rq1/results/v2-test/failures-aiteam.md) trước khi xem phân loại của AI. Lưu nhóm lỗi và lý do theo ID, rà kỹ 7 câu nghi ngờ nhãn, cập nhật bảng đếm. Nếu có hai người đọc độc lập, báo Cohen’s κ trước khi thống nhất. Giữ nguyên qrels gốc.
- [x] **P0 · [Mô tả lịch sử dùng test](../README.md).** Phân biệt V1 chọn trên test và V2 chọn trên dev sau khi đã xem cùng 788 câu. Sửa phát biểu “mở test một lần” trong báo cáo chung và nêu giới hạn khi diễn giải V2.
- [x] **P1 · [Kiểm tra theo cụm](../rq1/README.md#ci95-theo-cụm-điều-luật-hậu-kiểm-1712).** Từ ranking V2, báo Δ FE@5 và CI95 ghép cặp theo cụm câu chung điều luật cho các so sánh chính. Đối chiếu với [kết quả bỏ NĐ 100](../rq1/results/v2-test/nd100-sensitivity.md).

## [RQ2 · Embedding](../rq2/README.md) — Huy

- [ ] **P0 · Tách tác dụng của chưng cất.** Dùng [small_g.py](../rq2/small_g.py) chạy đối chứng FT không KD với `--cells b:5e-5 --skip-top 2`, seed 42/43/44. Giữ nguyên dữ liệu, cách chọn cửa sổ, negative của nhánh MNRL và luật chọn epoch như G(c). Báo Δ nDCG@10 của G(c) so với đối chứng theo seed và CI95 theo cụm. Trước khi có kết quả, chỉ quy mức tăng G(c) so với G(b) cho toàn bộ thay đổi cấu hình.
- [ ] **P0 · Sửa kết luận về AITeamVN.** Đặt kết quả cả test, CI theo cụm và kết quả bỏ NĐ 100 cạnh nhau. Nêu rõ hiệu ứng FT đổi dấu khi bỏ nhóm này.

## [RQ3 · Reranker](../rq3/README.md) — Nhân

- [x] **P0 · [Chốt phạm vi kết luận](../rq3/README.md).** Báo riêng so với BCE, không rerank và thầy MaxP. Với không rerank, Δ nDCG@10 bằng +0,0080 và CI95 theo cụm [−0,0324, +0,0559] chưa đủ để kết luận cải thiện.
- [x] **P1 · [So KD với BCE cùng LR và skip](../rq3/README.md#chấm-lại-maxp-trên-dev-ngày-17122026).** Dev MaxP đủ ba seed, Δ +0,0165, CI95 theo cụm [−0,0046, +0,0365]. Chưa đủ bằng chứng kết luận riêng loss tạo ra cải thiện.
- [x] **P2 · [Kiểm tra nhãn mềm](../rq3/README.md#thay-cách-sinh-nhãn-mềm-của-thầy).** Ba seed, Δ thầy MaxP so với 512 là −0,0039 toàn dev và +0,0037 trên 34 câu có điều dài. Cả hai CI95 đều chứa 0.

## [RQ4 · Kết hợp và chuyển miền](../rq4/README.md) — Quốc An

- [x] **P0 · [Kiểm định tương tác](../rq4/README.md#hậu-kiểm-theo-cụm-điều-luật-1712-sau-rà-soát-học-thuật).** I = +0,0023, CI95 theo cụm [−0,012; +0,024]; +0,014 không còn ý nghĩa theo cụm. Dùng ranking từng câu của [bảng 17/12](../rq4/results/rq4-fix-20261217.md). Với chỉ số thứ nhất là thay embedding và thứ hai là thay reranker, tính `I = Y11 − Y10 − Y01 + Y00` trên nDCG@10 từng câu, lấy trung bình ba seed rồi bootstrap ghép cặp theo cụm điều luật. Đối chiếu I ≈ +0,0023 từ bảng làm tròn. Báo CI95 cho I và ba so sánh chính, kiểm tra lại kết luận +0,014 theo cụm. Một hiệu ứng riêng âm vẫn tính được I.
- [x] **P0 · [Hoàn thiện bảng 2×2 cùng MaxP nếu mở lại](../rq4/README.md#hạn-chế).** Giữ đóng băng; đã ghi rõ bảng hiện tại khác ngân sách đọc và thiếu ô RQ2 + AITeamRR MaxP. Chạy ô còn thiếu RQ2 MaxP + AITeamRR MaxP trên Zalo cho ba seed, dùng đúng top-30 của RQ2. Báo đủ bốn ô, interaction và CI95. Nếu giữ đóng băng, ghi rõ bảng hiện tại còn khác ngân sách đọc.
- [x] **P0 · [Kiểm tra chuyển miền](../rq4/README.md#hậu-kiểm-theo-cụm-điều-luật-1712-sau-rà-soát-học-thuật).** Bỏ câu rò rỉ không đổi kết luận; 2023 nằm trọn trong 2025, ba năm chỉ 908 câu khác nhau. Từ ranking đã lưu, chấm lại từng bộ ALQAC sau khi bỏ câu có gold trùng Zalo train ở ngưỡng Jaccard ≥ 0,8. Dùng qrels multi-gold đã sửa cho ViRE. Báo số câu trước/sau, Δ nDCG@10 và CI95. Thống kê câu trùng giữa các năm trước khi tổng hợp.
- [ ] **P1 · Đo chi phí toàn pipeline nếu mở lại.** _Không mở lại; ghi ở [Hạn chế](../rq4/README.md#hạn-chế)._ So RQ2 + RQ3 với AITeam MaxP có và không có AITeamRR MaxP trên cùng máy, cùng truy vấn và batch. Báo p50/p95 từ mã hóa truy vấn đến top-5, VRAM đỉnh và dung lượng index.
- [ ] **P2 · Kiểm chứng độc lập.** _Ghi vào việc sau bảo vệ ở [Trạng thái](../rq4/README.md#trạng-thái)._ Nếu có tập mới chưa dùng để ra quyết định, khóa cấu hình và tiêu chí trước khi chấm. Ghi rõ phạm vi suy rộng đối với dữ liệu doanh nghiệp.
