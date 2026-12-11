# RQ2 · Fine-tune embedding trên Zalo Legal

**Câu hỏi.** Fine-tune một embedding model trên tập train Zalo có hơn dense và hybrid công khai tốt nhất của RQ1 không?

Thiết kế, siêu tham số và dự đoán dưới đây được ghi ngày 2026-12-11, **trước khi chạy** (người làm: Huy). Đổi gì sau khi đã thấy kết quả phải ghi lại ở mục "Thay đổi sau khi chạy".

## Dữ liệu

Chia chung của [`../split.py`](../split.py) (seed 42): **2.153 câu train, 240 câu dev**, dev không chung điều luật đúng nào với train. Kho đầy đủ 61.425 điều (tiêu đề ghép vào nội dung), dựng bằng [`../eval/dev_data.py`](../eval/dev_data.py).

- Train: chỉ dùng để đào negative và train.
- Dev: chỉ dùng để chọn checkpoint. Chấm bằng [`../eval/score.py`](../eval/score.py) trên **toàn bộ kho**.
- **Test 788 câu: không đụng tới** cho đến khi RQ1 có kết quả 33 cấu hình và cả nhóm đồng ý mở. Mở đúng một lần. `evaluate.py` từ chối mọi câu hỏi không thuộc dev trừ khi có cờ `--final-test`.

Điều luật đúng của dev và test có thể nằm trong kho khi đào negative cho câu train. Đó chỉ là văn bản của kho, không có nhãn của câu dev/test nào, nên không rò rỉ.

## Model nền (cùng revision với [`../rq1/config.py`](../rq1/config.py))

| Mã | Model | Revision | Đầu vào |
|---|---|---|---|
| `bgem3` | BAAI/bge-m3 (chỉ dense) | 5617a9f6 | thô |
| `aiteam` | AITeamVN/Vietnamese_Embedding | dea33aa1 | thô |
| `e5base` | intfloat/multilingual-e5-base | d1287505 | tiền tố `query: ` / `passage: ` |

Không dùng bkai (đã train trên tập Zalo, xem [`../README.md`](../README.md)).

## Phương pháp (cố định trước khi chạy)

**Đào hard negative** ([`mine.py`](mine.py)), cho mỗi câu train, trên toàn bộ 61.425 điều:
1. Hai danh sách ứng viên: top 50 của BM25 (đúng hàm `bm25_rank` của RQ1, chỉ lấy điều có điểm > 0) và top 50 của chính model nền (cosine).
2. Bỏ mọi điều có nhãn đúng của câu đó.
3. **Luật chống negative sai:** bỏ ứng viên nếu cosine (model nền) với câu hỏi > 0,95 × cosine nhỏ nhất giữa câu hỏi và các điều đúng của nó (kiểu TopK-PercPos của NV-Retriever). Áp cùng luật cho ứng viên BM25.
4. Lấy **4 negative**, xen kẽ dense rồi BM25 theo thứ hạng (dense 1, BM25 1, dense 2, ...), bỏ trùng. Nếu còn thiếu thì bù bằng điều ngẫu nhiên không có nhãn đúng (seed 42), và đếm số lần bù.
5. Một dòng train cho mỗi cặp (câu hỏi, điều đúng); câu có hai điều đúng thành hai dòng cùng negative.

**Train** ([`train.py`](train.py)): sentence-transformers, `CachedMultipleNegativesRankingLoss` (bằng MNRL về toán, chỉ chia nhỏ batch để vừa bộ nhớ T4), negative trong batch + 4 hard negative mỗi dòng. Batch sampler `NO_DUPLICATES` để một điều không xuất hiện hai lần trong cùng batch (tránh negative trong batch là điều đúng của câu khác).

| Siêu tham số | Giá trị |
|---|---|
| Số epoch | 3, lưu checkpoint cuối mỗi epoch |
| Batch | 32 dòng (mỗi dòng 1 câu hỏi + 1 điều đúng + 4 hard negative) |
| Learning rate | 1e-5 cho `bgem3`, `aiteam`; 2e-5 cho `e5base` |
| Lịch LR | warmup tuyến tính 10% số bước, rồi giảm tuyến tính (mặc định của Trainer) |
| Optimizer | AdamW, weight decay 0,01 |
| Scale (1/nhiệt độ) | 20 |
| Độ dài tối đa | 512 token cho cả câu hỏi và điều luật |
| Mini-batch của Cached MNRL | 4 (`bgem3`, `aiteam`), 8 (`e5base`); không đổi kết quả, chỉ đổi bộ nhớ |
| Độ chính xác | FP16 (AMP) khi train; mã hoá FP16 như RQ1 |
| Seed | 42 |

**Chọn checkpoint:** chỉ trên dev, chỉ số **full_evidence@5 của dense đứng riêng**, chấm bằng `score.py` với toàn bộ kho. Hoà thì lấy epoch sớm hơn. Không chỉnh siêu tham số theo dev; nếu sau này buộc phải chỉnh thì ghi ở mục cuối.

