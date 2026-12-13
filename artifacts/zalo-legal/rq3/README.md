# RQ3: fine-tune reranker trên Zalo Legal

**Câu hỏi** (cập nhật 2026-12-12, sau khi RQ1 chọn baseline `aiteam` trên dev). Trên cùng top-30 của `aiteam` (dense riêng, 512 token):
1. **Có nên thêm reranker không?** So các reranker với baseline không rerank (`aiteam`).
2. **Model nhỏ của mình có thay được reranker lớn không?** So mMiniLM fine-tune / chưng cất (+ MaxP) với `aiteamrr` công khai (reranker công khai mạnh nhất trên pool này ở dev RQ1: nDCG@10 0,805, so với bge-reranker-v2-m3 0,759 và mMiniLM 0,723), bằng hiệu nDCG@10 và ngưỡng tương đương Δ = 0,03 (TOST, xem dưới), kèm tốc độ và kích thước.

Phần "gộp với RQ2" thuộc RQ4 (`../rq4/README.md`).

Quy ước chung (train chỉ trên train, chọn chỉ trên dev, test một lần, không bkai, chấm bằng `eval/score.py`, 3 seed): xem [`../README.md`](../README.md).

## Pipeline

```
pools.py  ->  train.py  ->  rerank.py  ->  eval/score.py
```

1. `pools.py`: một lần cho cả train, dev, test. Từ 2026-12-12: `--dense aiteam --no-bm25`, tức top 100 của `aiteam` riêng (cùng mã với cấu hình `aiteam` của `rq1/run.py`); không có `--no-bm25` thì là hybrid BM25 + dense, RRF (pool cũ). Ghi `pools-{train,dev,test}.jsonl` và `pools-meta.json` (recall@30 từng phần).
2. `train.py`: fine-tune từ model nền. Dương = điều luật đúng; âm = lấy mẫu từ top-30 của pool, trừ điều đúng, bản trùng nội dung của điều đúng và `--skip-top` hạng đầu; mỗi epoch lấy mẫu lại. Loss `--loss` (bce, listnet, distill với `--teacher`, lambda). Sau mỗi epoch xếp lại pool dev, chọn epoch theo nDCG@10 trên dev (hoà: full_evidence@5). Không đọc test. Ra `best/` và `train_log.json`.
3. `rerank.py`: xếp lại top-30 của một file pool bằng model fine-tune (thư mục) hoặc reranker công khai (mã trong `rq1/config.py`), điểm là logit; ghi top-30 đã xếp lại + phần còn lại của pool, kèm điểm top 5. `--maxp`: MaxP; `--max-len 1024`: ablation đọc dài; `--latency N`: đo ms/câu.
4. `eval/score.py` chấm file đó; `--reference` là file của reranker công khai trên cùng pool.

## Chạy lại

```bash
ENV="uv run --project artifacts/trunglam/rq1 --locked --python 3.11 --with pyvi --with huggingface_hub --with pytrec-eval-terrier python"
R=artifacts/zalo-legal
$ENV $R/rq3/pools.py --dense aiteam --no-bm25 --train-root /tmp/zalo-train --dev-root /tmp/zalo-dev --test-root /tmp/zalo-test --out pools/
# dòng 7: mminilm chưng cất, thầy aiteamrr công khai; LR, SKIP = ô thắng của lưới dev (mục Quyết định đã chốt)
$ENV $R/rq3/train.py --pools pools/ --train-root /tmp/zalo-train --dev-root /tmp/zalo-dev --base mminilm --loss distill --teacher aiteamrr \
     --lr <LR> --skip-top <SKIP> --seed 42 --out distill42/
$ENV $R/rq3/rerank.py --model distill42/best --pools-file pools/pools-dev.jsonl --dataset-root /tmp/zalo-dev --maxp --out dev-distill42-maxp.jsonl
$ENV $R/rq3/rerank.py --model aiteamrr --pools-file pools/pools-dev.jsonl --dataset-root /tmp/zalo-dev --max-len 1024 --out dev-aiteamrr-1024.jsonl
$ENV $R/eval/score.py --dataset-root /tmp/zalo-dev --run dev-distill42-maxp.jsonl --reference dev-aiteamrr-1024.jsonl
```

