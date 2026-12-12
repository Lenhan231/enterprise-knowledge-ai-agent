# RQ4: kết hợp embedding (RQ2) và reranker (RQ3), trên Zalo và Trung Lâm

Trạng thái: **kế hoạch, chưa chạy** (ghi 2026-12-12). Mọi quyết định dưới đây chốt trước khi xem bất kỳ số test nào của RQ4.

## Câu hỏi

1. Hai cải tiến (embedding fine-tune của RQ2, reranker fine-tune của RQ3) có **cộng dồn** được không, hay cái này làm cái kia hết việc?
2. Model train trên luật (Zalo) có **chuyển** được sang tài liệu doanh nghiệp (Trung Lâm) không, và fine-tune thêm trên Trung Lâm giúp bao nhiêu?

RQ2 và RQ3 đo riêng từng thành phần (mỗi lần thay một thứ). RQ4 gom toàn bộ phần kết hợp.

## Bảng chính: 2×2 trên mỗi bộ dữ liệu

| | reranker công khai | reranker RQ3 |
|---|---|---|
| **embedding công khai** | baseline RQ1 | RQ3 |
| **embedding RQ2** | RQ2 | **cả hai** |

Chạy bảng này 3 lần:

| Bộ | Model | Ghi chú |
|---|---|---|
| **Zalo** (test 788) | model RQ2/RQ3 như đã chốt | không train gì thêm |
| **Trung Lâm A** (399) | dùng nguyên model đã train trên Zalo | không train gì trên Trung Lâm; rẻ, sạch, **làm trước** |
| **Trung Lâm B** (399) | fine-tune tiếp trên Trung Lâm, 5 fold | làm sau A, nếu còn thời gian và GPU |

"Công khai" = các thành phần của baseline RQ1 (`DENSE`, `BASE` trong `rq1/config.py`, theo baseline chọn trên dev). Cấu trúc pipeline (có hay không BM25 + RRF k=60, top-30, rerank -> top 5) giống hệt baseline; chỉ thay embedding và/hoặc reranker. Reranker RQ3 dùng đúng cấu hình đã chốt ở RQ3 (gồm MaxP nếu RQ3 chốt MaxP).

## Phụ thuộc (đợi gì)

1. Baseline RQ1 chọn trên dev (kernel `letrongnhan/zalo-rq1-dev-selection`).
2. Model embedding RQ2 đã chốt (cấu hình + seed, chọn trên dev Zalo).
3. Model reranker RQ3 đã chốt (cấu hình + seed, chọn trên dev Zalo).
4. Thứ tự: Zalo 2×2 -> Trung Lâm A -> Trung Lâm B. Mọi lựa chọn (cấu hình, epoch, tổ hợp) làm trên **dev Zalo** hoặc dev **trong fold**; không bao giờ chọn trên test Zalo hay phần test của fold Trung Lâm.

## Dữ liệu

- **Zalo:** `split.py` (2.153 train / 240 dev), test 788 (`artifacts/trunglam/rq1/tools/zalo.py`). Đã kiểm: train/dev/test không chung điều đúng nào, kể cả qua bản trùng nội dung (kernel `letrongnhan/zalo-leak-audit`).
- **Trung Lâm:** dataset Kaggle `ltrngnhn/trunglam-rq1-eval-20261205` (bản 8, công khai): 619 đoạn, 399 câu, `qrels.tsv`, `evidence_bundles.jsonl`; đọc bằng `artifacts/trunglam/rq1/tools/data.py:load`. Mỗi đoạn có `metadata.source_page_id`. 0/619 đoạn dài hơn 512 token (trung vị 136), nên MaxP không đổi gì ở Trung Lâm.
- **`artifacts/trunglam/` đã đóng băng: không sửa file nào trong đó.** Code mới của RQ4 đặt trong thư mục này (`artifacts/zalo-legal/rq4/`).
- Dữ liệu chỉ để trên Kaggle, code chỉ để trên GitHub; không commit file chia fold hay dữ liệu.

## Trung Lâm B: chia 5 fold theo trang nguồn

