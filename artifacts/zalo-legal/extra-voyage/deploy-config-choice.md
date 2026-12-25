# Chọn cấu hình triển khai: so sánh và lý do (21/12/2026)

> **Ghi chú 25/12/2026.** Tài liệu này viết cho trường hợp **có GPU** và dựa trên điểm Zalo. Server của nhóm chỉ có CPU: cấu hình cho server được chọn ở [RQ5](../rq5/README.md#sửa-luật-chọn-cấu-hình-25122026), là cặp nhỏ ④. Mã ở các tài liệu khác: ① = B, ② = C, ③ = F, ④ = D, ⑤ = G ([bảng mã](../README.md#từ-và-ký-hiệu-dùng-chung)).

Tài liệu tổng hợp, không có số mới. Nguồn số: [results/latency-20261221.md](results/latency-20261221.md) (độ trễ GPU/CPU, chỉ mục, VRAM; Zalo và 6 bộ RQ4), [../rq4/results/rq4-fix-20261217.md](../rq4/results/rq4-fix-20261217.md) (nDCG@10 đã freeze, multi-gold cho ALQAC ViRE/CSConDa/EduCoQA, RQ2/RQ3 trung bình 3 seed), [results/nd100-split-20261221.md](results/nd100-split-20261221.md) (tách Nghị định 100). Độ trễ đo trên Tesla T4 FP16 và CPU Kaggle 4 thread, từng câu một, chỉ phần truy xuất (encode câu hỏi → top-30 → rerank → top-5); không gồm sinh câu trả lời, tải model, mạng.

## Các cấu hình

| | Embedding (truy xuất) | Reranker | Ghi chú |
|---|---|---|---|
| ① | AITeamVN, MaxP (568M) | AITeamVN reranker, MaxP (568M) | cấu hình đã chọn, Zalo 0,887 |
| ② | AITeamVN, MaxP | RQ3, reranker nhỏ, MaxP (118M) | sửa 25/12: trước ghi 25M, đó là bản cắt từ vựng, không phải bản đã đo ở đây |
| ③ | AITeamVN, MaxP | không | |
| ④ | RQ2, e5-small chưng cất (118M), MaxP | RQ3, reranker nhỏ, MaxP | cặp nhỏ gọn của đề tài |
| ⑤ | RQ2, e5-small chưng cất, MaxP | không | |

MaxP: cắt văn bản thành cửa sổ 512 token, bước 256, điểm của điều = điểm cửa sổ cao nhất.

## 1. Chất lượng (nDCG@10)

| | Zalo (788) | ALQAC ViRE | ALQAC 2023 | ALQAC 2025 | CSConDa | EduCoQA | ViHealthQA | Trung bình 6 bộ RQ4* |
|---|---|---|---|---|---|---|---|---|
| ① | **0,887** | 0,974 | 0,940 | **0,934** | **0,352** | 0,344 | 0,510 | 0,676 |
| ② | 0,857 | 0,976 | **0,948** | 0,927 | 0,338 | 0,390 | 0,510 | **0,682** |
| ③ | 0,854 | 0,959 | 0,920 | 0,900 | 0,280 | 0,329 | **0,513** | 0,650 |
| ④ | 0,854 | **0,978** | 0,944 | 0,925 | 0,291 | **0,395** | 0,499 | 0,672 |
| ⑤ | 0,787 | 0,953 | 0,877 | 0,858 | 0,221 | 0,379 | 0,476 | 0,627 |

\* Chỉ để tham khảo: các bộ khác miền, ALQAC tính ba lần, chênh lệch 0,02–0,03 giữa các bộ RQ4 chưa kiểm định theo cụm (CI trong rq4-fix là theo câu, chỉ gợi ý).

Zalo tách theo Nghị định 100/2019: ① 0,854 (ND100, 206 câu) / 0,899 (582 câu còn lại); ④ 0,783 / 0,879; ③ 0,805 / 0,871. ① đứng đầu ở cả hai nhóm.

## 2. Chi phí

| | GPU Zalo median (p95) | GPU 6 bộ RQ4, median | CPU Zalo median (10 câu) | VRAM đỉnh khi truy vấn | Chỉ mục Zalo / encode kho (T4) |
|---|---|---|---|---|---|
| ① | 1,66 s (4,69 s) | 0,40–0,90 s | 138 s | 3,8 GB | 170 MB / 23 phút |
| ② | 351 ms (823 ms) | 109–200 ms | 13,7 s | 2,7 GB | 170 MB / 23 phút |
| ③ | 46 ms (50 ms) | 41 ms | 0,37 s | 4,0 GB | 170 MB / 23 phút |
| ④ | 324 ms (1,34 s) | 87–175 ms | 14,9 s | 1,3 GB | 64 MB / 3 phút |
| ⑤ | 24 ms (26 ms) | 22 ms | 0,04 s | 2,4 GB | 64 MB / 3 phút |

VRAM của ③ ⑤ cao vì toàn bộ chỉ mục nằm trên GPU khi tìm; với vector database con số sẽ khác. Trên Zalo (T4), rerank chiếm 85–97% thời gian của ①, ② và ④, và tăng theo độ dài văn bản (Zalo khoảng 90 cặp/câu, các bộ RQ4 30–43).

## 3. Ưu, nhược

| | Ưu | Nhược |
|---|---|---|
| ① | Chất lượng cao nhất trên Zalo (+0,030 so với ②, +0,033 so với ③) và CSConDa, ALQAC 2025; đứng đầu cả nhóm ND100 lẫn nhóm còn lại | Chậm nhất (p95 gần 5 s trên Zalo); cần GPU; CPU không dùng được (138 s) |
| ② | Trung bình 6 bộ RQ4 cao nhất; nhanh hơn ① 3,7–4,9 lần | Trên Zalo chỉ ngang ③ (0,857 so với 0,854), tức RQ3 gần như không thêm gì trên miền chính |
| ③ | Rất nhanh (46 ms), đơn giản, không cần reranker; tốt nhất ở ViHealthQA | Kém cấu hình có rerank ở CSConDa, EduCoQA, ALQAC |
| ④ | Nhẹ nhất khi có rerank (1,3 GB VRAM, chỉ mục nhỏ 2,7 lần, encode kho nhanh 8 lần); ngoài Zalo gần ② | Trên Zalo bằng ③ nhưng chậm hơn 7 lần; yếu ở CSConDa (recall@30 của RQ2 thấp) |
| ⑤ | Nhanh nhất, chạy tốt trên CPU (40 ms) | Chất lượng thấp nhất (Zalo kém ③ 0,067) |

## 4. Vì sao đề tài chọn ①

Đề tài hướng tới trợ lý tra cứu pháp luật cho công ty luật / phòng pháp chế, có GPU. Trong bối cảnh đó:

1. **Chất lượng trên miền chính là tiêu chí đầu.** Zalo Legal là bộ chọn và chốt; ① cao nhất (0,887 so với 0,857 của cấu hình tốt thứ hai). Lợi thế không chỉ đến từ nhóm Nghị định 100: ở 582 câu còn lại ① vẫn cao nhất (0,899).
2. **Mỗi thành phần có bằng chứng dev riêng.** MaxP cho embedding +0,051 (RQ2 dev), MaxP cho reranker +0,038 (RQ3 dev).
3. **Ngoài Zalo ① không thua xa.** Trung bình 6 bộ 0,676, chỉ kém ② 0,006; ① tốt nhất ở ALQAC 2025 và CSConDa.
4. **Độ trễ chấp nhận được cho tra cứu không đồng thời:** 1,7 s median trên T4 (0,4–0,9 s ở các bộ có văn bản ngắn), nhỏ so với thời gian sinh câu trả lời của LLM.

Giới hạn của lựa chọn này (phải ghi trong report):
- Tổ hợp ① được chọn **sau khi đã xem test** Zalo; từng thành phần có bằng chứng dev nhưng tổ hợp chỉ đo trên test, nên không trình bày như kết quả khoá trước.
- Ô RQ2 + aiteamrr MaxP chưa có số chất lượng, nên chưa so được ở cùng ngân sách đọc. _Ghi chú 25/12: đã đo trên Zalo, nDCG@10 0,885, chưa thấy khác B ([kết quả](results/rq2-aiteamrr-maxp-20261225.md))._
- p95 đo trên 100 câu dev (CPU 10 câu); test có nhiều câu ND100 dài hơn nên p95 thật có thể cao hơn.

## 5. Khuyến nghị theo kịch bản

| Kịch bản | Chọn | Lý do |
|---|---|---|
| Có GPU, ưu tiên độ chính xác tra cứu luật | ① | Cao nhất trên Zalo, ổn ngoài miền |
| Có GPU, cần phản hồi nhanh hoặc nhiều miền | ② | Trung bình ngoài miền cao nhất, 0,1–0,35 s |
| Có GPU, muốn đơn giản nhất | ③ | 46 ms, Zalo 0,854, không cần reranker |
| Chỉ có CPU | ③ (0,37 s) hoặc ⑤ (0,04 s) | Mọi cấu hình có rerank mất từ 14 s trở lên |
| Re-index thường xuyên, phần cứng nhỏ | ④ (GPU) hoặc ⑤ (CPU) | Encode kho nhanh 8 lần, chỉ mục nhỏ 2,7 lần |

## Chưa đo

_Cập nhật 25/12: độ trễ API Voyage (22/12) và độ trễ trên LegalBench (23/12) đã đo, xem [latency-20261221.md](results/latency-20261221.md). Độ trễ trên CPU của server đã đo ở [RQ5](../rq5/README.md#tốc-độ-trên-vps)._

Độ trễ CPU trên các bộ RQ4; thời gian sinh câu trả lời bằng LLM; nhiều người dùng đồng thời; tìm trong vector database thật thay cho tích vô hướng trên GPU.