Trên Kaggle T4: [`notebook/rq3-zalo.ipynb`](notebook/rq3-zalo.ipynb) chạy đúng bảng chính đã chốt (pool `aiteam`, thầy `aiteamrr`, MaxP, 3 seed); phải điền `LR`, `SKIP` từ lưới dev trước khi đặt `RUN_TEST = True`. Với bge-reranker-v2-m3 (568M) thêm `--grad-ckpt` cho khỏi hết bộ nhớ.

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

## Baseline và metric chính (chốt 2026-12-12, sau RQ1, trước khi chạy RQ3)

**Cập nhật 2026-12-12 (chọn lại trên dev, trước mọi lần chạy test RQ3):** chọn baseline trên test là lỗi (review RQ1), nên chạy đủ 51 cấu hình RQ1 trên dev 240 câu bằng code logit (kernel `letrongnhan/zalo-rq1-dev-selection` v4). Quy tắc RQ1 (full_evidence@5 cao nhất, không rò rỉ, hoà thì nhanh hơn) chọn **`aiteam` dense riêng**: 211/240, nDCG@10 0,783, hit@1 0,638, recall@30 0,913; `aiteam+aiteamrr` 208 (nDCG@10 0,805), `hyb_aiteam+aiteamrr` 207 (0,805). Theo đúng quy tắc: **pool RQ3 = top-30 của `aiteam` riêng** (`pools.py --dense aiteam --no-bm25`), reranker công khai so sánh vẫn là `aiteamrr`. Mọi số dev RQ3 trước ngày này (pool hybrid) chỉ còn để tham khảo trong phụ lục.

**Baseline cũ (chọn trên test, thay bởi đoạn trên):** `hyb_aiteam+aiteamrr`, nên `DENSE = aiteam`, `BASE = aiteamrr` (AITeamVN/Vietnamese_Reranker, khoảng 568M). Trên test 788 câu: full_evidence@5 731/788 (0,928), nDCG@10 0,863, hit@1 0,758, recall@30 0,984, 1.191 ms/câu. mMiniLM công khai trên cùng hybrid: 616/788.

**Đổi metric chính của RQ3 sang nDCG@10.** Lý do: full_evidence@5 của baseline đã 0,928 trong khi recall@30 là 0,984, nên reranker chỉ còn tối đa 44/788 câu để cứu ở metric này; khác biệt nhỏ như vậy McNemar khó thấy. nDCG@10 là metric chính của MTEB trên đúng tập test này, nhạy với vị trí (hit@1 mới 0,758). Quyết định ghi sau khi xem kết quả RQ1 nhưng **trước** mọi lần chạy RQ3 trên dev hay test.
- Chính: nDCG@10; so với bản công khai bằng hiệu trung bình, CI95 bootstrap ghép cặp và p hoán vị đổi dấu (`eval/score.py --reference`).
- Phụ: hit@1 (McNemar chính xác), full_evidence@5 (McNemar chính xác, để nối với RQ1 và Trung Lâm), ms/câu.
- `train.py` chọn epoch theo nDCG@10 trên dev (hoà: full_evidence@5).