- **Đơn vị chia = trang nguồn** (`source_page_id`), không phải câu hỏi: câu hỏi có điều đúng thuộc cùng trang (hoặc nối nhau qua đoạn đúng dùng chung) luôn ở cùng fold, để không học thuộc trang rồi chấm trên chính trang đó. Gộp như `split.py`: union-find trên câu hỏi dùng chung trang của đoạn đúng; nhóm xáo bằng seed 42; chia 5 fold cân số câu (gần 80 câu mỗi fold).
- Mỗi fold k: **test** = fold k; **train** = 4 fold còn lại, trong đó tách khoảng 10% (theo nhóm, seed 42) làm **dev** để dừng sớm và chọn epoch.
- Mỗi fold chạy lại cả chuỗi, xuất phát từ model đã train trên Zalo:
  1. fine-tune embedding (cách của RQ2) trên train của fold;
  2. tạo lại top-30 bằng embedding mới (cho ô "embedding RQ2") và bằng embedding công khai (cho ô "embedding công khai");
  3. train lại thầy nếu RQ3 dùng thầy fine-tune (nếu thầy là `aiteamrr` công khai thì chỉ tính lại điểm thầy), rồi chưng cất trò;
  4. chấm 4 ô trên test của fold.
- Ghép dự đoán của 5 fold thành đủ 399 câu, chấm một lần trên 399 (mỗi câu được chấm đúng một lần, bằng model chưa thấy nó).
- Siêu tham số giữ nguyên như RQ2/RQ3 đã chốt trên Zalo; không tune lại trên Trung Lâm (quá ít câu). Seed 42 cho mọi fold; nếu còn GPU thì thêm 43, 44.

## Metric và thống kê

- **Chính:** nDCG@10. **Phụ:** full_evidence@5 (để nối với RQ1 Trung Lâm: pipeline hiện tại đạt 343/399), hit@1, recall@30, ms/câu.
- Chấm bằng `eval/score.py` (Zalo: thêm `--collapse-duplicates` báo cả hai bản). Với Trung Lâm, dùng cùng hàm metric (`rq1/run.py: query_metrics`).
- So sánh định trước, mỗi bộ dữ liệu một họ, Holm trong họ:
  - "cả hai" vs baseline; "cả hai" vs RQ2 (reranker còn thêm được gì); "cả hai" vs RQ3 (embedding còn thêm được gì);
  - Trung Lâm: B vs A trên cùng ô "cả hai".
- nDCG@10: hiệu trung bình, CI95 bootstrap ghép cặp (2000 lần, seed 42), p hoán vị đổi dấu (10.000). hit@1 và full_evidence@5: McNemar chính xác.
- "Tương đương": dùng ngưỡng của RQ3 (TOST, Δ = 0,03 nDCG@10, CI90 trong ±0,03). Không đạt thì không viết "ngang".

## Hạn chế phải ghi khi báo cáo

- Nhãn Trung Lâm: đồng thuận với người gán thứ hai kappa 0,175 (thấp); train trên nhãn nhiễu làm kết quả B khó diễn giải (`artifacts/trunglam/rq1/DATA_METHOD.md`).
- 346/399 câu hỏi Trung Lâm do máy sinh (Codex); model có thể học phong cách câu hỏi thay vì nghiệp vụ.
- Mỗi fold chỉ khoảng 320 câu train (Zalo: 2.153); CI của B sẽ rộng.
- Chưa có văn bản cho phép phân phối lại dữ liệu Trung Lâm.
- Kết quả Zalo cắt 512 token; Trung Lâm không bị ảnh hưởng (0 đoạn quá 512).

## Việc cần làm

- [ ] Code chia fold Trung Lâm (`rq4/folds.py`): in số câu, số trang mỗi fold; kiểm 0 đoạn đúng dùng chung giữa các fold.
- [ ] Runner 2×2 dùng lại `rq3/pools.py`, `rq3/rerank.py`, `eval/score.py` (chỉ thêm chọn embedding).
- [ ] Zalo 2×2 trên test (sau khi RQ2, RQ3 chốt).
- [ ] Trung Lâm A.
- [ ] Trung Lâm B (5 fold).
- [ ] Bảng cuối + mục "Thay đổi sau khi chạy" (ghi mọi thay đổi so với README này, có ngày).
