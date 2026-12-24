# RQ2 · Fine-tune embedding trên Zalo Legal

> Trong báo cáo, thư mục này là phần embedding nhỏ (encoder) của **RQ1** (mục IV.3.2 và VI.2), không phải RQ2 của báo cáo ([bảng đối chiếu](../README.md#đối-chiếu-với-báo-cáo)).

**Câu hỏi.** Fine-tune một embedding model trên tập train Zalo có hơn dense và hybrid công khai tốt nhất của RQ1 không?

**Trả lời ngắn** (thêm 25/12/2026, nDCG@10 trên 788 câu test, chi tiết ở [kết luận chung](#kết-quả-test--phần-kaggle-họ-14-f-kernel-zalo-rq2-test-v2-t4-xong-2026-12-14-1410-và-kết-luận-chung)): không.
- Fine-tune AITeamVN, embedding mạnh nhất của RQ1, cho 0,800–0,809 so với 0,832 của bản gốc. Gần như toàn bộ mức giảm đến từ 206 câu thuộc Nghị định 100/2019, và mức giảm không còn chắc chắn khi tính khoảng tin cậy theo cụm câu chung điều luật.
- Fine-tune bge-m3 có ích (0,712 lên 0,749–0,774) nhưng vẫn kém AITeamVN gốc.
- **Model nhỏ của nhóm, ký hiệu G (c),** đạt 0,785–0,792, kém AITeamVN đọc 512 token 0,040–0,046. Đổi lại, trên CPU nó mã hoá câu hỏi và tìm top 100 trong 28,4 ms thay vì 224,9 ms (nhanh 7,9 lần, cùng FP32). Riêng phần chưng cất đóng góp +0,032 đến +0,045.

**Cách đọc file này.** File ghi theo thứ tự thời gian: kế hoạch (11/12), thay đổi và số dev (12–14/12), kết quả test (14/12), phân tích thêm (16–18/12). Nếu chỉ cần kết quả, xem kết luận chung ở trên, [thời gian](#thời-gian-đo-trên-cùng-một-máy-2026-12-16), [độ vững của kết quả test](#độ-vững-của-kết-quả-test-2026-12-16-sau-khi-đã-mở-test) và [đối chứng chưng cất](#đối-chứng-chưng-cất-cùng-cấu-hình-ghi-2026-12-17-trước-khi-chạy).

**Từ dùng trong file** (thêm 25/12/2026). Chỉ số và cách kiểm định dùng chung (nDCG@10, FE@5, hit@1, CI95, Holm, TOST) được giải thích ở [README chung](../README.md#từ-và-ký-hiệu-dùng-chung). Riêng ở đây:
- **Gốc (base), FT:** model công khai chưa train thêm, và model đã fine-tune trên tập train Zalo.
- **G:** nhóm thí nghiệm với model nhỏ e5-small (118 triệu tham số), đọc điều luật bằng MaxP. **(a)** là e5-small gốc. **(b)** là e5-small chỉ fine-tune theo nhãn. **(c)** là e5-small fine-tune và chưng cất, tức học thêm theo điểm số của AITeamVN; đây là embedding nhỏ mà RQ4 và RQ5 dùng. **`b_m`** là đối chứng: giống (c) về learning rate và skip-top nhưng bỏ phần chưng cất.
- **C, F:** hai thí nghiệm không train. C đổi phía câu hỏi sang số nguyên 8 bit (int8) cho nhanh trên CPU. F cho AITeamVN đọc nhiều hơn 512 token.
- **Họ 1 đến 6:** sáu nhóm so sánh đã khoá trước khi chấm test. **H1, H2, H3:** ba dự đoán ghi thêm sau đó: H1 là G (c) cộng BM25, H2 là so với e5-small gốc, H3 là so với `b_m`.
- **lr:** learning rate. **negative:** điều luật sai dùng để train. **skip-top k:** bỏ k ứng viên đứng đầu trước khi lấy negative, vì chúng có thể đúng mà chưa được gán nhãn. **MNRL:** loss kéo câu hỏi lại gần điều đúng và đẩy xa các negative.
- **s42, s43, s44:** ba seed. **ep1, ep2, ...:** epoch thứ mấy. **ô:** một tổ hợp siêu tham số trong lưới dò (grid).
- **DP, pair mode:** hai cách chạy trên Kaggle. DP (DataParallel) dùng hai GPU cho một lần train; pair mode train hai seed cùng lúc, mỗi seed một GPU.
- **TOST ±0,03 và "không kém":** "tương đương" khi CI90 của hiệu nằm trọn trong ±0,03; "không kém" khi cận dưới CI90 cao hơn −0,03.
- **Đường dẫn `zalo-rq2-out/...`:** thư mục kết quả đầy đủ trên máy người chạy, không có trong repo. Bản rút gọn trong repo ở [`results/`](results/): `test-merged/` (báo cáo test chính, họ 1–6), `test-g/` (phần G), `ctrl-g/` (đối chứng `b_m`), `posthoc-g/` (e5-small gốc và G cộng BM25), `latency-all/` (thời gian), `robust-test/` (kiểm độ vững).

Thiết kế, siêu tham số và dự đoán dưới đây được ghi ngày 2026-12-11, **trước khi chạy** (người làm: Huy). Đổi gì sau khi đã thấy kết quả phải ghi lại ở mục "Thay đổi sau khi chạy".

> **Từ 2026-12-12 quy trình đang dùng là mục ["Thay đổi sau khi chạy"](#thay-đổi-sau-khi-chạy-2026-12-12-sau-khi-xem-dev-trước-khi-mở-test)** (căn theo RQ3). Các mục ở giữa giữ nguyên bản định trước 2026-12-11 để đối chiếu.

## Dữ liệu

Chia chung của [`../split.py`](../split.py) (seed 42): **2.153 câu train, 240 câu dev**, dev không chung điều luật đúng nào với train. Kho đầy đủ 61.425 điều (tiêu đề ghép vào nội dung), dựng bằng [`../eval/dev_data.py`](../eval/dev_data.py).

- Train: chỉ dùng để đào negative và train.
- Dev: chỉ dùng để chọn checkpoint. Chấm bằng [`../eval/score.py`](../eval/score.py) trên **toàn bộ kho**.
- **Test 788 câu: không đụng tới** cho đến khi RQ1 có kết quả 33 cấu hình và cả nhóm đồng ý mở. Cấu hình khoá trước lượt đánh giá chính; các lượt chấm thêm sau đó là phân tích bổ sung (xem ghi chú về lần mở ở cấp nhóm trong mục "Dự đoán (ghi trước khi mở test)"). `evaluate.py` từ chối mọi câu hỏi không thuộc dev trừ khi có cờ `--final-test`.

Điều luật đúng của dev và test có thể nằm trong kho khi đào negative cho câu train. Đó chỉ là văn bản của kho, không có nhãn của câu dev/test nào, nên không rò rỉ nhãn. Tuy vậy những điều đó vẫn có thể bị chọn làm negative khi train và bị đẩy xa câu hỏi; ảnh hưởng này (không làm điểm cao lên mà có thể làm fine-tune thiệt) được nêu ở mục "Độ vững của kết quả test".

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

Như RQ1: full_evidence@5 (chính), hit@1, recall@5, MRR@10, nDCG@10, recall@30, recall@100; CI 95% bootstrap 2.000 mẫu, seed 42 (`score.py`); p hoán vị dùng 10.000 hoán vị; `robust_test.py` bootstrap 10.000 lần (xem ghi chú ở mục "Độ vững của kết quả test").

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
| [`evaluate.py`](evaluate.py) | `DevEval`: dense và hybrid của một model trên dev, chấm bằng `score.py`; `train.py` gọi sau mỗi epoch; chạy riêng để chấm lại model đã lưu hoặc test (một lần) |
| [`pipeline.py`](pipeline.py) | Chạy cả chuỗi cho một hay nhiều model (dựng dữ liệu → đào → train → chấm dev → lưu model FP16) |
| [`test_rq2.py`](test_rq2.py) | Kiểm tra nhỏ trên dữ liệu giả, chạy được trên CPU |
| [`kaggle/`](kaggle/) | Lượt đầu: A = `bgem3`, B = `aiteam` + `e5base`; grid: `grid.sh` (một kernel mỗi ô) |
| [`latency.py`](latency.py) | ms/câu từng câu (GPU và CPU) kiểu `rq3/rerank.py --latency` |
| [`rq1_reference.py`](rq1_reference.py) | Một cấu hình RQ1 (file của Nhân) → file run cho `score.py --reference` (bước test) |

## Chạy

```bash
# kiểm tra nhỏ (CPU)
uv run --project artifacts/trunglam/rq1 --locked --python 3.11 --with huggingface_hub --with datasets --with accelerate --with pytrec-eval-terrier \
    python -m unittest artifacts/zalo-legal/rq2/test_rq2.py
# cả chuỗi trên GPU (Kaggle T4), chỉ train + dev
python artifacts/zalo-legal/rq2/pipeline.py --models bgem3 --work /tmp/rq2 --out /kaggle/working/rq2 --device cuda
```

Kaggle: xem [`kaggle/README.md`](kaggle/README.md).

## Thay đổi sau khi chạy (2026-12-12, sau khi xem dev, trước khi mở test)

Đã chạy lượt đầu (bản định trước ở trên) trên dev cho cả 3 model. Test 788 câu **chưa mở**. Các thay đổi dưới đây ghi sau khi xem dev, trước mọi lần chạy test.

### 1. Lượt đầu chạy batch 64 chứ không phải 32

Kaggle cấp **2 GPU T4** (log `nvidia-smi`: GPU 0 và 1 đều Tesla T4). Trainer của HF chạy DataParallel, nên `per_device_train_batch_size = 32` thành batch toàn cục 64. Hệ quả (từ `train_stats.json`, cả 3 model): `planned_steps` 210 (tính theo 32) nhưng `steps` thật là 105 (= 3 × ⌈2.221/64⌉); `warmup_steps` 21 tính theo 210 nên thực tế là 20% số bước chứ không phải 10%; LR vẫn giảm tuyến tính về ~0 ở bước cuối. Vậy lượt đầu là: batch 64, warmup 20%, 3 epoch.

**Quyết định (có chủ đích, không còn là lệch):** từ giờ khoá **batch toàn cục 64** (2×T4 × 32 mỗi GPU trên Kaggle) và warmup **10% số bước thật** (tính theo batch 64). Code tính batch mỗi GPU = 64 / số GPU (`common.per_device_batch`) và dừng ngay nếu số bước Trainer lên kế hoạch khác số bước tính theo batch 64 (`train.py`, `on_train_begin`). Nếu chạy trên một GPU (Colab) thì để cả 64 trên một GPU (Cached MNRL giữ bộ nhớ theo mini-batch, không theo batch); **không** dùng gradient accumulation, vì với MNRL accumulation làm mỗi câu chỉ còn 31 negative trong batch thay vì 63, tức là không tương đương. Nếu phải chạy Colab thì ghi lại GPU và bộ nhớ đỉnh.

### 2. e5-base: 929/8.612 negative là điều ngẫu nhiên

`mine_stats.json` của e5: luật biên (bỏ ứng viên có cosine > 0,95 × cosine nhỏ nhất của điều đúng) loại 62.759 ứng viên và phải bù **929/8.612 (10,8%)** negative bằng điều ngẫu nhiên (bge-m3: 26; AITeamVN: 0). Số 0 của AITeamVN là số negative phải bù ngẫu nhiên (`filled_random`); luật biên vẫn loại 4.556–4.625 ứng viên của AITeamVN (`dropped_by_margin`, tuỳ ô). Lý do (giải thích, chưa đo riêng): cosine của e5 nằm trong một dải hẹp và cao cho hầu hết cặp (đặc điểm đã biết của e5, do huấn luyện với nhiệt độ thấp), nên ngưỡng 0,95 × cosine của điều đúng gần như trùng với điểm của mọi ứng viên mạnh. Luật biên này giữ nguyên (đúng như định trước; không đổi theo dev). Với e5 thì kết quả là negative dễ hơn dự kiến; ghi lại như một giới hạn của dòng e5 (dòng phụ).

### 3. Căn theo RQ3 (để bảng 2×2 và RQ4 ghép được)

RQ3 (Nhân) đã chốt ngày 2026-12-12 metric chính nDCG@10, chọn epoch theo nDCG@10 dev, dừng sớm, grid lr × skip-top, 3 seed (xem [`../rq3/README.md`](../rq3/README.md)). RQ2 làm y như vậy để hai nhánh đo cùng thước:

| | Bản định trước (2026-12-11) | Từ 2026-12-12 |
|---|---|---|
| Model chính | 3 model ngang nhau | **AITeamVN/Vietnamese_Embedding** (`aiteam`): dense thắng của RQ1 (baseline `hyb_aiteam+aiteamrr`). `bgem3`, `e5base` thành dòng phụ, dùng kết quả lượt đầu, không chạy lại |
| Metric chính | full_evidence@5, McNemar | **nDCG@10**: hiệu trung bình, CI95 bootstrap ghép cặp, p hoán vị đổi dấu (`eval/score.py --reference`). Phụ: hit@1 và full_evidence@5 (McNemar chính xác), ms/câu, bộ nhớ GPU đỉnh |
| Chọn epoch | full_evidence@5 dense trên dev, hoà lấy epoch sớm | **nDCG@10 dense trên dev**; hoà: full_evidence@5; rồi epoch sớm (giống `rq3/train.py`) |
| Số epoch | cố định 3 | **tối đa 5, dừng sớm patience 1** theo nDCG@10 dev; chấm dev sau mỗi epoch ngay trong lúc train (`train.py`, cùng code chấm `evaluate.DevEval` → `score.py`), chỉ giữ thư mục của epoch tốt nhất. Lịch LR tính cho 5 epoch (như RQ3) |
| Siêu tham số | không tune | **grid trên dev, seed 42:** lr ∈ {1e-5, 2e-5, 3e-5} × skip-top ∈ {0, 3} = 6 lần chạy |
| skip-top | (không có) | bỏ k ứng viên không-đúng đầu tiên của **mỗi** danh sách (dense của model nền và BM25) trước khi lấy negative, tương tự `rq3 --skip-top` (tránh dương chưa gán nhãn). Luật biên 0,95 giữ nguyên và áp sau đó. skip-top 0 cho đúng negative của lượt đầu |
| Batch, warmup | 32, 10% (thực tế 64, 20%) | **64 toàn cục, 10% số bước thật** (mục 1) |
| Seed | 42 | grid seed 42; khoá cấu hình → chạy lại với **seed 42, 43, 44** cho lần test. Seed chỉ đổi phần train (thứ tự dữ liệu, khởi tạo); chia dữ liệu và đào negative vẫn seed 42 (negative cố định, không lấy mẫu lại mỗi epoch như RQ3) |

Chọn cấu hình trong grid: nDCG@10 dense dev ở epoch tốt nhất, hoà thì full_evidence@5, hoà nữa thì lr nhỏ hơn rồi skip-top 0. Sau grid: khoá cấu hình, ghi vào mục Dự đoán, commit, chạy seed 43 và 44 trên dev (chỉ để có model), rồi mở test một lần cho cả 3 seed.

Lý do: bảng 2×2 (embedding × reranker) và RQ4 ghép kết quả RQ2 với RQ3; nếu hai nhánh chọn checkpoint và báo cáo bằng hai metric khác nhau thì không so được. AITeamVN là dense của baseline RQ1, nên fine-tune nó trả lời thẳng câu "có hơn baseline không".

### 4. Kết luận dev của lượt đầu không đổi khi đổi metric

Từ `dev_metrics.json` lượt đầu (240 câu dev, dense đứng riêng; trong ngoặc: epoch tốt nhất theo từng metric):

| Model | nDCG@10 base → tốt nhất | full_evidence@5 base → tốt nhất | Hybrid nDCG@10 base → ep3 |
|---|---|---|---|
| bge-m3 | 0,657 → 0,733 (ep2) | 184 → 203 (ep3) | 0,700 → 0,756 |
| AITeamVN | 0,783 → 0,782 (ep2) | 211 → 208 (ep1) | 0,735 → 0,758 |
| e5-base | 0,627 → 0,678 (ep3) | 170 → 182 (ep2) | 0,673 → 0,715 |

Cả hai metric cho cùng kết luận: fine-tune giúp rõ bge-m3 và e5-base; với AITeamVN dense đứng riêng **không** tăng (nDCG@10 −0,001, FE@5 −3 câu), chỉ hybrid tăng. Vì vậy grid lr/skip-top cho AITeamVN là cần thiết chứ không phải để "câu" kết quả. Đổi metric không đảo kết luận nào; chỉ đổi epoch được chọn (bge-m3 ep3 → ep2, AITeamVN ep1 → ep2 theo nDCG@10, e5 ep2 → ep3).

### Chạy grid

```bash
# 1. code mới lên dataset riêng tư (version mới)
KAGGLE="$K" bash artifacts/zalo-legal/rq2/kaggle/make_code_dataset.sh "$PWD" /tmp/rq2-stage version
# 2. một kernel mỗi ô (2×T4, < 11 giờ mỗi kernel), tối đa 2 kernel GPU cùng lúc
KAGGLE="$K" bash artifacts/zalo-legal/rq2/kaggle/grid.sh 2e-5 3 42 /tmp/k-2e-5-3 push
```

Kết quả mỗi ô ở `/kaggle/working/rq2/aiteam-lr<lr>-skip<k>-s<seed>/`: `dev_metrics.json` (base và từng epoch đã chạy, dense và hybrid, nDCG@10 diff + McNemar so với base, epoch được chọn, thông số train), `train_stats.json`, `mine_stats.json`, `model/` (epoch tốt nhất, FP16).

### Luật dừng grid (ghi 2026-12-12 13:15, khi hai ô `lr 1e-5 / skip 0` và `lr 2e-5 / skip 0` đang chạy, trước khi có bất kỳ kết quả nào của chúng)

- Nếu **cả hai** ô trên đều có nDCG@10 dense trên dev **không cao hơn** AITeamVN gốc (0,783, lượt đầu), thì **dừng grid**: không chạy bốn ô còn lại (`3e-5/0`, `1e-5/3`, `2e-5/3`, `3e-5/3`). Kết luận RQ2 cho AITeamVN là "fine-tune không cải thiện", báo kèm cả hai ô; GPU dồn cho các dòng bge-m3/e5 và ô ghép với reranker (A5).
- Nếu ít nhất một ô cao hơn gốc, chạy tiếp đủ bốn ô còn lại như kế hoạch căn theo RQ3.
- Lý do: model card AITeamVN ghi train từ bge-m3 trên khoảng 300.000 bộ ba tiếng Việt (nguồn không công bố) và đánh giá trên chính Zalo 2021 (tác giả nói không train trên bộ này), nên có thể đã bão hoà ở miền luật; lượt đầu trên dev cũng không tăng (0,783 → 0,782). Cả grid ước 24–53 giờ GPU, vượt quota Kaggle một tuần. Đây là lệch so với RQ3 (RQ3 chạy đủ sáu ô) nếu luật được kích hoạt.

Bước test (sau khi khoá cấu hình): baseline RQ1 lấy từ file xếp hạng của Nhân bằng [`rq1_reference.py`](rq1_reference.py) (`aiteam`, `hyb_aiteam`, `hyb_aiteam+aiteamrr`) làm `--reference`. File RQ1 chỉ có top 30 và không có điểm, nên recall@100 của reference không tính được (bằng recall@30) và không biết hoà ở top 5.

### 5. Sửa theo review 2026-12-12 chiều (trùng văn bản, chấm gộp, cách đo độ trễ, max_len)

Ghi 2026-12-12, khi hai ô `lr 1e-5 / skip 0` và `lr 2e-5 / skip 0` đang chạy, trước khi có kết quả của chúng; test vẫn chưa mở. Căn theo commit của Nhân `583498b` (trùng văn bản), `a526d0a`/`273a658` (reranker trả logit; không đụng RQ2).

- **Điều trùng văn bản (2026-12-12).** Kho có 715 nhóm / 1.452 điều cùng văn bản khác ID (`../dups.py`); chỉ một bản mang nhãn. Từ giờ [`mine.py`](mine.py) **không bao giờ lấy bản sao của điều đúng làm negative**: bản sao được coi như điều đúng (bị bỏ khỏi cả hai danh sách, không tính vào skip-top, không được bù ngẫu nhiên), dùng đúng `canonical()` như `rq3/train.py`. `mine_stats.json` thêm `gold_copies_excluded` (số bản sao gặp trong hai danh sách ứng viên) và `questions_with_gold_copy_in_pool`.
  - Lượt đầu và hai ô grid đang chạy **chưa** có luật này. Kiểm lại trên CPU từ `negatives.jsonl` của lượt đầu: **0/8.612** negative là bản sao của điều đúng, cho cả AITeamVN, bge-m3 và e5 (bản sao có cùng văn bản nên cùng cosine với điều đúng, và luật biên 0,95 đã loại nó). 78/2.153 câu train có điều đúng có bản sao trong kho; theo kiểm tra của Nhân, 72/2.153 câu có bản sao chưa gán nhãn trong top 30. Vậy với skip-top 0 (hai ô đang chạy) negative không đổi; với skip-top 3 trước đây bản sao chiếm chỗ trong k ứng viên bị bỏ, nay không còn, nên negative của vài chục câu có thể lệch một chỗ. Ảnh hưởng dự kiến nhỏ. Số thật của mỗi ô mới nằm trong `mine_stats.json`.
  - Cấu hình chốt và các seed 43, 44 sẽ chạy bằng `mine.py` đã sửa.
- **Chấm gộp bản sao (2026-12-12).** [`evaluate.py`](evaluate.py) chấm mỗi xếp hạng hai lần bằng `eval/score.py`: như cũ (`table`, dùng để chọn epoch và cấu hình, như trước) và `--collapse-duplicates` (`table_collapsed`: các điều cùng văn bản tính là một). Cả hai nằm trong `dev_metrics.json` (và `test_metrics.json` ở bước test), metric chính vẫn nDCG@10, báo cả hai bản (bản gốc trước). So với RQ1 ở bước test cũng chấm hai lần (xem [`rq1_reference.py`](rq1_reference.py)). Hai ô đang chạy chỉ có bản gốc; bản gộp của chúng chấm lại trên CPU từ `dev/*.jsonl` sau khi xong.
- **Cách đo độ trễ (2026-12-12, góp ý của An).** Dense ms/câu cũ (~100 ms) chủ yếu là `sorted()` Python trên 61.425 điều để có xếp hạng đầy đủ cho RRF, không phải chi phí tìm. Nay [`latency.py`](latency.py) đo riêng: (a) mã hoá câu hỏi (batch 1, GPU FP16), (b) tìm top 100 = cosine với ma trận kho + `torch.topk` trên cùng thiết bị, (c) mã hoá kho (`--encode-corpus`; nếu không bật thì lấy từ `mine_stats.json` / `dev_metrics.json`). `evaluate.py` cũng tách `query_encode_ms_per_query` và `top100_search_ms_per_query` (numpy `argpartition`), không tính thời gian sắp toàn bộ. Cùng cách RQ1 báo chi phí (mã hoá kho + thời gian rerank riêng) và `rq3/rerank.py --latency`. Hai ô đang chạy vẫn ghi theo cách cũ (một số gộp); số dùng trong báo cáo lấy từ cách mới.
- **max_len giữ 512 cho mọi thứ (2026-12-12, đã thống nhất với Nhân).** Lượt chính train và chấm ở 512 token, như baseline RQ1. Một dòng phụ ở độ dài lớn hơn chỉ có nghĩa nếu chạy lại cả baseline AITeamVN ở cùng độ dài; hiện **không** làm.

## Chi phí (ghi 2026-12-12, trước khi mở test; cùng kiểu báo cáo như RQ3)

Mỗi embedding (gốc và FT) báo: số tham số; thời gian mã hoá kho 61.425 điều; ms/câu; bộ nhớ GPU đỉnh khi suy luận; thời gian và bộ nhớ đỉnh khi train. **Mọi số đo trên Kaggle** (như RQ3), không đo máy local.

- **ms/câu kiểu RQ3** ([`latency.py`](latency.py), cùng cách với `rq3/rerank.py --latency`): từng câu một, 3 câu khởi động, 100 câu dev đầu, báo median / p95 / mean; mỗi câu = mã hoá câu hỏi (batch 1) + cosine với 61.425 vector + top 100; từ 2026-12-12 báo riêng từng phần (mục 5). **Số chính: GPU T4 (FP16) trên Kaggle**, như RQ1 và RQ3. Phụ (cho bàn về triển khai, vì production chạy CPU): CPU của cùng kernel Kaggle (FP32, ghi `torch.get_num_threads()` và tên CPU từ `/proc/cpuinfo`). Kernel grid tự chạy bước này cho AITeamVN gốc và FT (`latency_{base,ft}_{cuda,cpu}.json`). bge-m3 và e5-base: một kernel ngắn sau (chỉ đo, không train).
- Hybrid = dense + BM25 + RRF; BM25 không phụ thuộc embedding, khoảng 540 ms/câu trên CPU Kaggle (`bm25_ms_per_query`).

Số đã có từ lượt đầu (2×T4, batch 64, 3 epoch; ms/câu ở đây là trung bình khi mã hoá cả 240 câu dev một lượt, không phải đo từng câu):

| Model | Tham số | Mã hoá kho (T4, FP16) | Dense ms/câu (lượt) | GPU đỉnh suy luận | Train 3 epoch (2×T4) | GPU đỉnh train | Đào negative |
|---|---|---|---|---|---|---|---|
| AITeamVN | ~568M | 781 s | ~101 | 2,7 GB | 14.747 s (4,1 giờ) | 13,1 GB | 1.889 s |
| bge-m3 | ~568M | 637 s | ~101 | 2,7 GB | 14.351 s (4,0 giờ) | 13,1 GB | 1.739 s |
| e5-base | ~278M | 265 s | ~96 | 1,5 GB | 4.063 s (1,1 giờ) | 6,5 GB | 294 s |

Nhỏ so với lớn trên dev (lượt đầu, dense, epoch tốt nhất theo nDCG@10): e5-base FT nDCG@10 0,678 / FE@5 181 câu, so với AITeamVN gốc 0,783 / 211 và bge-m3 FT 0,733 / 202. Đổi lại: mã hoá kho nhanh 2,4–2,9 lần, train nhanh khoảng 3,6 lần, bộ nhớ khoảng một nửa. ms/câu khi tìm gần như bằng nhau vì phần lớn thời gian là nhân và sắp 61.425 vector bằng numpy; số đo từng câu (`latency.py`) sẽ tách rõ phần mã hoá câu hỏi. (2026-12-12: cột "Dense ms/câu (lượt)" này chủ yếu là `sorted()` toàn kho, xem mục 5; không dùng làm số độ trễ.) Test: sau.

## Dự đoán (ghi trước khi mở test)

**Khoá cấu hình và dự đoán (ghi 2026-12-14 00:40, sau mọi số dev, TRƯỚC khi chấm model RQ2 nào trên test 788 câu).** Chi tiết và số dev ở các mục ngày 12–14/12 bên dưới; mục này là bản chốt. Ghi chú thêm 17/12: test đã được mở ở cấp nhóm trước khi làm F và G (đếm số câu thuộc Nghị định 100, commit `24f7d42a` ngày 12/12), và nhóm đã biết kết quả test của RQ1 và RQ3; model RQ2 thì chưa được chấm trên test trước khi khoá cấu hình ngày 14/12.

Cấu hình chạy trên test (mọi dòng đọc kho 512 token, trừ dòng phụ F):
- `aiteam` gốc dense 512 (baseline RQ1); `aiteam` FT lr 1e-5, skip 0, seed 42/43/44 (epoch đã chọn trên dev).
- `bgem3` gốc; `bgem3` FT lr 2e-5, skip 0, seed 42/43/44.
- C: `aiteam` gốc, phía câu hỏi int8 động trên CPU (kho như baseline).
- G: e5-small MaxP 512, (b) FT lr 2e-5 skip 0 và (c) FT + chưng cất lr 5e-5, trọng số 2, skip 2; seed 42/43/44. Checkpoint G không được giữ sau các phiên Colab, nên train lại đúng cấu hình và seed này (cùng code `small_g.py`), chọn epoch trên dev như cũ, rồi mới chấm test.
- Phụ, chỉ mô tả (không vào họ kiểm định): F `aiteam` gốc `maxp512` và `full2048`.

Họ so sánh chính (nDCG@10, `eval/score.py --reference`, CI95 bootstrap ghép cặp + p hoán vị; Holm trong họ, mỗi seed một họ; báo cả bản gộp trùng; phụ: FE@5 và hit@1 McNemar):
1. `aiteam` FT vs `aiteam` gốc — TOST Δ = 0,03 (CI90).
2. `bgem3` FT vs `bgem3` gốc.
3. `bgem3` FT vs `aiteam` gốc.
4. C int8 vs `aiteam` gốc — TOST Δ = 0,03 (một lần, không có seed).
5. G (c) vs `aiteam` gốc — TOST Δ = 0,03, và không kém (non-inferiority) Δ = 0,03: cận dưới CI90 > −0,03. (Ghi trước khi mở test nên dùng được cho test; trên dev đây chỉ là đọc thêm.)
6. G (c) vs G (b) — tác dụng của chưng cất.
Kết luận "tương đương" / "không kém" chỉ khi cả ba seed đạt.

Dự đoán: (1) tương đương, không hơn; (2) FT hơn gốc, có ý nghĩa; (3) `bgem3` FT kém `aiteam` gốc; (4) tương đương; (5) không kém ở cả ba seed, có thể không đạt tương đương vì cận trên vượt +0,03; (6) (c) hơn (b) ở ít nhất hai seed. F: đọc dài hơn 512 tăng nDCG@10 trên test như trên dev.

### Kết quả hai ô grid đầu và luật dừng (ghi 2026-12-12 tối)

| Ô (seed 42, dev 240) | Epoch chọn (dừng sớm sau ep2) | nDCG@10 dense | FE@5 dense | hit@1 dense |
|---|---|---|---|---|
| AITeamVN gốc | – | 0,783 | 0,879 | 0,637 |
| lr 1e-5, skip 0 | ep1 | 0,781 | 0,867 | 0,650 |
| lr 2e-5, skip 0 | ep1 | 0,777 | 0,858 | 0,637 |

Cả hai ô đều không cao hơn gốc ở nDCG@10 dense, nên **luật dừng kích hoạt**: không chạy bốn ô còn lại. Kết luận cho AITeamVN trên dev: fine-tune không cải thiện dense, cho cấu hình đã chạy (512 token, skip-top 0); skip-top > 0 không được chạy vì luật dừng viết trước đã dừng grid. Hybrid tăng nhẹ (0,735 → 0,745–0,759) như lượt đầu. Kết quả: `zalo-rq2-out/grid/` (Kaggle `zalo-rq2-aiteam-lr{1e-5,2e-5}-skip0-s42`). Model chính tiếp theo chưa chốt: chờ Nhân chọn lại baseline RQ1 trên dev.

### Cập nhật sau khi RQ1 chọn baseline trên dev (ghi 2026-12-12 tối, trước khi mở test)

- **Baseline RQ2 = `aiteam` dense riêng** (RQ1 chọn trên dev, kernel `letrongnhan/zalo-rq1-dev-selection` v4: 211/240, nDCG@10 0,783). Phép so chính: dense fine-tune vs `aiteam` dense. Dòng hybrid chỉ còn là phụ. Bảng 2×2 với reranker chuyển sang RQ4.
- **Kiểm định tương đương** như RQ3: biên Δ = 0,03 nDCG@10, TOST mức 0,05 bằng CI90 bootstrap ghép cặp (`eval/score.py --reference`, trường `ci90`). Nói "tương đương với `aiteam`" chỉ khi CI90 của hiệu nằm trọn trong [−0,03; +0,03] ở cả ba seed; nói "tốt hơn" chỉ khi CI95 > 0 và p hoán vị < 0,05 sau Holm.
- **Model phụ chạy lại bằng code mới** để cùng quy trình với AITeamVN: bge-m3, lr ∈ {1e-5, 2e-5}, skip-top 0, dừng sớm theo nDCG@10 dev, tối đa 5 epoch, seed 42 (kernel `zalo-rq2-bgem3-lr{1e-5,2e-5}-skip0-s42`). Không dò thêm. Số lượt đầu của bge-m3/e5 (3 epoch cố định, warmup 20%) chỉ còn để tham khảo.
- **Seed:** sau khi có kết quả trên, chạy seed 43, 44 cho ô AITeamVN thắng trên dev (lr 1e-5, skip 0) và cho ô bge-m3 thắng; rồi mới khoá cấu hình, ghi dự đoán và mở test.

### Kết quả bge-m3 chạy lại bằng code mới (ghi 2026-12-13, trước khi mở test)

| Ô (seed 42, dev 240, dense) | Epoch chọn | nDCG@10 | FE@5 | hit@1 | nDCG@10 gộp trùng |
|---|---|---|---|---|---|
| bge-m3 gốc | – | 0,657 | 0,767 | 0,483 | 0,667 |
| lr 1e-5, skip 0 | ep2 | 0,737 | 0,838 | 0,592 | 0,749 |
| **lr 2e-5, skip 0** | ep1 | **0,739** | 0,846 | 0,567 | 0,751 |
| `aiteam` (baseline) | – | 0,783 | 0,879 | 0,637 | – |

Ô thắng của bge-m3 theo luật (nDCG@10 dev cao nhất): **lr 2e-5, skip 0**, hơn ô lr 1e-5 chỉ 0,002. Bản sao của điều đúng bị loại khỏi negative: 73 câu train. bge-m3 fine-tune vẫn thấp hơn baseline `aiteam` 0,044 nDCG@10 trên dev. Cấu hình chạy seed 43, 44: AITeamVN lr 1e-5 / skip 0 và bge-m3 lr 2e-5 / skip 0.

### 6. Seed 43, 44 chạy kiểu "cặp" (ghi 2026-12-13, trước khi có kết quả seed 43/44, test vẫn chưa mở)

- **Vì sao đổi.** Đo trên kernel bge-m3 lr 2e-5 seed 42 (226 phút): smoke 7 phút, đào negative 30,6 phút (BM25 18,7 + mã hoá kho bằng model nền 11,1), chấm dev model nền 4,4, mỗi epoch ~90 phút, đo độ trễ 3,5. `train.py` chạy bằng `python` thường trên 2 GPU nên Trainer dùng DataParallel: mỗi lần forward (Cached MNRL chia mini-batch 4) lại chép 568M tham số sang GPU kia.
- **Cách chạy mới** ([`pipeline.py`](pipeline.py) `--seeds A B`, [`kaggle/pair.sh`](kaggle/pair.sh)): một kernel 2×T4 chạy **hai seed của cùng một ô** (cùng model, lr, skip-top) song song, mỗi ô một GPU (`CUDA_VISIBLE_DEVICES=0` / `1`), cả batch toàn cục 64 trên một GPU (`n_gpu` = 1 trong `train_stats.json`). Dữ liệu, BM25, vector kho của model nền và đào negative làm **một lần** cho cả hai ô: negative không phụ thuộc seed train (`mine.py` chỉ dùng model nền, BM25 và `C.SEED` = 42 cho phần bù ngẫu nhiên; test `test_rq2.Pair`), nên hai ô dùng chung `negatives.jsonl` + `mine_stats.json` (chép vào thư mục mỗi ô). Model nền được chấm dev một lần lúc chuẩn bị (để ghi cache BM25 dev), rồi mỗi ô chấm lại base từ cache như cũ. Không chạy smoke (code đã chạy 8 lần trên Kaggle). Không đo độ trễ (hai ô dùng chung CPU): số chi phí giữ của các ô seed 42.
- **Kết quả không đổi về toán.** Cùng lr, warmup, weight decay, scale, max_len, số epoch tối đa, dừng sớm, batch toàn cục 64, cùng batch sampler (một tiến trình, batch 64 như DataParallel) và cùng negative. Mini-batch của Cached MNRL trên một GPU là **2** thay vì 4: với DataParallel ở seed 42, mỗi mảnh 4 dòng đã bị chia 2 + 2 cho hai GPU (sentence-transformers 5.7.0 đưa model đã bọc DataParallel vào loss), nên mỗi GPU vốn chỉ xử lý 2 dòng một lần. Giữ 2 thì bộ nhớ GPU như seed 42 (đỉnh 13,1 GB trên T4 15 GB; 4 dòng một lần có thể tràn). Cached MNRL (GradCache) tính loss trên cả 64 dòng từ embedding đã cache; kích thước mảnh chỉ đổi sai số làm tròn.
- **Không dùng DDP:** sentence-transformers 5.7.0 có `gather_across_devices` nên DDP cũng làm được, nhưng với tối đa 2 kernel GPU cùng lúc, 4 ô (2 model × 2 seed) chạy kiểu cặp xong trong **một** lượt 2 kernel, chuẩn bị một lần mỗi model; DDP cần hai lượt, chuẩn bị hai lần mỗi model, GPU thứ hai ngồi chờ khi rank 0 chấm dev, và đổi sampler (DistributedSampler).
- Hai kernel DP seed 43/44 đã huỷ trước khi có kết quả nào.
- **Thời gian của lượt cặp không so được với seed 42** (khác cách chạy, hai ô chia CPU). `train_stats.json` có thêm `epoch_seconds` (thời gian train và chấm dev mỗi epoch). Mục "Chi phí" giữ số của seed 42.

```bash
KAGGLE="$K" bash artifacts/zalo-legal/rq2/kaggle/make_code_dataset.sh "$PWD" /tmp/rq2-stage version
KAGGLE="$K" bash artifacts/zalo-legal/rq2/kaggle/pair.sh 1e-5 0 43 44 /tmp/k-aiteam-s43s44 push
MODEL=bgem3 KAGGLE="$K" bash artifacts/zalo-legal/rq2/kaggle/pair.sh 2e-5 0 43 44 /tmp/k-bgem3-s43s44 push
```

### Đo độ trễ lại cho sạch (ghi 2026-12-13, trước khi đo)

Số độ trễ cũ có hai lỗi đo: các ô AITeamVN seed 42 đo bằng `latency.py` cũ (tính cả bước sắp toàn kho, khoảng 81–86 ms/câu trên T4), và bản fine-tune lưu FP16 nên trên CPU chạy FP16 rất chậm (khoảng 815 ms so với 335 ms của bản gốc cùng kiến trúc). Sửa: `common.load_model` chạy FP32 trên CPU. Kernel riêng `kaggle/latency_kernel.py` (không train) đo AITeamVN gốc / fine-tune (lr 1e-5, s42) và bge-m3 gốc / fine-tune (lr 2e-5, s42) trên T4 (FP16) và CPU (FP32, 4 luồng), 100 câu dev, từng câu một, tách mã hoá câu hỏi và tìm top-100; AITeamVN gốc trên T4 đo thêm thời gian mã hoá cả kho. Bảng này thay cho mọi số độ trễ trước đó và là mốc cho phần tăng tốc.

### Thí nghiệm C: tăng tốc không cần train (chạy 2026-12-13, Colab A100 80 GB + CPU Xeon 2,2 GHz 12 nhân, dev 240)

Kho mã hoá một lần bằng AITeamVN gốc (GPU FP16, 512 token, 108 s trên A100); chỉ đổi phía câu hỏi (`speed_c.py`). Độ trễ = trung vị trên 100 câu, từng câu một (mã hoá câu hỏi + tìm top-100).

| Phía câu hỏi | nDCG@10 | FE@5 | hit@1 | Hiệu nDCG@10 so với GPU FP16 [CI90] | ms/câu (CPU 4 luồng / 12 luồng) |
|---|---|---|---|---|---|
| GPU FP16 (mốc, = RQ1) | 0,784 | 211 | 0,642 | – | 23,0 (GPU) |
| CPU FP32 | 0,784 | 211 | 0,642 | 0 | 231 / 173 |
| **CPU int8** (lượng tử hoá động các lớp Linear) | 0,781 | 209 | 0,646 | −0,003 [−0,012; +0,006] | **61 / 59** |

- Giới hạn độ dài câu hỏi 128 hay 64 token không đổi gì: câu hỏi dev dài 9–47 token (trung vị 24), nên không có gì để cắt. Bỏ cách này.
- int8 nhanh hơn FP32 trên CPU khoảng 3,8 lần (4 luồng), CI90 của hiệu nằm trọn trong ±0,03, tức **tương đương** theo ngưỡng TOST đã ghi (không có seed vì không train). Bản gộp trùng: 0,7965 → 0,7929.
- Mốc ở đây là 0,7843, khác 0,7828 trên Kaggle T4 do khác phần cứng/thư viện (torch 2.14.1, sentence-transformers 5.7.0); mọi so sánh trong bảng là trên cùng máy.
- Kết quả: `zalo-rq2-out/speed-c/` (log, `speed_c.json`, xếp hạng và điểm từng biến thể).

### Thí nghiệm F: embedding đọc hết điều luật dài (ghi 2026-12-13, TRƯỚC khi chạy)

Lý do: AITeamVN chỉ đọc 512 token đầu của mỗi điều; khoảng một nửa điều đúng dài hơn (RQ1 review), và ở RQ3 cho reranker đọc dài hơn tăng nDCG@10 dev khoảng 0,06. Không train; cùng model AITeamVN gốc, cùng câu hỏi; chỉ đổi cách đọc phía kho (`longdoc_f.py`):
- `trunc512`: 512 token đầu (mốc = RQ1);
- `maxp512`: cắt điều thành cửa sổ 512 token gối nhau một nửa, điểm của điều = cosine lớn nhất trong các cửa sổ;
- `full1024`, `full2048`: một vector cho 1.024 / 2.048 token đầu (model train ở 2.048).

Dự đoán: `maxp512` và `full2048` tăng nDCG@10 và recall@30 so với `trunc512`, mức tăng nhỏ hơn của reranker (embedding nén cả điều vào một vector). Chính: hiệu nDCG@10 so với `trunc512`, CI95 bootstrap + p hoán vị (`score.py --reference`); phụ: recall@30/100, FE@5, hit@1; báo cả bản gộp trùng, thời gian mã hoá kho và số vector (chi phí tìm mỗi câu tăng theo số vector). Chỉ dev; cấu hình thắng (nếu có) mới mang sang test một lần cùng các model khác.

#### Kết quả F (chạy 2026-12-13, Colab A100 40 GB, dev 240, AITeamVN gốc, không train)

Độ dài: kho trung vị 223 token, 10.792/61.425 điều dài hơn 510; điều đúng của dev (169 điều): trung vị 243, 45 điều dài hơn 510, 17 hơn 1.022, 6 hơn 2.046.

| Cách đọc phía kho | nDCG@10 | Hiệu [CI95], p | FE@5 (McNemar p) | hit@1 | recall@30 | recall@100 | Số vector | Mã hoá kho (A100) |
|---|---|---|---|---|---|---|---|---|
| `trunc512` (mốc = RQ1) | 0,784 | – | 211 | 0,642 | 0,913 | 0,948 | 61.425 | 105 s |
| `maxp512` | 0,836 | +0,051 [+0,026; +0,082], p 0,0002 | **226** (15 vs 0, p < 0,001) | 0,683 | **0,971** | 0,981 | 87.214 | 180 s |
| `full1024` | 0,842 | +0,057 [+0,034; +0,084], p < 0,001 | 221 (p 0,006) | 0,717 | 0,963 | 0,981 | 61.425 | 128 s |
| **`full2048`** | **0,845** | **+0,061 [+0,036; +0,089], p < 0,001** | 223 (p 0,002) | 0,708 | 0,967 | 0,981 | 61.425 | 144 s |

Bản gộp trùng: 0,797 → 0,848 / 0,852 / 0,855. Dự đoán "tăng" đúng; dự đoán "nhỏ hơn mức của reranker" sai: mức tăng (+0,05–0,06) ngang mức RQ3 thấy với reranker đọc dài. Chi phí mỗi câu không đổi với `full1024/2048` (vẫn một vector mỗi điều; câu hỏi ngắn), chỉ mã hoá kho lâu hơn khoảng 1,4 lần; `maxp512` thêm 42% vector. Hệ quả: (1) cấu hình RQ1 `aiteam` ở 512 token làm yếu baseline dense rõ rệt (dev nDCG@10 0,784 → 0,845, cao hơn cả `aiteam+aiteamrr` 0,805 ở 512); (2) top-30 cho RQ3 có recall@30 0,913 ở 512 so với 0,967 ở 2.048. Cần báo Nhân trước khi chốt RQ3/RQ4. Theo quy ước, nếu RQ2 dùng độ dài khác 512 thì baseline phải chạy cùng độ dài (chính là dòng `full2048` ở đây).

**Quyết định sau F (2026-12-13):** giữ 512 token cho mọi phép so chính của RQ2 (cùng quy ước với RQ1/RQ3; fine-tune, seed 43/44, test đều ở 512). Kết quả F được báo như một phát hiện phụ và một hạn chế của cấu hình chung: đọc 2.048 token tăng dev nDCG@10 của AITeamVN gốc thêm khoảng 0,06 mà không đổi chi phí mỗi câu.

### Thí nghiệm G: embedding nhỏ học chưng cất từ AITeamVN, đọc MaxP 512 (ghi 2026-12-13, TRƯỚC khi chạy)

**Câu hỏi.** Một embedding nhỏ hơn khoảng 4–5 lần, đọc điều luật bằng MaxP 512 và được fine-tune + chưng cất từ AITeamVN (cũng đọc MaxP 512), có đến gần AITeamVN không (biên tương đương 0,03 nDCG@10 như RQ3), và nhanh hơn bao nhiêu?

- **Thầy (teacher):** AITeamVN/Vietnamese_Embedding, cùng revision `dea33aa1` (`common.MODELS["aiteam"]`), đọc `maxp512` đúng như thí nghiệm F: cửa sổ 510 token + 2 token đặc biệt = 512, gối nhau một nửa (bước 256), điểm của điều = cosine lớn nhất trong các cửa sổ (`longdoc_f.windows` + `np.maximum.reduceat`). Số dev của thầy phải tái lập F (nDCG@10 0,8358, sai lệch tối đa 0,005; script dừng nếu không khớp).
- **Trò (student):** `intfloat/multilingual-e5-small`, revision `614241f6` (bản `main` trên HF ngày 2026-12-13), 118M tham số (AITeamVN ~568M: nhỏ hơn ~4,8 lần), vector 384 chiều, tối đa 512 token, tiền tố `query: ` / `passage: `. Cửa sổ bằng tokenizer của chính nó: 512 − 2 − số token của `passage: `, bước 256. Không dùng bkai (`vietnamese-bi-encoder`) dù nhỏ: bkai đã train trên tập Zalo nên bị loại ở RQ1 (rò rỉ), dùng làm trò sẽ không biết phần tăng là do chưng cất hay do đã thấy dữ liệu.
- **Độ dài: 512 token mỗi cửa sổ**, đúng quyết định 512 của nhóm (mục "Quyết định sau F"). MaxP vẫn là đọc 512 token một lần; chỉ thêm vector cho điều dài.
- **Chỉ dev** (240 câu). Test 788 câu không đụng tới.

**Dữ liệu train (chỉ câu train, 2.153 câu).** Thầy mã hoá mọi cửa sổ của kho và câu hỏi train. Mỗi cặp (câu hỏi, điều đúng): cửa sổ đúng = cửa sổ có cosine cao nhất (theo thầy) của điều đúng; ứng viên = top 30 điều của thầy theo MaxP, bỏ điều đúng và bản sao cùng văn bản của điều đúng (`dups.canonical`, như `mine.py`), lấy 7 điều đầu (không bỏ qua cái nào), mỗi điều là cửa sổ tốt nhất của nó; nhãn = cosine của thầy cho (đúng, 7 negative). Không áp luật biên 0,95. Văn bản train là cửa sổ cắt bằng tokenizer của thầy; trò thêm `passage: ` nên có thể mất vài token cuối khi cắt ở 512.

**Các dòng** (cùng seed 42; như RQ2 chính: batch toàn cục 64, lr 2e-5 (giá trị e5 trong `common.HP`), warmup 10% số bước thật, weight decay 0,01, FP16, max_len 512, `NO_DUPLICATES`, tối đa 5 epoch, dừng sớm patience 1 theo nDCG@10 dev (MaxP, chấm như checkpoint FP16 đọc lại), giữ epoch tốt nhất):

| Dòng | Gì |
|---|---|
| `teacher_trunc512` | AITeamVN, một vector cho 512 token đầu = baseline RQ1 (mốc thứ hai) |
| `teacher_maxp512` | AITeamVN MaxP 512 (mốc chính) |
| (a) `a_base` | e5-small gốc, MaxP, không train |
| (b) `b_ft` | fine-tune bằng Cached MNRL (cùng loss RQ2 chính, scale 20) trên (câu hỏi, cửa sổ đúng, 4 negative khó nhất) |
| (c) `c_ft_kd` | loss của (b) + `DistillKLDivLoss` (sentence-transformers 5.7) trên (câu hỏi, cửa sổ đúng, 7 negative) với nhãn là điểm của thầy, cộng lại với trọng số 1 : 1. Logit = 20 × cosine cho cả thầy và trò (tức nhiệt độ 0,05, bằng scale của MNRL), nhiệt độ của KL = 1 nên không có hệ số T². Hai phần tính trên cùng embedding của GradCache (lớp con của Cached MNRL), nên batch vẫn 64. 6 cột đầu của (c) đúng bằng dữ liệu của (b): khác nhau chỉ ở phần chưng cất |

**Chỉ số.** Mỗi dòng chấm bằng `eval/score.py` (bản gốc và `--collapse-duplicates`) hai lần: so với `teacher_maxp512` (chính: hiệu nDCG@10, CI95, p hoán vị, **CI90 cho TOST** biên ±0,03) và so với `teacher_trunc512`. Phụ: FE@5, hit@1, recall@30/100. Chi phí: số tham số, kích thước model (FP32, FP16 = số tham số × 4 / × 2 byte; int8 động = cỡ `state_dict` đã lượng tử hoá), kích thước chỉ mục cho mỗi dòng (số vector × số chiều × 4 / × 2 byte, FP32 / FP16; cả `teacher_trunc512` một vector mỗi điều), thời gian mã hoá cả cửa sổ kho (A100 FP16), số vector, bộ nhớ GPU đỉnh khi train, và ms/câu theo kiểu `latency.py` (100 câu dev sau 3 câu khởi động, từng câu một) cho trò (checkpoint của (c)) và thầy trên GPU FP16, CPU FP32 và CPU int8 (lượng tử hoá động như `speed_c.py`), 4 luồng. Tìm kiếm = cosine với ma trận cửa sổ + **lấy max theo điều** (`scatter_reduce` amax, bước MaxP phải trả thêm) + `torch.topk` 100, tính cả vào thời gian tìm.

**Dự đoán.**
- G1. (c) gần thầy hơn (b): nDCG@10 của (c) > (b).
- G2. Cả (b) và (c) hơn (a) rõ rệt.
- G3. (c) vẫn thấp hơn `teacher_maxp512`; **không** nằm trọn trong ±0,03 là khả năng cao (trò e5-base ở RQ2 đã kém AITeamVN ~0,1). Có thể (c) gần hoặc hơn `teacher_trunc512` (0,784) vì đọc hết điều dài.
- G4. Mã hoá câu hỏi của trò nhanh hơn thầy vài lần trên CPU; phần tìm kiếm MaxP rẻ hơn với trò vì vector 384 chiều thay vì 1.024.

Một lần chạy, seed 42, không dò siêu tham số theo dev. Kết quả và mọi thay đổi ghi bên dưới mục này sau khi chạy.

```bash
python artifacts/zalo-legal/rq2/small_g.py --train-root /content/rq2/train --dev-root /content/rq2/dev \
    --split /content/rq2/split.json --out out/ --seed 42
```

#### Kết quả G (chạy 2026-12-13, Colab L4 vì hết A100, seed 42, dev 240)

| Dòng | nDCG@10 | FE@5 | hit@1 | recall@30 | Hiệu nDCG@10 so với AITeamVN 512 (RQ1) [CI90] | so với thầy MaxP [CI90] | ms/câu GPU / CPU FP32 / CPU int8 | Kho (FP16) | Model (FP16) |
|---|---|---|---|---|---|---|---|---|---|
| AITeamVN 512 (baseline RQ1) | 0,784 | 211 | 0,642 | 0,913 | – | – | 22,9 / 226 / 60 | 120 MB | 1.083 MB |
| Thầy: AITeamVN MaxP 512 | 0,834 | 226 | 0,679 | 0,971 | +0,050 [+0,028; +0,075] | – | như trên | 170 MB | 1.083 MB |
| (a) e5-small gốc, MaxP | 0,700 | 197 | 0,517 | 0,921 | −0,085 [−0,123; −0,045] | −0,135 | | 64 MB | 224 MB |
| (b) e5-small FT (MNRL), ep3 | 0,773 | 205 | 0,633 | 0,921 | −0,012 [−0,046; +0,022] | −0,062 [−0,092; −0,031] | | 64 MB | 224 MB |
| **(c) e5-small FT + chưng cất, ep4** | **0,792** | 209 | 0,667 | 0,950 | **+0,007 [−0,026; +0,040]** | −0,043 [−0,071; −0,015] | **12,6 / 29,4 / 21,2** | 64 MB | 224 MB |

- Theo luật TOST đã ghi (CI90 trọn trong ±0,03): (c) **không** tương đương với thầy MaxP (thua 0,043), và cũng **chưa đạt** tương đương với baseline RQ1 vì cận trên +0,040 vượt +0,03 (về phía tốt hơn). Đọc thêm (không ghi trước): cận dưới −0,026 > −0,03, tức (c) không kém baseline RQ1 quá 0,03.
- Chưng cất giúp: (c) 0,792 so với (b) 0,773 trên cùng dữ liệu (chưa kiểm định hiệu c − b).
- Tốc độ: (c) trên CPU int8 21 ms/câu so với baseline 226 ms (CPU FP32) và 60 ms (CPU int8); GPU 12,6 so với 22,9 ms. Kho nhỏ hơn 1,9 lần, model nhỏ hơn 4,8 lần.
- Thầy MaxP trên L4 0,8343 so với 0,8358 trên A100 (F), trong ngưỡng 0,005. Gộp trùng: (c) 0,8035, baseline 0,7965. Chỉ một seed; chưa mở test.

### Thí nghiệm G: dò tham số (ghi 2026-12-13 18:20, trước khi chạy; lượt seed 43/44 với lr 2e-5 đã dừng giữa chừng, chưa có kết quả)

Lượt G đầu dùng tham số cố định (lr 2e-5, trọng số chưng cất 1), chỉ chọn epoch. Để cùng quy trình với RQ2 chính và RQ3, dò trên dev, seed 42 (`small_g.py --cells`):
1. **lr** ∈ {2e-5, 5e-5, 1e-4} cho cả (b) FT và (c) FT + chưng cất (trọng số 1). Ô 2e-5 lấy lại từ lượt G đầu (cùng code, cùng seed).
2. **Trọng số chưng cất** ∈ {0,5; 2} cho (c) ở lr thắng của bước 1.
Chọn mỗi dòng theo nDCG@10 dev (MaxP), hoà thì FE@5, rồi lr nhỏ hơn / trọng số gần 1 hơn. Sau đó seed 43, 44 cho ô thắng của (b) và (c); so (c) với (b), (c) với baseline RQ1 và thầy như đã ghi.
3. **skip-top** ∈ {2, 3} (thêm 2026-12-13 18:45, khi grid bước 1–2 đang chạy, chưa có kết quả): bỏ k điều đứng đầu (theo thầy, sau khi đã loại điều đúng và bản trùng) trước khi lấy 7 negative, như `rq3/train.py --skip-top`; RQ3 chọn skip 2. Chạy cho (c) ở ô thắng của bước 1–2, so với skip 0 cùng ô; cùng luật chọn (hoà thì skip nhỏ hơn).

### AITeamVN fine-tune, đủ 3 seed (dev, lr 1e-5, skip 0, ghi 2026-12-13 tối)

| Seed | Epoch chọn | nDCG@10 | FE@5 | hit@1 | recall@30 | gộp trùng |
|---|---|---|---|---|---|---|
| 42 (DP 2×T4) | ep1 | 0,7813 | 0,867 | 0,650 | 0,910 | – |
| 43 (pair mode, 1 T4) | ep1 | 0,7812 | 0,867 | 0,646 | 0,910 | 0,7945 |
| 44 (pair mode, 1 T4) | ep1 | 0,7821 | 0,867 | 0,650 | 0,923 | 0,7951 |
| AITeamVN gốc | – | 0,7828 | 0,879 | 0,637 | 0,912 | 0,7965 |

Cả ba seed đều thấp hơn bản gốc 0,001–0,002 nDCG@10 và đều dừng ở ep1: kết quả ổn định giữa các seed. Pair mode: một epoch trên 1 T4 = train khoảng 26–28 phút + chấm dev khoảng 15–17 phút (so với khoảng 90 phút/epoch khi DataParallel trên 2 T4), đỉnh GPU 10,4 GB.

#### Kết quả grid G bước 1–2 (seed 42, dev, Colab A100 80 GB)

| Dòng | lr 2e-5 | lr 5e-5 | lr 1e-4 |
|---|---|---|---|
| (b) FT | **0,7727** (ep3) | 0,7715 | 0,7591 (ep2) |
| (c) FT + chưng cất, trọng số 1 | 0,7916 (ep4) | 0,8006 (ep3) | 0,7946 (ep4) |

Bước 2, (c) ở lr 5e-5: trọng số 0,5 → 0,7965 (ep3); 1 → 0,8006; **2 → 0,8008** (ep3). Theo luật đã ghi (nDCG@10 cao nhất; hoà mới xét tiếp): ô thắng (b) = lr 2e-5; ô thắng (c) = **lr 5e-5, trọng số 2** (hơn trọng số 1 chỉ 0,0002, trong mức nhiễu). Tiếp: skip-top 2 và 3 cho (c) ở ô này.

#### Kết quả skip-top cho (c) (lr 5e-5, trọng số 2, seed 42, dev)

skip 0 → 0,8008 (ep3); **skip 2 → 0,8056** (ep2, FE@5 0,879); skip 3 → 0,8013 (ep3). Ô thắng cuối của (c): **lr 5e-5, trọng số chưng cất 2, skip-top 2** (trùng mức skip RQ3 chọn). Ô thắng (b): lr 2e-5, skip 0. Tiếp: seed 43, 44 cho hai ô này, rồi kiểm định (c) − (b) và (c) − baseline RQ1 trên dev theo từng seed.

Ghi chú nhiễu (17/12): cùng cấu hình (c) và cùng seed, hai lần train cho dev lệch tới 0,010 (s43: 0,8121 rồi 0,8021; s42: 0,8056 ở ep2 rồi 0,8024 ở ep3; s44: 0,8032 rồi 0,8052). Mức này lớn hơn chênh lệch dùng để chọn cấu hình: trọng số 2 hơn 1 là 0,0002, skip 2 hơn skip 0 là 0,0048. Vì vậy cấu hình (c) được **chọn theo luật đã ghi**; không nên đọc là skip 2 hay trọng số 2 "tốt hơn". Kết luận chưng cất giúp (+0,032 đến +0,045 ở đối chứng cuối) lớn hơn nhiễu này nhiều.

### bge-m3 fine-tune, đủ 3 seed (dev, lr 2e-5, skip 0, ghi 2026-12-14)

Seed 42 (DP 2×T4): ep1, nDCG@10 0,7387. Seed 43 (pair mode): ep2, 0,7379, FE@5 0,850, recall@30 0,908, gộp trùng 0,7498. Seed 44: ep2, 0,7401, FE@5 0,838, recall@30 0,908, gộp trùng 0,7521. Gốc 0,6569. Ổn định giữa các seed (+0,081 đến +0,083 so với gốc), vẫn thấp hơn AITeamVN gốc khoảng 0,044.

#### G đủ 3 seed (dev, ô thắng; mốc = AITeamVN 512 đo cùng phiên Colab 0,7843; ghi 2026-12-14)

| Seed | (b) FT | (c) FT + chưng cất | (c) − (b) [CI95], p | (c) − AITeamVN 512 [CI90], p | (b) − AITeamVN 512 [CI90] |
|---|---|---|---|---|---|
| 42 | 0,7727 | 0,8056 | +0,033 [+0,012; +0,056], 0,004 | +0,021 [−0,010; +0,054], 0,26 | −0,012 [−0,046; +0,022] |
| 43 | 0,7779 | 0,8121 | +0,034 [+0,011; +0,057], 0,006 | +0,028 [−0,004; +0,060], 0,14 | −0,006 [−0,041; +0,029] |
| 44 | 0,7800 | 0,8032 | +0,023 [−0,001; +0,048], 0,07 | +0,019 [−0,011; +0,051], 0,31 | −0,004 [−0,040; +0,030] |

Gộp trùng cho cùng chiều (c − b: +0,033 / +0,037 / +0,026, p 0,003 / 0,002 / 0,035). Đọc theo luật đã ghi: chưng cất giúp (c > b ở cả 3 seed, có ý nghĩa ở 2/3 seed bản thường, 3/3 bản gộp trùng; chưa hiệu chỉnh Holm). (c) so với AITeamVN 512: cao hơn ở cả 3 seed nhưng CI95 chứa 0 (không kết luận tốt hơn); TOST ±0,03 không đạt vì cận trên vượt +0,03 về phía tốt hơn; cận dưới CI90 ≥ −0,011 ở cả 3 seed, tức không kém quá 0,03 (đọc thêm, không ghi trước). Chỉ dev; test chưa mở.

### Chạy test một lần (code ghi 2026-12-14, trước khi mở test; đúng cấu hình và họ so sánh đã khoá ở trên)

- Kaggle (một GPU là đủ): [`final_test.py`](final_test.py) `run --final-test` qua [`kaggle/test.sh`](kaggle/test.sh) (kernel `zalo-rq2-test`, đọc model FT từ output của 4 kernel train). Ra `/kaggle/working/rq2-test/`: `runs/` (top 100), `scores/`, `test_report.json`, `test_report.md` (họ 1–4 + F mô tả).
- G (Colab): `small_g.py --test-root <thư mục test> --cache <thư mục chung>`; test chỉ được chấm sau khi mọi ô đã train và chọn epoch trên dev (`chosen_checkpoints`). Họ 5–6 bằng `final_test.py compare`; mốc của họ 5 là `teacher_trunc512` (AITeamVN 512) chạy cùng phiên, cùng máy.
- Gộp: `final_test.py merge --inputs <kaggle>/test_report.json <g>/test_report.json --out merged/` → Holm theo từng seed trên cả họ 1–6 (C không có seed nên là họ riêng; F không kiểm định).

```bash
KAGGLE="$K" bash artifacts/zalo-legal/rq2/kaggle/make_code_dataset.sh "$PWD" /tmp/rq2-stage version
KAGGLE="$K" bash artifacts/zalo-legal/rq2/kaggle/test.sh /tmp/k-test push NvidiaTeslaT4
```

## Kết quả test (đánh giá chính, 788 câu) — phần G (chạy 2026-12-14 01:00–04:30, Colab A100 40 GB)

G được train lại đúng cấu hình đã khoá (checkpoint cũ không được giữ); epoch chọn trên dev như cũ: (b) ep4/ep4/ep5, dev 0,7724 / 0,7759 / 0,7744; (c) ep3 cả ba seed, dev 0,8024 / 0,8021 / 0,8052. Mốc họ 5 là AITeamVN 512 chạy trong cùng phiên (`g_teacher_trunc512`). Chấm bằng `eval/score.py`, Holm theo seed (tạm, trong report riêng của G; bản chính thức sau khi `merge` với phần Kaggle).

| Dòng (test) | nDCG@10 | FE@5 | hit@1 | recall@30 | gộp trùng |
|---|---|---|---|---|---|
| AITeamVN 512 (baseline, cùng phiên) | 0,8317 | 715 | 0,708 | 0,962 | 0,8410 |
| Thầy AITeamVN MaxP 512 | 0,8542 | 745 | 0,717 | 0,986 | 0,8633 |
| (b) e5-small FT, s42/43/44 | 0,7353 / 0,7312 / 0,7331 | 663 / 659 / 664 | 0,569 / 0,566 / 0,572 | 0,964 / 0,964 / 0,962 | 0,741 / 0,738 / 0,740 |
| (c) e5-small FT + chưng cất, s42/43/44 | 0,7859 / 0,7918 / 0,7853 | 697 / 701 / 697 | 0,628 / 0,640 / 0,627 | 0,979 / 0,977 / 0,982 | 0,793 / 0,800 / 0,792 |

| Họ | So sánh | Hiệu nDCG@10 (s42 / s43 / s44) | CI90 | Kết luận theo luật đã ghi |
|---|---|---|---|---|
| 5 | (c) vs AITeamVN 512 | −0,046 / −0,040 / −0,046 | cận trên −0,027 / −0,021 / −0,028 | **kém hơn có ý nghĩa** ở cả ba seed (p Holm ≤ 0,0005 sau khi sửa hiệu chỉnh +1, xem mục "Độ vững"); không tương đương, không đạt "không kém" |
| 6 | (c) vs (b) | +0,051 / +0,061 / +0,052 | cận dưới +0,040 / +0,049 / +0,041 | cấu hình (c) tốt nhất hơn cấu hình (b) tốt nhất, có ý nghĩa ở cả ba seed (p Holm ≤ 0,0005); hai cấu hình còn khác lr và skip-top, phần riêng của chưng cất: xem "Đối chứng chưng cất cùng cấu hình" (+0,032 / +0,034 / +0,045) |

So với dự đoán đã khoá: (5) **sai** — dự đoán "không kém ở cả ba seed", thực tế kém 0,040–0,046; (6) **đúng**. Bản gộp trùng cùng kết luận. Nhận xét: trên test AITeamVN 512 đạt 0,832 (dev 0,784), còn trò chỉ 0,785–0,792 (dev 0,802–0,805): khoảng cách dev không giữ được trên test, nên kết quả dev của G ("không kém") là lạc quan. Khi cả hai cùng đọc MaxP 512 (thầy AITeamVN MaxP 512, 0,8542), khoảng cách còn lớn hơn: G (c) − AITeamVN MaxP 512 = −0,068 / −0,062 / −0,069 trên test (họ 5 so với mốc 512 token của RQ1 là −0,046 / −0,040 / −0,046); recall@30 của trò vẫn cao hơn baseline (0,977–0,982 so với 0,962) nhờ MaxP. Tốc độ (dev, đo ở lượt G đầu) không đổi: CPU int8 21 ms so với 60 ms (AITeamVN int8) / 226 ms (FP32); độ chính xác int8 của e5 (c) chưa từng đo, nên 21 ms không có nDCG đi kèm.

Phần Kaggle (họ 1–4 và F) có ở mục ngay dưới. Model G (6 checkpoint FP16) nằm ngoài repo (`zalo-rq2-out/test-g/`); ba model (c) đã công bố ở [EroEroz/zalo-legal-e5small-distill](https://huggingface.co/EroEroz/zalo-legal-e5small-distill). Báo cáo của G: [`results/test-g/`](results/test-g/).

## Kết quả test — phần Kaggle (họ 1–4, F; kernel `zalo-rq2-test` v2, T4, xong 2026-12-14 14:10) và kết luận chung

Báo cáo gộp chính thức (Holm theo seed trên họ 1–6): `final_test.py merge` → [`results/test-merged/test_report.{md,json}`](results/test-merged/) (chỉ báo cáo; file xếp hạng từng câu không nằm trong repo).

| Dòng (test 788) | nDCG@10 | FE@5 | hit@1 | recall@30 | gộp trùng |
|---|---|---|---|---|---|
| `aiteam` gốc 512 (baseline) | 0,8320 | 715 | 0,708 | 0,962 | 0,8411 |
| `aiteam` FT s42 / s43 / s44 | 0,8003 / 0,8086 / 0,8087 | 690 / 702 / 703 | 0,660 / 0,676 / 0,673 | 0,964 | 0,810 / 0,818 / 0,818 |
| `bgem3` gốc | 0,7122 | 640 | 0,536 | 0,942 | 0,7197 |
| `bgem3` FT s42 / s43 / s44 | 0,7686 / 0,7491 / 0,7741 | 689 / 670 / 688 | 0,605 / 0,586 / 0,619 | 0,959 / 0,952 / 0,954 | 0,777 / 0,757 / 0,782 |
| C: `aiteam` gốc, câu hỏi int8 CPU | 0,8255 | 714 | 0,699 | 0,964 | 0,8344 |
| F: `aiteam` MaxP 512 (phụ) | 0,8536 | 745 | 0,716 | 0,986 | 0,8628 |
| F: `aiteam` 2.048 token (phụ) | 0,8720 | 741 | 0,764 | 0,981 | 0,8813 |

| Họ | So sánh | Hiệu nDCG@10 (s42 / s43 / s44) [CI95 xấu nhất] | Dự đoán đã khoá | Kết quả |
|---|---|---|---|---|
| 1 | `aiteam` FT vs gốc | −0,032 / −0,024 / −0,023 [−0,044; −0,012] | tương đương | **Sai**: FT **kém hơn** có ý nghĩa ở cả ba seed (p Holm < 0,001) |
| 2 | `bgem3` FT vs gốc | +0,056 / +0,037 / +0,062 | FT hơn | **Đúng** (cả ba seed) |
| 3 | `bgem3` FT vs `aiteam` gốc | −0,063 / −0,083 / −0,058 | kém hơn | **Đúng** |
| 4 | int8 vs `aiteam` gốc | −0,0065, CI90 [−0,013; +0,001] | tương đương | **Đúng** (TOST ±0,03 đạt) |
| 5 | G (c) vs `aiteam` 512 | −0,046 / −0,040 / −0,046 | không kém | **Sai**: kém hơn |
| 6 | G (c) vs G (b) | +0,051 / +0,061 / +0,052 | (c) hơn | **Đúng** |
| F | đọc dài vs 512 (mô tả) | MaxP +0,022 [+0,010; +0,035]; 2.048 +0,040 [+0,030; +0,051] | tăng | **Đúng** (mức tăng nhỏ hơn trên dev, ở đó là +0,05 và +0,06) |

**Kết luận RQ2 (test)** (tách dòng 25/12, nội dung giữ nguyên):

1. **Fine-tune.** Fine-tune trên 2.153 câu **làm AITeamVN kém đi** khoảng 0,02–0,03 nDCG@10 trên cả tập test, nhưng mức kém này **gần như toàn bộ đến từ 206 câu thuộc Nghị định 100/2019/NĐ-CP** (−0,12 đến −0,15 trên nhóm đó); bỏ nhóm này thì fine-tune hơn nhẹ (+0,009 đến +0,012), và khi bootstrap theo cụm điều luật thì CI95 chứa 0, nên "kém hơn" **không vững** (mục "Độ vững của kết quả test" bên dưới). Dev không thấy được vì dev chỉ có 23/240 câu Nghị định này (test 206/788). Kết luận này chỉ nói được cho cấu hình đã chạy (512 token, skip-top 0): skip-top > 0 không được chạy vì luật dừng viết trước đã dừng grid. Nguyên nhân chưa xác định (có một tương quan với hard negative, xem mục "Độ vững"): bản gốc cũng đọc 512 token, nên không thể quy riêng cho việc cắt 512. Fine-tune chỉ có ích cho model chưa được tune miền này (bge-m3 +0,04–0,06), và vẫn không đuổi kịp AITeamVN.
2. **Tốc độ.** Không cần train: int8 phía câu hỏi giữ độ chính xác (tương đương) và nhanh hơn 3,9 lần trên CPU (225 → 57 ms, bảng đo cùng một máy).
3. **Model nhỏ.** Model nhỏ chưng cất (e5 (c), FP32 28,4 ms) nhanh hơn 7,9 lần so với AITeamVN FP32 trên CPU, nhưng chỉ nhanh hơn 2,0 lần so với AITeamVN int8 (57,2 ms; 2,7 lần nếu cả hai đều int8, 21,3 ms). Nó kém AITeamVN 0,04 nDCG@10 (0,062–0,069 nếu cả hai cùng đọc MaxP). So với cùng model chỉ fine-tune ở cùng lr và skip-top, riêng phần chưng cất thêm +0,032 đến +0,045 (đối chứng 17/12; so với cấu hình (b) tốt nhất là +0,05–0,06, phần chênh do lr và skip-top).
4. **Phát hiện phụ lớn nhất.** Cấu hình 512 token làm yếu AITeamVN: đọc 2.048 token tăng +0,040 trên test (+0,061 trên dev) mà không tốn thêm thời gian mỗi câu.

Kernel đo độ trễ `zalo-rq2-latency` lỗi `FileNotFoundError: '/kaggle/working/latency/aiteam-base_cuda.json'` (thiếu thư mục đầu ra; không sửa; số tốc độ dùng bảng "Thời gian: đo trên cùng một máy").

## Phân tích thêm (2026-12-16, sau khi đã mở test): G (c) + BM25 (hybrid RRF)

Câu hỏi: BM25 có bù được phần model nhỏ kém AITeamVN không? Không train lại; [`hybrid_g.py`](hybrid_g.py) gộp xếp hạng G đã lưu (top 100, MaxP 512, epoch 3) với BM25 của RQ1 bằng `fusion.rrf_rank` (k = 60), chấm bằng `score.py`. Chạy trên dev trước; test chỉ mở nếu dev thấy lợi.

| Dev (240) | s42 | s43 | s44 |
|---|---|---|---|
| G (c) dense | 0,8024 | 0,8021 | 0,8052 |
| G (c) + BM25 | 0,7706 | 0,7692 | 0,7667 |
| Hiệu so với G dense [CI95] | −0,032 [−0,065; 0,000] | −0,033 [−0,066; −0,001] | −0,039 [−0,070; −0,007] |
| hit@1 hybrid/dense (McNemar p) | 16/32 (0,029) | 15/31 (0,026) | 12/31 (0,005) |

FE@5 gần như không đổi (211–212 so với 211–214). BM25 (cài đặt Python thuần của RQ1) đo được khoảng 294 ms/câu trên CPU máy cá nhân; số này chia đều cả bước dựng chỉ mục cho 240 câu, nên thời gian tìm thật mỗi câu thấp hơn, và không đo cùng máy với G. Chưa đo pipeline hybrid hoàn chỉnh hay bản BM25 tối ưu. Kết luận: BM25 **làm G kém đi** trên dev (cùng hướng với AITeamVN: hybrid 0,735 so với dense 0,783), chủ yếu đẩy điều đúng khỏi hạng 1. Lúc đó không mở test cho phần này; về sau RRF vẫn được chấm trên test cùng lượt với H1 (bảng test bên dưới). Giới hạn: danh sách dense chỉ có top 100 (RQ1 gộp toàn bộ xếp hạng); phần bị cắt nhiều nhất 1/161 điểm RRF, không đảo được kết luận này. Kết quả: `zalo-rq2-out/hybrid-g/dev/` (ngoài repo); lượt chạy lại ngày 18/12 ở [`results/posthoc-g/hybrid/dev/`](results/posthoc-g/hybrid/dev/), nDCG@10 của RRF là 0,7685 / 0,7686 / 0,7673.

### Kết quả dev thêm: cộng có trọng số, và dự đoán ghi trước khi mở test (2026-12-16)

RRF chia đều tiếng nói giữa BM25 và G nên kéo G xuống. Thử cách thứ hai (`hybrid_g.py --weights`): điểm = w × BM25 + (1 − w) × G, mỗi bên min-max về 0–1 trên top 100 của chính nó, điều thiếu ở một bên tính 0 ở bên đó.

| Dev (240), nDCG@10 | s42 | s43 | s44 |
|---|---|---|---|
| G (c) dense | 0,7992 | 0,8014 | 0,8049 |
| RRF | 0,7685 | 0,7686 | 0,7673 |
| w = 0,1 | 0,8071 | 0,8123 | 0,8155 |
| w = 0,2 | 0,8218 | 0,8178 | 0,8143 |
| **w = 0,3** | **0,8223** | **0,8171** | **0,8207** |
| w = 0,5 | 0,8056 | 0,8059 | 0,8059 |

Trung bình ba seed: w 0,1 0,8116; 0,2 0,8179; **0,3 0,8200**; 0,5 0,8058, nên chọn w = 0,3 (s43 riêng thì 0,2 cao hơn 0,3 0,0007). Dense G ở đây là ba model (c) công bố trên Hugging Face, mã hoá lại trên Colab T4 với đủ 100 điểm mỗi câu (`g_runs_full.py`); dev lệch số A100 tối đa 0,003. w được chọn trên chính dev này nên số dev lạc quan.

**Khoá trước khi mở test (phân tích thêm, chỉ mô tả, không thuộc họ 1–6, không Holm):**
- H1. `w = 0,3` (chọn trên dev theo trung bình ba seed). Dự đoán: trên test, hybrid hơn G (c) dense +0,005 đến +0,02 nDCG@10 ở cả ba seed, và **vẫn kém** AITeamVN 512 (0,832) ở cả ba seed. recall@30 không tăng.
- H2. `a_base` (e5-small gốc, MaxP 512) trên test, một lần (model không train nên không có seed). Dự đoán: thấp hơn G (c) từ 0,07 trở lên (dev: 0,700 so với 0,802).
- Chạy: Colab, `posthoc_test_g.py` (a_base) trên test 788 câu; H1: `g_runs_full.py` (mã hoá lại G (c) trên dev và test, lưu đủ 100 điểm) rồi `hybrid_g.py --weights` (driver: [`colab/h1/`](colab/h1/)).

### Kết quả test của phần phân tích thêm (Colab T4, 2026-12-16)

Lần chạy Colab đầu dừng trước khi chấm (thiếu thư mục cache, `b820ea4`), chưa tính điểm nào. Kết quả: [`results/posthoc-g/`](results/posthoc-g/).

**H1 đã được chấm trên test hai lần** (ghi rõ 25/12/2026).
- **Lần đầu, 16/12** (commit `21de4c29`): w = 0,3 hơn G dense +0,003 / −0,001 / +0,008, tức dự đoán H1 "hơn +0,005 đến +0,02 ở cả ba seed" **sai**. Lần này file G đã lưu chỉ có điểm của 5 điều đầu mỗi câu, nên phép cộng có trọng số tính sai.
- **Lần hai, 18/12** (commit `3d961660`): mã hoá lại G (c), lưu đủ 100 điểm mỗi câu, chọn lại w trên dev (vẫn là 0,3), rồi chấm lại test. Các dòng G dense, RRF và w = 0,3 dưới đây là của lần này.

Vì vậy kết quả "Đúng" của H1 có được sau khi đã xem điểm test của lần đầu.

| Test (788), nDCG@10 | s42 | s43 | s44 |
|---|---|---|---|
| e5-small gốc (`a_base`, không seed) | 0,701 | | |
| G (c) dense | 0,786 | 0,791 | 0,784 |
| G (c) + BM25 RRF | 0,759 | 0,757 | 0,757 |
| G (c) + BM25 w = 0,3 | 0,803 | 0,805 | 0,802 |
| AITeamVN 512 | 0,832 | | |

| So sánh (test) | s42 | s43 | s44 | Dự đoán | Kết quả |
|---|---|---|---|---|---|
| H2: G (c) − e5-small gốc | +0,085 [+0,067; +0,102] | +0,091 [+0,073; +0,109] | +0,085 [+0,067; +0,101] | ≥ 0,07 | **Đúng** |
| H1: w 0,3 − G dense | +0,017 [+0,006; +0,027] | +0,014 [+0,004; +0,024] | +0,018 [+0,007; +0,028] | +0,005 đến +0,02, cả ba seed | **Đúng** |
| H1: w 0,3 − AITeamVN 512 | −0,029 | −0,027 | −0,030 | vẫn kém | **Đúng** |
| RRF − G dense (không dự đoán) | −0,027 | −0,034 | −0,027 | – | kém, như trên dev |

recall@30: w 0,3 tăng nhẹ (0,979/0,977/0,982 → 0,987/0,984/0,984; dự đoán "không tăng" sai); RRF cũng tăng nhẹ (→ 0,985/0,985/0,984; tương đương 1–6 câu trên 788), nhưng trên dev không tăng (0,956/0,952/0,952 so với 0,956/0,965/0,954), nên không dùng làm căn cứ chọn RRF. BM25 trên CPU Colab: 571–597 ms/câu (cùng cách đo như dev: gồm cả dựng chỉ mục, Python thuần; không so trực tiếp với số độ trễ của G).

Kết luận: BM25 **không** bù được phần G kém AITeamVN: cộng có trọng số giúp G +0,014 đến +0,018 trên test, nhưng vẫn kém AITeamVN 512 khoảng 0,03, và đổi lại thêm khoảng 500–600 ms BM25 mỗi câu trên CPU. Mức tăng chủ yếu nằm ở 206 câu Nghị định 100: bỏ nhóm này còn +0,002 đến +0,006, CI95 chứa 0 (xem mục độ vững). Train + chưng cất là phần làm e5-small tốt lên: +0,085 đến +0,091 so với bản gốc trên test.

## Thời gian: đo trên cùng một máy (2026-12-16)

Một phiên Colab duy nhất: GPU NVIDIA L4, CPU Intel Xeon 2,2 GHz (12 nhân), torch 2.14.1, sentence-transformers 5.7.0. [`latency_all.py`](latency_all.py), mỗi cấu hình một tiến trình riêng. Chỉ bấm giờ, không chấm điểm, không dùng câu test: 103 câu dev, 3 câu khởi động, 100 câu tính giờ, từng câu một. ms/câu = mã hoá câu hỏi + tìm top 100 (cosine với ma trận kho, MaxP thêm bước lấy max theo điều), trung vị. Model fine-tune lấy seed 42 (seed không đổi kiến trúc). Bảng này **thay cho mọi số thời gian ở các mục trên** (các mục đó đo trên nhiều máy khác nhau). Kết quả: [`results/latency-all/`](results/latency-all/latency_all.md).

| Cấu hình | GPU L4 FP16 | CPU FP32 4 luồng | CPU FP32 1 luồng | CPU int8 4 / 1 luồng | Mã hoá cả kho (GPU, s) | Kho FP16 | Tham số | Nạp model (CPU, s) |
|---|---|---|---|---|---|---|---|---|
| AITeamVN gốc 512 (baseline) | 22,6 ms | 224,9 ms | 479,6 ms | **57,2 / 113,0 ms** | 349 | 120 MB | 568M | 8,3 |
| AITeamVN fine-tune | 23,4 | 222,0 | 456,2 | – | 352 | 120 MB | 568M | 8,0 |
| bge-m3 gốc | 23,6 | 222,3 | 459,2 | – | 350 | 120 MB | 568M | 9,0 |
| bge-m3 fine-tune | 22,9 | 221,1 | 454,4 | – | 351 | 120 MB | 568M | 8,1 |
| AITeamVN MaxP 512 | 22,4 | 228,7 | 487,1 | – | 631 | 170 MB | 568M | 7,1 |
| AITeamVN 1.024 token | 22,7 | 223,0 | 476,0 | – | 443 | 120 MB | 568M | 8,2 |
| AITeamVN 2.048 token | 22,8 | 225,2 | 478,7 | – | 496 | 120 MB | 568M | 8,4 |
| e5-small gốc (MaxP) | 12,1 | 28,3 | 49,3 | – | 103 | 64 MB | 118M | 8,3 |
| e5-small fine-tune (b) | 12,2 | 28,5 | 49,0 | – | 103 | 64 MB | 118M | 6,2 |
| **e5-small chưng cất (c)** | **11,9** | **28,4** | **50,1** | **21,3 / 34,8** | 103 | 64 MB | 118M | 6,2 |

BM25 (cài đặt Python của RQ1, CPU): dựng chỉ mục 11,6 s (một lần), tìm **502,9 ms/câu**, RAM 1,9 GB. Gộp với e5 (c) mỗi câu: RRF 65,2 ms (`rrf_rank` duyệt và sắp toàn bộ danh sách BM25 có điểm > 0), cộng có trọng số 0,24 ms (chỉ top 100 mỗi bên). Tổng một câu hybrid trên CPU 4 luồng khoảng 28 + 503 + 65 ≈ **596 ms** (RRF) hoặc ≈ **532 ms** (cộng có trọng số), cộng các trung vị nên chỉ là ước lượng.

Đọc bảng:
- Fine-tune **không đổi tốc độ** (cùng kiến trúc): mọi model 568M đều khoảng 22–24 ms trên GPU và 221–229 ms trên CPU 4 luồng.
- Đọc dài **không đổi tốc độ mỗi câu** (câu hỏi ngắn, một vector mỗi điều); chỉ dựng kho lâu hơn: 1.024 token +27%, 2.048 token +42%, MaxP 512 +81% và kho lớn hơn 42%.
- int8 phía câu hỏi: AITeamVN trên CPU 225 → 57 ms (nhanh 3,9 lần).
- Model nhỏ e5 (c): CPU 28 ms, nhanh 7,9 lần so với AITeamVN FP32 (cùng FP32) và 2,0 lần so với AITeamVN int8 (e5 FP32 so với AITeamVN int8); int8 với int8 là 21,3 so với 57,2 ms, 2,7 lần. Dựng kho nhanh 3,4 lần. Kho 64 MB so với 120 MB: bằng 53%, tức nhỏ hơn 1,9 lần (không phải nhỏ hơn một nửa). Độ chính xác int8 của e5 (c) chưa từng đo (họ 4 chỉ có AITeamVN), nên 21,3 ms không có nDCG đi kèm; số an toàn để báo cùng nDCG là FP32 28,4 ms.
- BM25 tốn gấp khoảng 18 lần chính e5 (c) trên CPU, nên hybrid làm mất lợi thế tốc độ của model nhỏ.

Giới hạn: thời gian nạp model lần đầu trên GPU có cả tải model (25–26 s cho model gốc tải lần đầu), nên cột nạp dùng số CPU (lúc đó model đã có trong cache). RAM đỉnh ở `latency-all/*_cpu.json` gồm cả bước tách cửa sổ MaxP và bản int8 (dòng AITeamVN 512 và e5 (c)), nên không so trực tiếp giữa các dòng. Các dòng không-MaxP cũng đi qua cùng hàm tìm như MaxP (thêm bước lấy max trên chỉ số đơn vị, dưới 0,3 ms) để mọi dòng dùng chung một đoạn code. Mục "Đo độ trễ lại cho sạch" ở trên: kernel Kaggle lỗi (`FileNotFoundError` vì thiếu thư mục đầu ra `/kaggle/working/latency/`) và không được sửa; bảng này thay cho nó.

## Độ vững của kết quả test (2026-12-16, sau khi đã mở test)

Kiểm theo gợi ý của một bản rà soát bên ngoài. Không chạy model: chấm lại các file xếp hạng test đã lưu bằng `eval/score.py` (nDCG@10 từng câu), [`robust_test.py`](robust_test.py). Lý do: 788 câu test không độc lập. Gom các câu có chung ít nhất một điều đúng (bắc cầu) được **442 cụm**; cụm lớn nhất 83 câu (Điều 5 Nghị định 100/2019/NĐ-CP); bốn cụm lớn nhất đều thuộc Nghị định này, tổng **206/788 câu (26,1%)**, so với 23/240 ở dev (9,6%) và 183/2.153 ở train (8,5%). Điều 5 và Điều 6 của Nghị định dài 4.150 và 3.308 token (tokenizer AITeamVN).

Mỗi phép so: CI95 bootstrap theo câu (như các bảng trên), CI95 bootstrap theo cụm (lấy lại cả cụm, 10.000 lần, seed 42, như `rq3/results/cluster_sensitivity.py`), hiệu khi bỏ cụm lớn nhất, hiệu khi bỏ cả 206 câu Nghị định 100 (CI95 bootstrap theo câu trên 582 câu còn lại). Kết quả đầy đủ: [`results/robust-test/`](results/robust-test/robust_test.md); H1 ở [`results/posthoc-g/hybrid/robust/`](results/posthoc-g/hybrid/robust/robust_test.md), H3 ở [`results/ctrl-g/robust/`](results/ctrl-g/robust/robust_test.md).

| Họ | So sánh | Hiệu (s42 / s43 / s44) | CI95 theo cụm chứa 0? | Bỏ Nghị định 100 | Còn vững? |
|---|---|---|---|---|---|
| 1 | `aiteam` FT − gốc | −0,032 / −0,024 / −0,023 | **có**, cả ba seed | **+0,009 / +0,011 / +0,012** (s43, s44 CI95 > 0) | **không** |
| 2 | `bgem3` FT − gốc | +0,056 / +0,037 / +0,062 | không | +0,070 / +0,067 / +0,072 | có |
| 3 | `bgem3` FT − `aiteam` gốc | −0,063 / −0,083 / −0,058 | không | −0,023 / −0,026 / −0,022 | có |
| 4 | int8 − `aiteam` gốc | −0,0065 | CI95 cụm [−0,015; +0,001], trong ±0,03 | −0,011 [−0,020; −0,002], trong ±0,03 | có (tương đương) |
| 5 | G (c) − `aiteam` 512 | −0,046 / −0,040 / −0,046 | **có**, cả ba seed | −0,031 / −0,024 / −0,033 (CI95 < 0) | kém hơn vẫn đúng khi bỏ Nghị định, nhưng yếu hơn khi tính theo cụm |
| 6 | G (c) − G (b) | +0,051 / +0,061 / +0,052 | không | +0,028 / +0,033 / +0,023 | có |
| F | MaxP 512 − 512 | +0,022 | **có** | +0,013 [+0,005; +0,022] | một phần |
| F | 2.048 − 512 | +0,040 | không | +0,013 [+0,004; +0,022] | có |
| H1 | w 0,3 − G dense | +0,017 / +0,014 / +0,018 | s43 (CI95 cụm [−0,001; +0,027]) | +0,006 / +0,002 / +0,005 (CI95 chứa 0) | **không** |
| H2 | G (c) − e5-small gốc | +0,085 / +0,091 / +0,085 | không | +0,097 / +0,104 / +0,095 | có |

Trên riêng 206 câu Nghị định 100: `aiteam` FT − gốc −0,146 / −0,120 / −0,124; G (c) − `aiteam` 512 khoảng −0,085; đọc 2.048 − 512 +0,117. Tức là Nghị định này kéo mạnh cả kết luận họ 1 lẫn mức lợi của đọc dài.

**Gom cụm theo văn bản luật (bổ sung 17/12, sau khi đã mở test).** Gom theo điều (442 cụm) vẫn tách các điều của cùng một văn bản thành cụm riêng. Gom theo văn bản luật cho **281 cụm**, cụm lớn nhất 206 câu (Nghị định 100 = 26,1% dữ liệu trong một cụm). CI95 bootstrap theo cụm (cùng cách, 10.000 lần):

| Họ | Hiệu s42 / s43 / s44 | CI95 442 cụm (điều) chứa 0? | CI95 281 cụm (văn bản), s42 / s43 / s44 | Chứa 0? |
|---|---|---|---|---|
| 1 `aiteam` FT − gốc | −0,032 / −0,024 / −0,023 | có | [−0,076; +0,016] / [−0,061; +0,018] / [−0,062; +0,020] | có |
| 2 `bgem3` FT − gốc | +0,056 / +0,037 / +0,062 | không | [+0,037; +0,087] / [+0,002; +0,086] / [+0,044; +0,091] | không (s43 sát 0) |
| 3 `bgem3` FT − `aiteam` | −0,063 / −0,083 / −0,058 | không | [−0,108; −0,011] / [−0,146; −0,013] / [−0,098; −0,008] | không |
| 4 int8 − `aiteam` | −0,0065 | CI95 [−0,015; +0,001] | CI95 [−0,019; +0,001]; CI90 [−0,017; −0,0001] | trong ±0,03 |
| 5 G (c) − `aiteam` 512 | −0,046 / −0,040 / −0,046 | **có** | [−0,067; −0,013] / [−0,062; −0,006] / [−0,067; −0,015] | **không** (< 0) |
| 6 G (c) − G (b) | +0,051 / +0,061 / +0,052 | không | [+0,017; +0,076] / [+0,022; +0,092] / [+0,012; +0,085] | không |
| F MaxP 512 − 512 | +0,022 | có | [+0,007; +0,033] | không |
| F 2.048 − 512 | +0,040 | không | [+0,006; +0,070] | không |
| H2 G (c) − e5-small gốc | +0,085 / +0,091 / +0,085 | không | [+0,067; +0,115] / [+0,071; +0,122] / [+0,067; +0,113] | không |
| H3 (c) − `b_m` | +0,032 / +0,034 / +0,045 | không | [+0,010; +0,047] / [+0,013; +0,046] / [+0,013; +0,068] | không |

Họ 5: CI95 chứa 0 khi gom 442 cụm nhưng không chứa 0 khi gom 281 cụm. Họ 1: chứa 0 ở cả hai cách. Vì Nghị định 100 là một cụm chiếm 26% (281 cụm) hoặc bốn cụm lớn nhất chiếm 26% (442 cụm), cả hai cách gom đều không ổn định; báo cả hai và không dựa riêng vào cách nào.

**Hard negative và Nghị định 100 (phân tích thêm sau khi mở test, 17/12; tương quan, chưa chứng minh nguyên nhân).** Giả thuyết trước đó (Điều 5 và Điều 6 lẫn nhau sau fine-tune) không được số liệu ủng hộ: nhầm giữa Điều 5 và Điều 6 giảm từ 9 xuống 2 câu. Quan sát khác: chia dữ liệu theo điều nên điều đúng của test không bao giờ là điều đúng trong train, nhưng `mine.py` đào negative trên toàn kho, nên chúng vẫn xuất hiện làm negative. Với AITeamVN, 121/447 điều đúng của test từng là negative khi train (277 lượt), liên quan 368/788 câu test.

| Điều (Nghị định 100) | Số câu test | Lượt làm negative | Lượt làm điều đúng | nDCG@10 gốc | FT − gốc (trung bình 3 seed) |
|---|---:|---:|---:|---:|---:|
| 5 | 83 | 41 | 0 | 0,928 | −0,143 |
| 6 | 73 | 22 | 0 | 0,744 | −0,179 |
| 23 | 13 | 30 | 0 | 0,905 | −0,247 |
| 15 | 30 | 2 | 0 | 0,205 | +0,046 |

Ba điều 5, 6, 23 (bị dùng làm negative 41, 22, 30 lần, chưa lần nào làm điều đúng) chiếm nhiều hơn toàn bộ mức giảm của họ 1. Sau fine-tune, số câu Nghị định 100 sai ở hạng 1 tăng từ 76 lên 113–121; số lần hạng 1 là một điều từng là điều đúng trong train tăng từ 14 lên 42–50. Đây là **tương quan trên vài điều, không phải nguyên nhân đã chứng minh**: ngoài Nghị định 100, câu có điều đúng từng làm negative không tụt (+0,016), và Điều 15 vốn thấp nên khó giảm thêm. Muốn kết luận phải train lại, bỏ các điều này khỏi negative; chưa làm.

Ghi chú khác từ cùng lượt rà soát:
- Số lần lặp: bootstrap trong `eval/score.py` là 2.000 lần, trong `robust_test.py` là 10.000 lần, nên cùng một CI có thể lệch ở chữ số thứ ba (cận dưới CI95 của H3 s42: +0,0196 với 2.000 lần, +0,0193 với 10.000 lần).
- p hoán vị: `eval/score.py` (dòng 114) dùng 10.000 hoán vị và không cộng 1 vào tử và mẫu, nên p = 0 thực ra là p < 1/10.000. Sau khi cộng 1, p nhỏ nhất của một phép so là khoảng 0,0001 và p Holm lớn nhất ở các dòng đó vẫn ≤ 0,0005. Các chỗ trước đây ghi p = 0 hoặc p < 0,0001 nay ghi p ≤ 0,0005 (đã Holm) hoặc p ≤ 0,0001 (chưa Holm). Không sửa `eval/score.py` (dùng chung).
- Holm trong `final_test.py` chia nhóm theo seed nên họ 4 (không có seed) đứng riêng một nhóm cỡ 1. Kết luận họ 4 dựa trên TOST (CI90), không dựa vào p, nên không đổi.
- `eval/score.py` dùng chung code chỉ số với RQ1: `mrr@5`/`ndcg@5` chia hạng khi hoà điểm, còn `hit@1`/`mrr@10`/`ndcg@10` phá hoà theo thứ tự danh sách, nên đôi khi MRR@5 > MRR@10. Mọi kết luận RQ2 dựa trên nDCG@10, không dùng chỉ số @5.
- Khi đo thời gian trên GPU, ma trận vector ngẫu nhiên để float32 (không đổi sang FP16): làm số tìm kiếm trên GPU chậm hơn thực tế chút ít (dưới 1 ms), không đổi kết luận.

## Đối chứng chưng cất cùng cấu hình (ghi 2026-12-17, TRƯỚC khi chạy)

Lý do (bản phân công rà soát 17/12): G (c) và G (b) khác nhau ba chỗ (chưng cất, lr 5e-5 so với 2e-5, skip-top 2 so với 0), nên họ 6 (+0,051 / +0,061 / +0,052 trên test) chỉ cho biết **cấu hình (c) tốt nhất hơn cấu hình (b) tốt nhất**, chưa tách được phần của chưng cất. Bằng chứng một phần có sẵn: grid dev seed 42 cùng lr 5e-5, skip 0: (b) 0,7715, (c) trọng số 1 0,8006 (+0,029).

Chạy: `small_g.py --rows skip --cells b:5e-5 --skip-top 2 --no-latency --test-root ...`, seed 42/43/44, Colab. Cùng dữ liệu train, cùng cửa sổ MaxP, cùng 4 negative đầu như nhánh MNRL của (c) (cùng `skip-top 2`), cùng luật chọn epoch trên dev; chỉ bỏ phần chưng cất. Gọi là `b_m` (b khớp cấu hình). (c) không train lại: dùng run test đã có (`test-g/s4x_c/test/`). Đây là lần chấm test thứ ba của G (sau lần test khoá và phần phân tích thêm 16/12), chỉ mô tả, không thuộc họ 1–6.

Dự đoán (khoá tại đây):
- H3. (c) − `b_m` trên test dương ở cả ba seed, trong khoảng +0,015 đến +0,05 nDCG@10 (tức nhỏ hơn hoặc bằng mức họ 6), CI95 theo câu không chứa 0 ở ít nhất hai seed.
- `b_m` trên dev không hơn (b) lr 2e-5 skip 0 (0,773 / 0,778 / 0,780) quá 0,01.
Báo thêm: CI95 theo cụm và hiệu khi bỏ Nghị định 100 (`robust_test.py`).

### Kết quả đối chứng chưng cất (Colab L4, 2026-12-17)

Lần gửi đầu mất kết nối trước khi script chạy (máy Colab chưa tạo dữ liệu, chưa chấm gì); chạy lại trên cùng máy, script chạy nền trên Colab. Kết quả: [`results/ctrl-g/`](results/ctrl-g/test_report.md); 3 model FP16 nằm ngoài repo (`zalo-rq2-out/ctrl-g/`).

| | s42 | s43 | s44 |
|---|---|---|---|
| `b_m` epoch chọn trên dev | ep3 | ep3 | ep4 |
| `b_m` dev nDCG@10 | 0,7906 | 0,7930 | 0,7849 |
| (b) lr 2e-5 skip 0, dev (bản train lại, cùng bản với (b) test) | 0,7724 | 0,7759 | 0,7744 |
| `b_m` − (b) trên dev | +0,0182 | +0,0171 | +0,0105 |
| (c) dev | 0,8024 | 0,8021 | 0,8052 |
| `b_m` test | 0,7536 | 0,7581 | 0,7402 |
| (b) test | 0,7353 | 0,7312 | 0,7331 |
| (c) test | 0,7859 | 0,7918 | 0,7853 |
| **(c) − `b_m` test** | **+0,0323** | **+0,0337** | **+0,0451** |
| CI95 theo câu | [+0,019; +0,045] | [+0,021; +0,047] | [+0,032; +0,059] |
| CI95 theo cụm | [+0,004; +0,056] | [+0,011; +0,054] | [+0,015; +0,074] |
| Bỏ Nghị định 100 [CI95] | +0,020 [+0,007; +0,034] | +0,025 [+0,012; +0,038] | +0,025 [+0,012; +0,039] |
| p hoán vị (chưa Holm; 10.000 hoán vị) | ≤ 0,0001 | ≤ 0,0001 | ≤ 0,0001 |

So với dự đoán:
- H3 (c − `b_m` dương ở cả ba seed, trong +0,015 đến +0,05, CI95 không chứa 0 ở ít nhất hai seed): **đúng**; còn vững khi tính theo cụm và khi bỏ Nghị định 100.
- `b_m` trên dev không hơn (b) quá 0,01: **sai ở cả ba seed** (+0,018 / +0,017 / +0,0105, so với (b) train lại, đúng bản đã chấm test). Bản trước của bảng so với (b) train lần đầu (dev 0,7727 / 0,7779 / 0,7800), cho +0,018 / +0,015 / +0,005, tức sai ở hai seed; bản đó không phải bản có (b) test nên không dùng. Tức lr 5e-5 + skip-top 2 tự nó cũng giúp nhánh chỉ fine-tune (test +0,018 / +0,027 / +0,007).

Kết luận: mức hơn +0,05–0,06 của họ 6 gồm hai phần: đổi lr và skip-top (khoảng +0,01–0,03) và phần đóng góp của loss chưng cất (**+0,032 đến +0,045**, vững ở mọi cách kiểm). Chú ý `b_m` vẫn dùng thầy để chọn cửa sổ đúng và negative (cùng 4 negative đầu theo thầy MaxP với nhánh MNRL của (c), `small_g.py`, phần tạo ví dụ train), còn phần chưng cất của (c) dùng thêm 3 negative (tổng 7) và nhãn điểm của thầy. Vì vậy +0,032 đến +0,045 là phần của loss chưng cất, không phải của toàn bộ việc dùng thầy; phần chọn cửa sổ và negative bằng thầy có lợi cho cả `b_m`. Câu "chưng cất giúp model nhỏ" đứng vững, với con số riêng là +0,03–0,045.