**Ngưỡng tương đương (chốt 2026-12-12, trước khi mở test RQ3).** Để nói model trò "ngang" model lớn, p lớn không đủ (không thấy khác biệt khác với chứng minh bằng nhau). Dùng kiểm định tương đương TOST với biên **Δ = 0,03 nDCG@10**: hai hệ thống coi là tương đương khi **CI90 bootstrap ghép cặp** của hiệu nDCG@10 (trò − lớn) nằm trọn trong [−0,03; +0,03] (TOST mức 0,05 tương ứng CI90; `eval/score.py --reference`, trường `ci90`). Lý do chọn 0,03: nhỏ hơn một nửa mức MaxP và đọc dài mang lại trên dev (+0,06), và bằng khoảng nửa độ rộng CI95 của một phép so trên 240 câu dev. Áp dụng cho phép so chính: model trò chưng cất + MaxP so với `aiteamrr` công khai đọc 1024 token, và so với `aiteamrr` công khai + MaxP. Báo riêng từng seed (42, 43, 44); kết luận "tương đương" khi cả ba seed đạt. Không đạt thì báo hiệu và CI, không nói "ngang".

## Quy trình (chỉ chọn trên dev, test một lần)

1. **So phương pháp, cấu hình mặc định** (lr 2e-5, batch 16, 7 âm, `--skip-top 0`, tối đa 3 epoch, dừng sớm `--patience 1`, seed 42): dòng 2, 3, 3b, 5, 6. Chọn loss tốt nhất cho model lớn (2 vs 3 vs 3b) theo nDCG@10 dev.
2. **Tune cho phương pháp thắng**: lr ∈ {1e-5, 2e-5, 3e-5} × `--skip-top` ∈ {0, 3} (dòng 7), seed 42; epoch do dừng sớm chọn.
3. **Khoá cấu hình**, ghi vào mục Dự đoán, commit; rồi chạy test một lần với seed 42, 43, 44.

**Quyết định đã chốt (2026-12-12, trước khi mở test RQ3; thay các đoạn cũ nếu khác):**
- **Pool:** top-30 của `aiteam` riêng (xem trên). Mọi dòng dưới đây xếp lại cùng pool này.
- **Thầy chưng cất = `aiteamrr` công khai** (không dùng model lớn tự fine-tune: tiết kiệm GPU, và fine-tune lớn chỉ hơn công khai trong mức nhiễu trên dev). Các loss của model lớn (BCE/ListNet/LambdaRank) chỉ ở phụ lục, số dev trên pool hybrid.
- **Điểm reranker = logit** (bỏ sigmoid mặc định: ở fp16 nó bão hoà gần 1, gây hoà điểm và làm phẳng điểm thầy). Áp dụng cho mọi lần chấm, điểm thầy và chọn epoch.
- **Âm (negative) không lấy bản trùng nội dung của điều đúng** (`../dups.py`); test báo thêm bảng gộp trùng (`eval/score.py --collapse-duplicates`).
- **Lưới dò cho dòng chưng cất:** lr ∈ {1e-5 (skip 0, 3), 2e-5, 3e-5 (skip 0, 2, 3, 5)}, seed 42, trên dev; chọn ô có nDCG@10 dev cao nhất (bản thường, không MaxP), hoà thì lr nhỏ hơn rồi skip nhỏ hơn.
- **MaxP** (`rerank.py --maxp`, cửa sổ 512 gối nửa, lấy max) vào bảng chính cho cả `aiteamrr` và model trò, vì trên dev pool hybrid nó tăng nDCG@10 khoảng +0,06 với mọi model (p < 0,001).
- **Bảng chính trên test (3 seed cho dòng có train):**
  1. `aiteam` không rerank (baseline);
  2. `aiteamrr` công khai 512; 3. `aiteamrr` 1024; 4. `aiteamrr` + MaxP;
  5. `mminilm` công khai (512 và MaxP);
  6. `mminilm` BCE (512 và MaxP);
  7. `mminilm` chưng cất (512 và MaxP), và bản cắt từ vựng của nó (kiểm xếp hạng trùng khớp);
  kèm ms/câu GPU (T4, fp16) và CPU, bộ nhớ GPU, số tham số, dung lượng.
