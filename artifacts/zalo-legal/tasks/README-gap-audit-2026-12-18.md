# Rà lỗ hổng học thuật RQ1–RQ4 trước khi viết report (18/12/2026)

Đối chiếu nhánh `dataset/trunglam-eval`, commit `9bf7148` ("final freeze 18/12"), thư mục `artifacts/zalo-legal/`. Chỉ đọc README, phiếu đọc tay, script thống kê và bảng kết quả; không chạy lại gì, không sửa repo.

**Kết luận: không còn lỗ hổng P0. Nhóm có thể bắt đầu viết report.** Các mục dưới đây đều là sửa chữ hoặc ghi hạn chế, làm được ngay trong lúc viết, không cần GPU và không đổi số nào đã đóng băng.

Mức độ:
- **P1**: phải viết đúng trong report (hội đồng dễ bắt lỗi nếu chép nguyên câu trong README).
- **P2**: lỗi chữ hoặc chỗ cũ trong README, hoặc hạn chế cần nêu một câu.

Đường dẫn tính từ `artifacts/zalo-legal/`, số dòng theo commit `9bf7148`.

---

## RQ1 · Truy hồi công khai

| # | Mức | Chỗ | Vấn đề | Cách sửa trong report |
|---|---|---|---|---|
| 1.1 | P1 | `rq1/results/v2-test/human-read/README.md` dòng 3; `rq1/README.md` dòng 281 | 12 câu hai người đọc lệch nhau được **Claude đề xuất nhóm**, chủ đề tài duyệt. Phân bố "sau thống nhất" (A 16, K 8, D 7, B 6, C 9, M 3, E 1) vì vậy có phần do AI quyết, trái tinh thần góp ý 2/12 ("không dùng AI thay người") và trái chính mục P0 ("không dựa vào phân loại của Claude"). | Trong report, dùng số **của hai người** làm số chính: đồng ý 38/50, κ = 0,698, A 15 (cả hai) đến 21 (ít nhất một người). Nếu dùng cột `nhom_thong_nhat` thì ghi rõ "12 câu lệch do AI đề xuất, trưởng nhóm duyệt". Cách tốt hơn, khoảng 15 phút: Nhân và Huy ngồi xem 12 câu (stt 7, 12, 18, 19, 21, 26, 29, 39, 40, 43, 45, 50) và tự chốt; khi đó mới gọi là "thống nhất". |
| 1.2 | P2 | `rq1/README.md` dòng 296 | Ghi "9/12 câu lệch có một người chọn B". Đếm lại từ `phieu-doc.csv`: **7/12** (stt 7, 12, 26, 29, 39, 43, 50). Ngay câu sau README liệt kê 3 + 3 + 1 = 7. | Viết 7/12. |
| 1.3 | P2 | `phieu-doc.csv`; `rq1/README.md` dòng 281 | Mỗi người chỉ ghi lý do cho 7/50 câu; câu nhóm A không ghi vị trí đoạn trả lời (phiếu yêu cầu). README đã nói "sau token 512" vẫn là suy luận. | Giữ câu "suy luận, chưa đo từng câu"; nêu trong hạn chế là phiếu thiếu lý do cho 43/50 câu. |
| 1.4 | P2 | `rq1/README.md` dòng 281 | "Không ai đánh dấu nhãn gốc sai" nhưng 7–9 câu được xếp C "nhãn đáng ngờ". Hai ý không mâu thuẫn, nhưng đọc dễ hiểu nhầm. | Viết: "7 câu cả hai cùng thấy nhãn đáng ngờ (có điều khác trả lời được), nhưng không ai khẳng định nhãn gốc sai; qrels giữ nguyên". |
| 1.5 | P2 | `rq1/README.md` dòng 279 | Ghi chú cũ "bảng ngay dưới vẫn là phân loại của AI", trong khi bảng ngay dưới đã là bảng của hai người. | Bỏ qua khi chép sang report. |
| 1.6 | P2 | `rq1/README.md` dòng 52 (câu con 1d); `rq1/results/v2-test/metrics.json` | Thiết kế 1d hứa báo "bộ nhớ GPU đỉnh của mỗi model", nhưng README không có bảng này. `peak_gpu_mb` có trong `metrics.json` (ví dụ `aiteam` 2.687 MB, `mminilm` 665 MB, các dòng BM25/hybrid để null). | Nếu báo cáo có bảng chi phí RQ1, lấy số từ `metrics.json`; nếu không thì ghi là không báo. |

