# RQ3: fine-tune reranker trên Zalo Legal

**Trạng thái: đóng băng (2026-12-13).** Test đã chạy đúng một lần; không chạy lại, không đổi cấu hình hay siêu tham số. RQ4 (`../rq4/README.md`) dùng nguyên công thức này. Các quyết định cũ đã thay thế: [HISTORY.md](HISTORY.md).

## 1. Câu hỏi và câu trả lời

Trên cùng top-30 của baseline RQ1 (`aiteam`, dense riêng, 512 token), test 788 câu, metric chính nDCG@10:

| Câu hỏi | Trả lời | Số chính (test) |
|---|---|---|
| **1. Có nên thêm reranker không?** | **Có.** | `aiteamrr` 512 hơn không rerank +0,020, CI95 [+0,007; +0,034], p Holm 0,016. Tốt nhất: `aiteamrr` 1024 (0,884). |
| **2a. Chưng cất có giúp model nhỏ không?** | **Có**, ở cả 3 seed, cả 512 và MaxP. | Trò hơn `mminilm` công khai +0,08 đến +0,11 và hơn `mminilm` BCE +0,02 đến +0,10 (p Holm < 0,01). |
| **2b. Model nhỏ có thay được reranker lớn không?** | **Chưa đạt tiêu chí tương đương** (TOST ±0,03). | Trò + MaxP (0,840) kém `aiteamrr` 1024 −0,041 đến −0,048, kém `aiteamrr` MaxP −0,026 đến −0,033; CI90 không nằm trong ±0,03 ở seed nào. |
| **Đổi lại được gì?** | Nhanh và nhỏ hơn nhiều. | 225 so với 1258–1555 ms/câu trên T4 (5,6–7 lần); bản cắt từ vựng 25,1M so với 568M tham số, metric bằng hệt bản đầy đủ (top-5 trùng hoàn toàn). |

Câu chốt: *chưng cất đưa model nhỏ tới gần model lớn (kém 0,03–0,05 nDCG@10) với tốc độ gấp khoảng 6 lần và kích thước nhỏ hơn khoảng 23 lần; cần chất lượng tối đa thì dùng `aiteamrr` 1024.*

## 2. Bằng chứng

Các trang Kaggle trong bảng, mã nguồn GitHub và revision dữ liệu Hugging Face đều mở được khi chưa đăng nhập (kiểm ngày 2026-12-13). Đã tải output test v1 bằng Kaggle CLI có đăng nhập và kiểm đủ 21 file xếp hạng cùng 20 file độ trễ.