- **Họ so sánh (Holm):** 2 vs 1, 6 vs 5, 7 vs 5, 7 vs 6, 7 vs 2 (cùng chế độ 512 / MaxP); kiểm tương đương: 7+MaxP vs 3, 7+MaxP vs 4.
- **Kết quả lưới dev (2026-12-13, kernel public `ltrngnhn/zalo-rq3-dev-aiteam-pool` v1, commit 12283bf, seed 42; tài khoản letrongnhan kẹt hàng đợi T4 nên chuyển sang ltrngnhn): chọn `LR = 3e-5`, `SKIP = 2`** (nDCG@10 dev bản thường 0,7929, cao nhất trong 10 ô; các ô khác 0,7832–0,7919). Số dev, chỉ để tham khảo, không phải kết luận:

  | Cấu hình (dev 240 câu, pool aiteam) | FE@5 | nDCG@10 | hit@1 |
  |---|---|---|---|
  | `aiteam` không rerank | 211 | 0,7828 | 0,638 |
  | `aiteamrr` 512 / MaxP / 1024 | 208 / 216 / 215 | 0,8052 / 0,8427 / 0,8456 | 0,696 / 0,750 / 0,758 |
  | `mminilm` công khai 512 / MaxP | 197 / 204 | 0,7233 / 0,7578 | 0,567 / 0,617 |
  | `mminilm` BCE 512 / MaxP | 206 / 213 | 0,7876 / 0,8035 | 0,675 / 0,679 |
  | `mminilm` chưng cất (3e-5, skip 2) 512 / MaxP | 205 / 215 | 0,7929 / 0,8218 | 0,688 / 0,708 |

  Trên dev, chưng cất + MaxP kém `aiteamrr` 1024 −0,024 (CI90 [−0,040; −0,008]): CI90 vượt ngưỡng −0,03, tức trên dev **chưa** đạt tương đương. Test sẽ quyết theo luật TOST đã chốt; nếu không qua thì báo đúng như vậy.

**Bảng chính (bản cũ, thay bởi đoạn trên):** dòng 1, 2 (hoặc 3 nếu thắng), 4, 6, kèm ms/câu. **Phụ lục:** các loss thua của model lớn, 5, 7, và mọi điểm dev.

Ghi chú: `pools.py` cũng in recall@30 của test (như RQ1 đã có); `train.py` không đọc test.

## Nén model trò: cắt từ vựng (`trim_vocab.py`, 2026-12-12)

**Mảnh từ vựng (token).** Model không đọc chữ trực tiếp. Tokenizer cắt câu thành các *mảnh*: từ thông dụng thường là một mảnh, từ hiếm bị cắt thành nhiều mảnh nhỏ. Mỗi mảnh có một số thứ tự, và model có một **bảng từ vựng**: mỗi mảnh một dòng gồm 384 con số (vector của mảnh đó). Tokenizer của `mminilm` (giống XLM-R) có 250.002 mảnh cho 100 ngôn ngữ, nên bảng này chiếm 96M trên 118M tham số của model.

**Kho (corpus).** Toàn bộ văn bản mà hệ thống tìm trong đó: 61.425 điều luật của Zalo, và 619 đoạn (chunk) của Trung Lâm.

**Cách làm.** Cắt mảnh toàn bộ kho Zalo, câu hỏi train và dev của Zalo, và kho Trung Lâm; giữ những mảnh có xuất hiện, xoá các dòng còn lại của bảng từ vựng. Câu hỏi test (Zalo và Trung Lâm) không được dùng để chọn. Văn bản nào chỉ gồm mảnh đã giữ thì bị cắt y như cũ nên điểm y như cũ; mảnh bị xoá thì được cắt thành các mảnh nhỏ hơn còn giữ.

| | Trước | Sau |
|---|---|---|
| Mảnh từ vựng | 250.002 | 9.447 |
| Tham số | 117,6M | 25,3M |
| File (fp32) | ~449 MB | 96 MB |
| Xếp hạng 240 câu dev (mminilm công khai và trò chưng cất) | | giống hệt 240/240, chênh điểm lớn nhất 0,0 |
| Câu test có mảnh bị xoá | | Zalo 0/788; Trung Lâm 2/399 (mỗi câu 1 mảnh) |