Đã kiểm và ổn: lịch sử dùng test (V1 chọn trên test, V2 chọn trên dev sau khi đã thấy test) ghi trung thực; CI theo cụm và độ nhạy NĐ 100 có đủ; κ tính lại khớp 0,698.

## RQ2 · Fine-tune embedding

| # | Mức | Chỗ | Vấn đề | Cách sửa trong report |
|---|---|---|---|---|
| 2.1 | P1 | `rq2/README.md` mục "Kết luận RQ2 (test)" và "Độ vững" | Họ 1 ("FT làm AITeamVN kém đi") **không vững**: CI theo cụm chứa 0 ở cả 442 và 281 cụm, đổi dấu khi bỏ NĐ 100. | Không viết "fine-tune làm kém đi". Viết: "trên toàn test thấp hơn 0,02–0,03, nhưng gần như toàn bộ đến từ 206 câu NĐ 100; tính theo cụm thì chưa kết luận được". |
| 2.2 | P1 | `rq2/README.md`, bảng "Độ vững", dòng họ 5 | Họ 5 (G (c) kém AITeamVN 512): CI chứa 0 khi gom 442 cụm, không chứa 0 khi gom 281 cụm. README đã báo cả hai. | Báo cả hai cách gom, như README. Không chọn cách gom nào có lợi hơn. |
| 2.3 | P2 | `rq2/README.md` dòng 8, dòng 613 | Test được mở ở cấp nhóm trước khi khoá cấu hình RQ2 (đếm câu NĐ 100), và G được chấm test ba lần (khoá, phân tích thêm 16/12, đối chứng 17/12). README đã ghi. | Đưa vào mục "Lịch sử dùng test" chung của report; gọi H1, H2, H3 là "phân tích bổ sung sau đánh giá chính". |
| 2.4 | P2 | `rq2/README.md` dòng 441 | Câu cũ "Phần Kaggle… đang xếp hàng lúc 04:35; sẽ ghi khi có. Kernel `zalo-rq2-latency` báo ERROR (chưa xem log)" đã lỗi thời; mục ngay sau đã có kết quả và nguyên nhân lỗi. | Bỏ khi chép. |
| 2.5 | P2 | PR 95 (commit `3d96166`) | Số G + BM25 có trọng số đã chấm lại (+0,014 đến +0,018 so với G dense, vẫn kém AITeamVN 512 khoảng 0,03). Đã đối chiếu `results/posthoc-g/hybrid/robust/robust_test.md`: khớp README. | Lấy số H1 từ README RQ2 bản mới nhất, đừng lấy từ slide hay báo cáo cũ. |

Đã kiểm và ổn: `results/test-merged/test_report.md` khớp bảng test trong README; đối chứng chưng cất cùng cấu hình (`b_m`) tách được phần của loss (+0,032 đến +0,045) và đứng vững theo cụm.

## RQ3 · Reranker