| Khẳng định | Bằng chứng | Commit |
|---|---|---|
| Bảng test, so sánh Holm, TOST | Kernel [`ltrngnhn/zalo-rq3-test` v1](https://www.kaggle.com/code/ltrngnhn/zalo-rq3-test?scriptVersionId=381923386) (bảng ở cell cuối); bản chép: [results/test-20261213.md](results/test-20261213.md) | 9cdd0a6 |
| Chọn LR 3e-5, SKIP 2 trên dev; số dev | Kernel [`ltrngnhn/zalo-rq3-dev-aiteam-pool` v1](https://www.kaggle.com/code/ltrngnhn/zalo-rq3-dev-aiteam-pool?scriptVersionId=381817780); [results/dev-grid-20261213.md](results/dev-grid-20261213.md) | 12283bf |
| Cấu hình chốt **trước** test | Commit 9cdd0a6 (2026-12-12 19:39 UTC) ghi LR/SKIP và bảng dev trước khi đẩy kernel test | 9cdd0a6 |
| Baseline `aiteam` chọn trên dev (không phải test) | Kernel `letrongnhan/zalo-rq1-dev-selection` v4 (51 cấu hình, dev 240) | a526d0a |
| Train/dev/test không chung điều luật đúng (kể cả bản trùng nội dung) | Kernel `letrongnhan/zalo-leak-audit` | 273a658 |
| Có điều luật trùng nội dung khác ID → bảng gộp trùng | Kernel `letrongnhan/zalo-dup-audit`; mã `../dups.py` | d02bbd8, 583498b |
| Điểm logit thay sigmoid (sigmoid fp16 gây hoà điểm) | Dev pool hybrid: `aiteamrr` có 42/240 câu hoà điểm top-5 khi dùng sigmoid, còn 16 khi dùng logit (kernel `letrongnhan/zalo-rq1-dev-selection` v4 so với các lần chạy sigmoid trước đó) | a526d0a, 273a658 |
| MaxP đưa vào bảng chính | Kernel `letrongnhan/zalo-rq3-maxp` (dev, pool hybrid cũ: +0,06 với mọi model); xác nhận lại trên pool mới ở kernel dev và test | 0793e8b |
| Cắt từ vựng gần như không đổi xếp hạng | Kernel `letrongnhan/zalo-rq3-trim-vocab`, `letrongnhan/zalo-rq3-trim-latin`; test: top-5 trùng 788/788 ở cả 3 seed, toàn bộ xếp hạng trùng 2362/2364 (2 câu đảo hai hạng kề nhau ngoài top-5: seed 43 hạng 12–13, seed 44 hạng 9–10); mọi metric công bố bằng nhau | ae217f7, d711b7f |

Kernel cũ, **không** dùng làm bằng chứng (pool hybrid hoặc code sigmoid, đã thay): `letrongnhan/zalo-rq3-tune-distill-logit` (huỷ giữa chừng), `letrongnhan/zalo-rq3-dev-aiteam-pool` (huỷ khi còn chờ hàng, không có kết quả; chạy lại ở `ltrngnhn`), `letrongnhan/zalo-rq3-cpu-latency`.

Bảy notebook thăm dò cũ dưới tài khoản `letrongnhan` không mở được công khai khi kiểm tra. Sáu notebook có tiền tố `zalo-rq3-` và hậu tố `reranker-dev`, `reranker-dev-lambda`, `maxlen`, `smoke`, `tune-distill`, `tune-distill-2`. Notebook còn lại là `zalo-token-lengths`. Bảng kết quả đóng băng và quy trình tái chấm dùng hai notebook v1 trong bảng trên.

## 3. Thiết lập

- **Dữ liệu:** Zalo Legal ([GreenNode/zalo-ai-legal-text-retrieval-vn](https://huggingface.co/datasets/GreenNode/zalo-ai-legal-text-retrieval-vn/tree/12d76d4d04b94ceada970fcfbe7fec20bfa97389), ghim revision 12d76d4d04b94ceada970fcfbe7fec20bfa97389; 61.425 điều luật). Train/dev tách từ phần train công khai (`../split.py`, dev 240 câu); test = 788 câu test công khai, chỉ chạm một lần.
- **Pool:** top-100 của `aiteam` (`pools.py --dense aiteam --no-bm25`); reranker xếp lại top-30, hạng 31–100 giữ nguyên (để `score.py` tính đủ recall@100). Recall@30 test trung bình 0,962: trần của mọi reranker. Theo câu: 757/788 có đủ điều đúng trong top-30, 2 có một phần, 29 (3,7%) không có điều đúng nào.
- **Model:** `aiteamrr` = AITeamVN/Vietnamese_Reranker (568M), reranker công khai mạnh nhất trên pool này ở dev RQ1. `mminilm` = cross-encoder/mmarco-mMiniLMv2-L12-H384-v1 (118M).
- **Train (`train.py`):** dương = điều luật đúng; âm = lấy mẫu từ top-30, trừ điều đúng, bản trùng nội dung của điều đúng (`../dups.py`) và `--skip-top` hạng đầu; 7 âm mỗi câu, batch 16, tối đa 3 epoch, chọn epoch theo nDCG@10 dev. BCE: chấm từng cặp. Chưng cất: KL giữa softmax điểm trò và softmax **logit** của thầy `aiteamrr` công khai trên cùng nhóm.
- **Chấm (`rerank.py`):** điểm = logit (`activation_fn=Identity`). MaxP: cửa sổ 512 token gối nửa, điểm điều = max các cửa sổ. `--max-len 1024`: đọc dài.
- **Cắt từ vựng (`trim_vocab.py`):** giữ mảnh token xuất hiện trong kho + câu hỏi train/dev; câu hỏi test không dùng để chọn (chi tiết: mục 7).
- **Thống kê (`../eval/score.py`):** hiệu nDCG@10 với CI95 bootstrap ghép cặp (2000 lần, seed 42) và p hoán vị đổi dấu (10.000); McNemar chính xác cho hit@1 và FE@5; Holm trên 25 phép so định trước (2 vs 1; 6 vs 5, 7 vs 5, 7 vs 6, 7 vs 2/4, mỗi seed, mỗi chế độ 512/MaxP). Tương đương: TOST Δ = 0,03, đạt khi CI90 nằm trong ±0,03 ở cả 3 seed. Δ chốt 2026-12-12 trước khi mở test (lý do: nhỏ hơn nửa mức MaxP và đọc dài mang lại trên dev, +0,06).
- **Phần cứng:** Kaggle T4, fp16. ms/câu = trung vị trên 100 câu, mỗi câu một lần gọi 30 cặp.

## 4. Kết quả test (788 câu)

Trung bình 3 seed (42–44) cho dòng có train; từng seed và mọi phép so: [results/test-20261213.md](results/test-20261213.md).

| # | Cấu hình | FE@5 | nDCG@10 | hit@1 | nDCG@10 gộp trùng | ms/câu | Tham số |
|---|---|---:|---:|---:|---:|---:|---:|
| 1 | `aiteam` không rerank | 715 | 0,832 | 0,708 | 0,841 | – | – |
| 2 | `aiteamrr` 512 | 726 | 0,852 | 0,746 | 0,863 | 710 | 568M |
| 3 | `aiteamrr` 1024 | 740 | **0,884** | **0,794** | **0,894** | 1555 | 568M |
| 4 | `aiteamrr` MaxP | **747** | 0,869 | 0,751 | 0,879 | 1258 | 568M |
| 5 | `mminilm` công khai 512 / MaxP | 635 / 685 | 0,704 / 0,753 | 0,529 / 0,567 | 0,713 / 0,761 | 108 / 217 | 118M |
| 6 | `mminilm` BCE 512 / MaxP | 614 / 714 | 0,723 / 0,812 | 0,582 / 0,670 | 0,733 / 0,822 | 108 / 226 | 118M |
| 7 | `mminilm` chưng cất 512 / MaxP | 696 / 731 | 0,807 / 0,840 | 0,673 / 0,704 | 0,817 / 0,850 | 110 / 225 | 118M |
| 7′ | như 7 MaxP, cắt từ vựng | 731 | 0,840 | 0,704 | 0,850 | 225 | **25M** |

Tương đương (TOST ±0,03), trò + MaxP:

| Đối thủ | Seed 42 | Seed 43 | Seed 44 | Kết luận |
|---|---|---|---|---|
| `aiteamrr` 1024 | −0,041 [−0,052; −0,029] | −0,048 [−0,059; −0,036] | −0,042 [−0,054; −0,031] | chưa đạt |
| `aiteamrr` MaxP | −0,026 [−0,036; −0,015] | −0,033 [−0,043; −0,023] | −0,027 [−0,038; −0,018] | chưa đạt |

Ghi chú khi đọc bảng: p hoán vị ghi "0" nghĩa là 0/10.000 lần hoán vị cho hiệu lớn bằng hiệu thật (ước lượng Monte Carlo, không phải p chính xác bằng 0). Ở chế độ 512, `mminilm` BCE tăng nDCG@10 nhưng **giảm** FE@5 so với bản công khai (614 so với 635): xếp được điều đúng đầu tiên lên cao nhưng ít đủ mọi điều cần trong top-5; ở MaxP không có hiện tượng này. Trò + MaxP cao hơn dòng 1 (0,840 so với 0,832; FE@5 731 so với 715) nhưng cặp này không nằm trong họ so sánh định trước, chỉ là mô tả.

## 5. Chọn trên dev (trước test)

Lưới chưng cất (seed 42, dev 240): lr 1e-5 × skip {0, 3}; lr {2e-5, 3e-5} × skip {0, 2, 3, 5}. Quy tắc: nDCG@10 cao nhất ở chế độ 512, hoà thì lr nhỏ hơn rồi skip nhỏ hơn. Chọn **lr 3e-5, skip 2** (0,7929; các ô khác 0,7832–0,7919, tức lưới gần phẳng). Trên dev, trò + MaxP đã kém `aiteamrr` 1024 −0,024 (CI90 [−0,040; −0,008]), nên kết quả test không trái với dev. Số đầy đủ: [results/dev-grid-20261213.md](results/dev-grid-20261213.md).

## 6. Lệch so với kế hoạch và hạn chế

**Lệch so với kế hoạch đã ghi:**
- Bảng chính dự kiến có ms/câu CPU, bộ nhớ GPU, dung lượng file; chỉ báo ms/câu T4 và số tham số (dung lượng file của bản cắt: mục 7). Đo CPU bị bỏ để giữ đóng băng.
- Mục "Dự đoán" không được điền; thứ tự chốt-trước-test chứng minh bằng commit 9cdd0a6 (xem HISTORY.md).
- Thầy chưng cất là `aiteamrr` công khai, không phải model lớn tự fine-tune như kế hoạch đầu (đổi 2026-12-12, trước test; lý do: GPU, và fine-tune lớn chỉ hơn công khai trong mức nhiễu trên dev pool cũ).
- Quyết định đưa MaxP vào bảng chính dựa trên dev pool hybrid cũ; trên pool mới MaxP vẫn tăng nDCG@10 cho mọi model ở cả dev và test.
- Kernel dev và test chạy ở tài khoản `ltrngnhn` vì `letrongnhan` kẹt hàng đợi T4 hơn 4 giờ; cùng mã, cùng commit.

**Hạn chế:**
- Một bộ dữ liệu (luật Việt Nam), một baseline; Trung Lâm và embedding RQ2 thuộc RQ4.
- Trần của top-30: 29/788 câu (3,7%) không có điều đúng nào trong top-30 và 2 câu chỉ có một phần; reranker không cứu được các câu này (recall@30 = 0,962 là trung bình theo câu).
- Lưới siêu tham số chỉ chạy 1 seed trên 240 câu dev; các ô cách nhau ~0,01, trong mức nhiễu.
- Độ trễ đo trên một loại GPU (T4) với batch 30 cặp; không đo CPU.
- Biên Δ = 0,03 do nhóm tự đặt (có lý do ghi trước), không phải chuẩn chung của ngành.

## 7. Nén model trò: cắt từ vựng (`trim_vocab.py`)

**Mảnh từ vựng (token).** Tokenizer cắt câu thành các *mảnh*; model có **bảng từ vựng** mỗi mảnh một dòng 384 số. Tokenizer của `mminilm` (giống XLM-R) có 250.002 mảnh cho 100 ngôn ngữ, nên bảng này chiếm 96M trên 118M tham số.

**Cách làm.** Cắt mảnh kho Zalo (61.425 điều), câu hỏi train và dev; giữ mảnh có xuất hiện, xoá các dòng còn lại. Câu hỏi test không dùng để chọn. Văn bản chỉ gồm mảnh đã giữ thì cắt y như cũ nên điểm y như cũ; mảnh bị xoá được cắt thành mảnh nhỏ hơn còn giữ.

| | Trước | Sau |
|---|---|---|
| Mảnh từ vựng | 250.002 | ~9.400 |
| Tham số | 117,6M | 25,1M (test, theo kho Zalo) / 25,3M (kernel trim-vocab, thêm kho Trung Lâm) |
| File (fp32) | ~449 MB | ~96 MB |
| Xếp hạng | | dev 240/240 giống hệt; test: top-5 trùng 788/788 ở cả 3 seed, toàn bộ xếp hạng trùng 2362/2364 (2 câu đảo hai hạng kề nhau ngoài top-5: seed 43 hạng 12–13, seed 44 hạng 9–10); mọi metric công bố bằng nhau |
| Câu test có mảnh bị xoá | | Zalo 0/788 |

**Cách B, không phụ thuộc kho (`--keep latin`).** Giữ mọi mảnh chữ Latin (gồm tiếng Việt có dấu): 116.097 mảnh, 66,2M tham số, 253 MB, 238/240 xếp hạng dev giống gốc (kernel `letrongnhan/zalo-rq3-trim-latin`). Không vào bảng chính.

Tốc độ không đổi: bảng từ vựng chỉ để tra; tính toán nằm ở 12 lớp transformer (21M tham số). Kỹ thuật theo Abdaoui và cộng sự (2020), *Load What You Need*.

## 8. Chạy lại

**Tái chấm từ output đã lưu (không cần GPU, không chạy lại model):**

```bash
ENV="uv run --project artifacts/trunglam/rq1 --locked --python 3.11 --with pyvi --with huggingface_hub --with pytrec-eval-terrier python"
kaggle kernels output ltrngnhn/zalo-rq3-test/1 -p out/ --file-pattern '^(test-.*\.jsonl|lat-.*\.json)$' --page-size 200
$ENV artifacts/trunglam/rq1/tools/zalo.py /tmp/zalo-test                                    # dữ liệu test, revision ghim
$ENV artifacts/zalo-legal/eval/score.py --dataset-root /tmp/zalo-test --run out/test-7_42-maxp.jsonl --reference out/test-3_aiteamrr-1024.jsonl
```

Tên file: `1_norerank`, `2_aiteamrr`, `3_aiteamrr-1024`, `4_aiteamrr-maxp`, `5_mminilm[-maxp]`, `6_<seed>[-maxp]` (BCE), `7_<seed>[-maxp]` (chưng cất), `7_<seed>_trim-maxp` (cắt từ vựng). Bảng trong [results/test-20261213.md](results/test-20261213.md) dựng lại theo cách này và khớp từng ô với bảng render trong kernel.

**Chạy lại toàn bộ (GPU):** dùng đúng mã đã chạy test, `git checkout 9cdd0a6bb413890abd8dd7e9ebd9d4ebf5901ac0` (notebook Kaggle: `COMMIT = "9cdd0a6bb413890abd8dd7e9ebd9d4ebf5901ac0"`). Bản notebook của kernel test v1 là bản tham chiếu; notebook trong repo giống nó trừ `COMMIT` và `RUN_TEST`.

Trên Kaggle T4: [`notebook/rq3-zalo.ipynb`](notebook/rq3-zalo.ipynb) (điền `COMMIT`, đặt `RUN_TEST = True`; `LR`, `SKIP` đã điền). Cục bộ:

```bash
ENV="uv run --project artifacts/trunglam/rq1 --locked --python 3.11 --with pyvi --with huggingface_hub --with pytrec-eval-terrier python"
R=artifacts/zalo-legal
$ENV $R/rq3/pools.py --dense aiteam --no-bm25 --train-root /tmp/zalo-train --dev-root /tmp/zalo-dev --test-root /tmp/zalo-test --out pools/
$ENV $R/rq3/train.py --pools pools/ --train-root /tmp/zalo-train --dev-root /tmp/zalo-dev --base mminilm --loss distill --teacher aiteamrr \
     --lr 3e-5 --skip-top 2 --seed 42 --out distill42/
$ENV $R/rq3/rerank.py --model distill42/best --pools-file pools/pools-test.jsonl --dataset-root /tmp/zalo-test --maxp --out test-distill42-maxp.jsonl
$ENV $R/rq3/rerank.py --model aiteamrr --pools-file pools/pools-test.jsonl --dataset-root /tmp/zalo-test --max-len 1024 --out test-aiteamrr-1024.jsonl
$ENV $R/eval/score.py --dataset-root /tmp/zalo-test --run test-distill42-maxp.jsonl --reference test-aiteamrr-1024.jsonl
```

Pipeline: `pools.py` → `train.py` → `rerank.py` → `eval/score.py` (`--reference` cho phép so ghép cặp, `--collapse-duplicates` cho bảng gộp trùng). `train.py` không đọc test.