**Hybrid:** BM25 + dense gộp bằng RRF (k = 60), đúng hàm `fusion.rrf_rank` của RQ1 (BM25 điểm > 0, dense toàn bộ xếp hạng). Gọi `hyb_<mã>` (model nền) và `hyb_<mã>_ft` (model đã fine-tune).

**Cấu hình FT tốt nhất** (cho so sánh 3 và 4 bên dưới): trong 6 cấu hình `<mã>_ft` và `hyb_<mã>_ft`, cái có full_evidence@5 trên dev cao nhất; hoà thì chọn cái nhanh hơn (dense trước hybrid, `e5base` trước model lớn). Chọn xong mới mở test.

## Chỉ số

Như RQ1: full_evidence@5 (chính), hit@1, recall@5, MRR@10, nDCG@10, recall@30, recall@100; CI 95% bootstrap 2.000 mẫu, seed 42 (`score.py`).

## So sánh trên test (định trước, McNemar chính xác hai phía trên full_evidence@5, Holm trên cả 8 phép)

1. `<mã>_ft` so với `<mã>` (dense đứng riêng), cho 3 model;
2. `hyb_<mã>_ft` so với `hyb_<mã>`, cho 3 model;
3. cấu hình FT tốt nhất so với dense/hybrid không rerank tốt nhất của RQ1 (bỏ bkai) — đây là câu trả lời chính của RQ2;
4. cấu hình FT tốt nhất so với baseline tốt nhất RQ1 đã chọn (có thể có reranker), để tham khảo.

Bản chạy model nền trên test được chạy lại bằng cùng code này; số phải khớp RQ1 (nếu lệch thì ghi lại).

## Dự đoán (ghi trước khi chạy)

- P1. Fine-tune làm dense đứng riêng tăng có ý nghĩa với cả 3 model (p Holm < 0,05), mức tăng full_evidence@5 ≥ 5 điểm phần trăm với `bgem3` và `e5base`.
- P2. `aiteam` tăng ít nhất trong 3 model (đã train thêm trên văn bản pháp luật tiếng Việt), dưới 4 điểm.
- P3. `e5base` tăng nhiều nhất (xuất phát thấp nhất).
- P4. Với hybrid, mức tăng nhỏ hơn dense đứng riêng (BM25 đã lấp phần trùng từ); `hyb_<mã>_ft` − `hyb_<mã>` dưới 4 điểm, có thể không có ý nghĩa.
- P5. Cấu hình FT tốt nhất là một hybrid của model lớn (`hyb_bgem3_ft` hoặc `hyb_aiteam_ft`), và hơn dense/hybrid không rerank tốt nhất của RQ1 có ý nghĩa (so sánh 3).
- P6. So với baseline có reranker của RQ1 (so sánh 4) thì không khác biệt có ý nghĩa.
- P7. Checkpoint được chọn trên dev là epoch 2 hoặc 3.
- P8. Chi phí trên T4: train mỗi model lớn dưới 1 giờ; bộ nhớ GPU đỉnh khi train dưới 15 GB nhờ Cached MNRL.

## Chi phí ghi lại

Thời gian đào negative, thời gian train, thời gian mã hoá kho (mỗi checkpoint), ms mỗi câu khi tìm, bộ nhớ GPU đỉnh khi train và khi mã hoá. Có trong `train_stats.json`, `mine_stats.json`, `dev_metrics.json`.

## File

| File | Việc |
|---|---|
| [`common.py`](common.py) | Siêu tham số, nối vào code RQ1 (BM25, RRF, `load`), mã hoá, cache |
| [`mine.py`](mine.py) | Đào hard negative → `negatives.jsonl` (chỉ ID) |
| [`train.py`](train.py) | Fine-tune, lưu checkpoint mỗi epoch |
| [`evaluate.py`](evaluate.py) | Dense và hybrid trên dev cho model nền và từng checkpoint, chấm bằng `score.py`, chọn checkpoint |
| [`pipeline.py`](pipeline.py) | Chạy cả chuỗi cho một hay nhiều model (dựng dữ liệu → đào → train → chấm dev → lưu model FP16) |
| [`test_rq2.py`](test_rq2.py) | Kiểm tra nhỏ trên dữ liệu giả, chạy được trên CPU |
| [`kaggle/`](kaggle/) | Hai kernel T4: A = `bgem3`, B = `aiteam` + `e5base` |

## Chạy

```bash
# kiểm tra nhỏ (CPU)
uv run --project artifacts/trunglam/rq1 --locked --python 3.11 --with huggingface_hub --with datasets --with accelerate \
    python -m unittest artifacts/zalo-legal/rq2/test_rq2.py
# cả chuỗi trên GPU (Kaggle T4), chỉ train + dev
python artifacts/zalo-legal/rq2/pipeline.py --models bgem3 --work /tmp/rq2 --out /kaggle/working/rq2 --device cuda
```

Kaggle: xem [`kaggle/README.md`](kaggle/README.md).

## Thay đổi sau khi chạy

(chưa có)