| # | Mức | Chỗ | Vấn đề | Cách sửa trong report |
|---|---|---|---|---|
| 3.1 | P1 | `rq3/README.md` dòng 102 | RQ3 **không có dự đoán ghi trước** (mục Dự đoán bỏ trống); chỉ có commit `9cdd0a6` chứng minh cấu hình chốt trước test. RQ1, RQ2, RQ4 đều có dự đoán. | Nêu thẳng trong hạn chế. Không viết thêm dự đoán sau khi đã có số. |
| 3.2 | P1 | `rq3/README.md` dòng 11 (câu 2a), mục 9.2 | Câu 2a "chưng cất hơn BCE" là **so cấu hình** (KD đã dò lưới, BCE mặc định). Khi khớp LR và skip, trên dev KD − BCE = +0,0165, CI95 theo cụm [−0,0046; +0,0365], chứa 0. | Viết "cấu hình chưng cất đã chọn hơn cấu hình BCE tốt nhất", không viết "loss chưng cất tốt hơn BCE". |
| 3.3 | P2 | `rq3/README.md` dòng 3 và 112 | Còn chữ "đánh giá cuối các reranker trên test một lần". Ở RQ4 cụm này đã bị bỏ sau audit lần hai, vì test Zalo đã được RQ1 xem trước; mục 9.3 cũng chấm thêm reranker trên test sau khi đóng băng. | Dùng cùng công thức với RQ4: "khoá cấu hình trước đánh giá chính; 9.1–9.3 là phân tích bổ sung sau đánh giá". |
| 3.4 | P2 | `rq3/README.md` dòng 119 | Biên TOST ±0,03 do nhóm tự đặt, dựa trên số dev của pool cũ. README đã ghi. | Một câu trong hạn chế. |

Đã kiểm và ổn: bảng chính khớp `results/test-20261213.md`; CI theo cụm có; kết luận "trò MaxP so với không rerank chưa đủ bằng chứng" (+0,008 [−0,032; +0,056]) ghi đúng.

## RQ4 · Kết hợp và chuyển miền

| # | Mức | Chỗ | Vấn đề | Cách sửa trong report |
|---|---|---|---|---|
| 4.1 | P1 | `rq4/README.md` dòng 271 (Kết luận 3); deck và luồng xử lý đang ghi cấu hình hệ thống = `aiteam` MaxP + `aiteamrr` MaxP | Cấu hình 0,887 được chọn **sau khi xem test**: nó là ô tốt nhất trong đối chứng MaxP làm ngày 17/12 trên test. Mỗi thành phần có bằng chứng dev riêng (MaxP embedding +0,051 dev ở RQ2 F; `aiteamrr` MaxP +0,038 dev ở RQ3), nhưng tổ hợp chưa được kiểm trên dev. | Viết: "cấu hình đề xuất cho hệ thống, chọn sau đánh giá; từng thành phần có bằng chứng trên dev, tổ hợp chỉ đo trên test". Không trình bày 0,887 như một kết quả đã khoá trước. |
| 4.2 | P1 | `rq4/README.md` dòng 270 (Kết luận 2), dòng 287 (Hạn chế) | Kết luận 2 ghi "(chưa đo độ trễ)", Hạn chế ghi "RQ3 nhỏ hơn `aiteamrr` nhưng chưa có số đo trên cùng máy". Nhưng RQ3 **đã đo** cả hai trên cùng kernel T4: trò MaxP 225 ms/câu so với `aiteamrr` MaxP 1.258 ms/câu (bước rerank). Hai README mâu thuẫn nhau. | Viết: "chưa đo độ trễ **toàn pipeline**; riêng bước rerank, RQ3 đã đo trên T4: 225 so với 1.258 ms/câu". |
| 4.3 | P1 | `rq4/scripts/rq4_fix.py` dòng 177–186; `rq4/README.md` dòng 229 | Phép so chuyển miền ("mức tăng trên bộ − mức tăng trên Zalo") bootstrap Zalo **theo câu**, không theo cụm, và không hiệu chỉnh đa so sánh (3 mức tăng × 7 bộ). Trên Zalo, CI theo cụm rộng hơn hẳn (chính +0,014 đã mất ý nghĩa khi gom cụm). Các chênh nhỏ như RQ3 "lớn hơn Zalo" ở ALQAC 2025 (+0,021) và ViHealthQA (+0,028) có thể không còn ý nghĩa nếu tính theo cụm. | Trong report chỉ nêu chắc các chênh lớn (CSConDa −0,063, EduCoQA +0,055/+0,071/+0,093). Các chênh khoảng 0,02–0,03 thì ghi "gợi ý, CI tính theo câu, chưa hiệu chỉnh". Không chạy lại (đang đóng băng). |
| 4.4 | P1 | `rq4/README.md` dòng 16–18; chủ đề luận văn (trợ lý tra cứu pháp lý cho công ty luật) | RQ4 tự ghi: không bộ nào là tài liệu nội bộ của doanh nghiệp luật, nên "kết quả không nói được gì về tài liệu nội bộ". | Mở đầu và kết luận luận văn không được suy rộng sang tài liệu nội bộ của công ty luật. Gọi đúng tên: "văn bản luật khác nguồn (ALQAC) và ba miền ngoài luật". |
| 4.5 | P1 | `rq4/README.md` tiêu đề, Kết luận 2–4 | Tiêu đề RQ4 hỏi về "pipeline nhỏ sau chưng cất", nhưng hệ thống đề xuất lại dùng model lớn công khai (4.1); pipeline nhỏ là phương án nhanh. | Report cần một câu nối: "pipeline nhỏ giữ được chất lượng ở X, Y; hệ thống chính dùng model lớn vì Z; RQ3 25M là phương án nhỏ, nhanh". |
| 4.6 | P2 | `rq4/README.md` dòng 269 (Kết luận 1) | "Reranker quyết định nhiều hơn embedding" là câu tổng quát, trong khi ở CSConDa khoảng cách RQ2 với `aiteam` vẫn còn sau rerank (0,306 so với 0,352). | Giới hạn: "ở Zalo và ALQAC". |
| 4.7 | P2 | `rq4/README.md` dòng 273 (Kết luận 5), mục "So với dự đoán" D2 | Kết luận 5 liệt kê mức tăng so với e5-small gốc nhưng bỏ sót EduCoQA (+0,010 đến +0,018). D2 ghi "trừ EduCoQA", trong khi phép so chuyển miền còn thấy ViRE khác Zalo (+0,042). | Liệt kê đủ cả bảy bộ. |
| 4.8 | P2 | `rq4/README.md` dòng 16, dòng 39 | Bảng kế hoạch còn dòng "Doanh nghiệp luật (test của bộ mới)" và câu hỏi 2 bản cũ; bản đọc lại nằm ngay dưới. | Trong report chỉ dùng câu hỏi 2 bản sau 14/12. |
| 4.9 | P2 | `rq4/README.md`, Hạn chế | So "mức tăng" giữa các bộ có mức trần rất khác nhau (ALQAC khoảng 0,9; CSConDa khoảng 0,3), nên cùng một chênh tuyệt đối không mang cùng ý nghĩa. README mới nêu trần cho ViRE. | Thêm một câu hạn chế về hiệu ứng trần khi so mức tăng giữa các miền. |
| 4.10 | P2 | `tasks/README.md` dòng 27 | Mục P0 "2×2 cùng MaxP" đã đánh dấu xong, nhưng thực chất chưa chạy ô RQ2 + `aiteamrr` MaxP; chỉ mới ghi là hạn chế. | Trong report ghi là hạn chế. Đừng tả bảng 2×2 là "đủ". |

