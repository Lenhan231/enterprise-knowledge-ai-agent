# RQ3 · lịch sử quyết định (đã thay thế)

Các đoạn dưới đây chép nguyên từ README trước khi tổ chức lại (2026-12-13). Chúng **không** còn hiệu lực; giữ lại để thấy quyết định nào đổi, khi nào và vì sao. Quyết định đang có hiệu lực: [README.md](README.md).

## Kế hoạch cấu hình ban đầu (2026-12-11, trước khi RQ1 chọn lại baseline trên dev)

## Các cấu hình và ablation (định trước, 2026-12-11)

`BASE` = reranker công khai của baseline RQ1 (lớn, khoảng 568M); `mminilm` = reranker nhỏ (118M). Mọi cấu hình xếp lại **cùng** top-30 của baseline. Siêu tham số: xem mục Quy trình.

| # | Cấu hình | Trả lời câu hỏi |
|---|---|---|
| 1 | `BASE` công khai, không train | Mốc |
| 2 | `BASE` fine-tune, loss BCE | **A1**: fine-tune có hơn bản công khai không? (câu chính của RQ3) |
| 3 | `BASE` fine-tune, loss ListNet | **A2**: loss listwise có hơn BCE không? ([arXiv 2608.09650](https://arxiv.org/abs/2608.09650)) |
| 3b | `BASE` fine-tune, loss LambdaRank (`--loss lambda`) | **A2b**: loss tối ưu thẳng nDCG (metric chính) có hơn BCE và ListNet không? Phạt mỗi cặp (đúng, sai) theo mức hại nDCG khi đổi chỗ hai điều ở hạng hiện tại (Burges 2006) |
| 4 | `mminilm` công khai | Mốc cho model nhỏ |
| 5 | `mminilm` fine-tune, loss BCE | Model nhỏ tự học từ nhãn |
| 6 | `mminilm` chưng cất từ dòng 2 (`--loss distill --teacher <thư mục dòng 2>`) | **A3**: thầy lớn dạy trò nhỏ có hơn trò tự học (dòng 5) không, và trò nhỏ đuổi kịp thầy bao nhiêu với độ trễ thấp hơn bao nhiêu? ([arXiv 2507.08336](https://arxiv.org/abs/2507.08336)) |
| 7 | dòng 2 với `--skip-top` còn lại (0 hoặc 3) | **A4**: bỏ vài hạng đầu khi lấy âm (tránh dương chưa gán nhãn) có giúp không? |

Bảng 2×2 với embedding RQ2 (**A5**) chuyển sang RQ4 (`../rq4/README.md`, 2026-12-12). Dòng 2, 3, 5, 6 chạy 3 seed (42, 43, 44); báo trung bình và từng seed. So sánh (metric chính nDCG@10, xem dưới): 2 vs 1, 3 vs 2, 5 vs 4, 6 vs 5, 6 vs 2, 7 vs 2; Holm trong họ này. Kèm độ trễ ms/câu và bộ nhớ GPU của mỗi model, và kết quả theo nhóm trùng từ của RQ1.

Loss (`train.py --loss`): `bce` chấm từng cặp đúng/sai; `listnet` softmax trên nhóm (điều đúng + 7 âm) của một câu, đích là điều đúng; `distill` như listnet nhưng đích là softmax điểm của thầy trên cùng các cặp. Mọi loss dùng chung cách chia batch (một câu một nhóm).

## Baseline cũ (chọn trên test, thay ngày 2026-12-12)

**Baseline cũ (chọn trên test, thay bởi đoạn trên):** `hyb_aiteam+aiteamrr`, nên `DENSE = aiteam`, `BASE = aiteamrr` (AITeamVN/Vietnamese_Reranker, khoảng 568M). Trên test 788 câu: full_evidence@5 731/788 (0,928), nDCG@10 0,863, hit@1 0,758, recall@30 0,984, 1.191 ms/câu. mMiniLM công khai trên cùng hybrid: 616/788.

## Quy trình ban đầu

1. **So phương pháp, cấu hình mặc định** (lr 2e-5, batch 16, 7 âm, `--skip-top 0`, tối đa 3 epoch, dừng sớm `--patience 1`, seed 42): dòng 2, 3, 3b, 5, 6. Chọn loss tốt nhất cho model lớn (2 vs 3 vs 3b) theo nDCG@10 dev.
2. **Tune cho phương pháp thắng**: lr ∈ {1e-5, 2e-5, 3e-5} × `--skip-top` ∈ {0, 3} (dòng 7), seed 42; epoch do dừng sớm chọn.
3. **Khoá cấu hình**, ghi vào mục Dự đoán, commit; rồi chạy test một lần với seed 42, 43, 44.

**Bảng chính (bản cũ, thay bởi đoạn trên):** dòng 1, 2 (hoặc 3 nếu thắng), 4, 6, kèm ms/câu. **Phụ lục:** các loss thua của model lớn, 5, 7, và mọi điểm dev.

## Mục "Dự đoán" (để trống, không được điền)

README có mục "Dự đoán (ghi trước khi mở test)" nhưng không được điền. Bằng chứng thứ tự thay thế: bảng dev và lựa chọn LR/SKIP được commit ở 9cdd0a6 (2026-12-12 19:39 UTC), trước khi kernel test được đẩy; README tại commit đó đã ghi rằng trên dev trò + MaxP **chưa** đạt tương đương với `aiteamrr` 1024.