**Cách B, không phụ thuộc kho (`--keep latin`).** Giữ mọi mảnh không chứa chữ cái ngoài hệ Latin (chữ Việt có dấu là chữ Latin), bỏ chữ Trung, Ả Rập, Kirin… Tài liệu tiếng Việt thêm sau này không gặp mảnh bị xoá, không cần cắt lại. Kernel `letrongnhan/zalo-rq3-trim-latin` (mminilm công khai):

| | Gốc | B (chữ Latin) | A (theo kho) |
|---|---|---|---|
| Mảnh từ vựng | 250.002 | 116.097 | 9.447 |
| Tham số | 117,6M | 66,2M | 25,3M |
| File (fp32) | ~449 MB | 253 MB | 96 MB |
| Xếp hạng 240 câu dev giống gốc | | 238/240 | 240/240 |
| Văn bản trong kho có mảnh bị xoá | | 23/63.675 (có ký tự ngoài hệ Latin) | 0 |
| Câu test có mảnh bị xoá (Zalo / Trung Lâm) | | 0/788 / 0/399 | 0/788 / 2/399 |

A nhỏ nhất nhưng phải chạy lại (vài phút, từ model gốc) khi kho đổi; B lớn hơn nhưng không phụ thuộc kho.

Tốc độ không đổi: bảng từ vựng chỉ để tra, phần tính toán nằm ở 12 lớp transformer (21M tham số). Kỹ thuật theo Abdaoui và cộng sự (2020), *Load What You Need*. Kernel `letrongnhan/zalo-rq3-trim-vocab`.

## Dự đoán (ghi trước khi mở test)

(điền sau khi chốt cấu hình trên dev)

## Kết quả test (2026-12-13)

Bảng đầy đủ: [`results-test-20261213.md`](results-test-20261213.md) (kernel public `ltrngnhn/zalo-rq3-test`, commit 9cdd0a6, 3 seed). Tóm tắt (nDCG@10 test 788 câu; trò = trung bình 3 seed):

- **Thêm reranker có ích:** `aiteamrr` 512 hơn baseline `aiteam` +0,020 (CI95 [+0,007; +0,034], p Holm 0,016). Tốt nhất là `aiteamrr` 1024 (0,884, FE@5 740/788); `aiteamrr` MaxP có FE@5 cao nhất (747).
- **Chưng cất có ích:** trò hơn `mminilm` công khai và hơn `mminilm` BCE ở cả 3 seed, cả 512 và MaxP (p Holm < 0,01).
- **Trò chưa thay được model lớn:** trò + MaxP (0,840) kém `aiteamrr` 1024 −0,041 đến −0,048 và kém `aiteamrr` MaxP −0,026 đến −0,033; CI90 không nằm trong ±0,03 ở seed nào, nên **không kết luận tương đương**.
- **Đổi lại:** trò + MaxP 225 ms/câu so với 1555 (1024) và 1258 (MaxP) của `aiteamrr` trên T4, tức nhanh hơn khoảng 5,6–7 lần; bản cắt từ vựng 25,1M tham số (so với 568M), xếp hạng trùng khớp bản đầy đủ.
- Trò + MaxP vẫn trên baseline không rerank (0,840 so với 0,832; FE@5 728–732 so với 715), nhưng cặp này không nằm trong họ so sánh định trước nên chỉ là mô tả.

**RQ3 đóng băng (2026-12-13):** test đã chạy đúng một lần; không chạy lại, không đổi cấu hình hay siêu tham số. Mọi việc tiếp theo (2×2 với embedding RQ2, Trung Lâm) thuộc RQ4 và dùng nguyên công thức này (pool aiteam top-30, thầy aiteamrr, LR 3e-5, SKIP 2, MaxP).