Đã kiểm và ổn: các câu "chưa thấy bằng chứng tương tác", D1 phân rã 2×2, ALQAC đếm là một bằng chứng, rò rỉ ghi là cận dưới, MaxP ghi là yếu tố gây nhiễu, đều đúng sau audit lần hai.

---

## Chung cho cả bốn RQ (đưa vào chương phương pháp)

- **Lịch sử dùng test** (P1): viết một đoạn chung. Test Zalo 788 câu được RQ1 xem trước (V1 chọn trên test), rồi RQ2, RQ3, RQ4 chấm lại nhiều lần. Phân biệt "đánh giá chính, khoá cấu hình trước" với "phân tích bổ sung sau đánh giá". Không dùng cụm "mở test một lần" ở bất kỳ RQ nào.
- **CI theo câu và CI theo cụm** (P1): mọi kết luận "có ý nghĩa" trên Zalo nên kèm CI theo cụm. Những kết luận chỉ đúng theo câu: RQ2 họ 1; RQ2 họ 5 với 442 cụm; RQ4 +0,014; RQ1 reranker trên FE@5.
- **NĐ 100/2019 chiếm 26,1% test** (P1): nêu ở phần dữ liệu, vì nó đổi chiều vài kết luận (RQ2 họ 1, mức lợi của đọc dài).
