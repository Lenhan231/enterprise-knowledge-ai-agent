# RQ3: fine-tune reranker trên Zalo Legal

> Trong báo cáo, thư mục này là phần reranker nhỏ của **RQ1** (mục IV.3.3 và VI.3), không phải RQ3 của báo cáo ([bảng đối chiếu](../README.md#đối-chiếu-với-báo-cáo)).

**Trạng thái: đóng băng (2026-12-13).** RQ3 khoá cấu hình (commit 9cdd0a6) trước lượt đánh giá chính trên test; các mục 9.1–9.3 là phân tích bổ sung sau đánh giá (xem phạm vi sử dụng test ở mục 6); không chạy lại, không đổi cấu hình hay siêu tham số. RQ4 (`../rq4/README.md`) dùng nguyên công thức này. Các quyết định cũ đã thay thế: [HISTORY.md](HISTORY.md).

**Từ dùng trong file** (thêm 25/12/2026). Chỉ số và cách kiểm định dùng chung (nDCG@10, FE@5, hit@1, CI95, Holm, TOST) được giải thích ở [README chung](../README.md#từ-và-ký-hiệu-dùng-chung). Riêng ở đây:
- **Pool:** danh sách 30 điều luật mà embedding `aiteam` tìm được cho mỗi câu; mọi reranker xếp lại đúng danh sách này. "Pool hybrid cũ" là danh sách dùng trong các lần thử đầu, đã thay.
- **`aiteamrr`:** reranker lớn AITeamVN (568 triệu tham số), cũng là **thầy**. **`mminilm`:** reranker nhỏ mMiniLM (118 triệu tham số). **Trò:** `mminilm` sau khi chưng cất, tức học theo điểm số của thầy; đây là reranker nhỏ của nhóm.
- **512, 1024, MaxP:** ba cách đọc điều luật. 512 và 1024 là chỉ đọc chừng ấy token đầu, tính cả câu hỏi; MaxP cắt điều dài thành nhiều cửa sổ 512 token rồi lấy điểm cao nhất.
- **BCE:** cách train thông thường, chấm từng cặp câu hỏi và điều luật theo nhãn đúng/sai (binary cross-entropy). **KD:** chưng cất (knowledge distillation).
- **LR:** learning rate. **skip:** số điều đứng đầu pool bị bỏ qua khi lấy điều sai để train, vì chúng có thể đúng mà chưa được gán nhãn.

## 1. Câu hỏi và câu trả lời

Trên cùng top-30 của baseline RQ1 (`aiteam`, dense riêng, 512 token), test 788 câu, metric chính nDCG@10:

| Câu hỏi | Trả lời | Số chính (test) |
|---|---|---|
| **1. Có nên thêm reranker không?** | Có bằng chứng cho `aiteamrr` 512. Với trò MaxP, chưa đủ bằng chứng. | `aiteamrr` 512 hơn không rerank +0,020, CI95 [+0,007; +0,034], p Holm 0,016. Tốt nhất: `aiteamrr` 1024 (0,884). |
| **2a. Cấu hình chưng cất đã dò trên dev có hơn BCE mặc định không?** | **Có**, ở cả 3 seed, cả 512 và MaxP. | Trò hơn `mminilm` công khai +0,08 đến +0,11 và hơn `mminilm` BCE mặc định +0,02 đến +0,10 (p Holm < 0,01). |
| **2b. Model nhỏ có thay được reranker lớn không?** | **Chưa đạt tiêu chí tương đương** (TOST ±0,03). | Trò + MaxP (0,840) kém `aiteamrr` 1024 −0,041 đến −0,048, kém `aiteamrr` MaxP −0,026 đến −0,033; CI90 không nằm trong ±0,03 ở seed nào. |
| **Đổi lại được gì?** | Trò MaxP nhanh hơn, nhưng thầy 512 đạt nDCG@10 cao hơn. | Khi xếp lại 30 ứng viên trên T4, trò MaxP mất 225 ms/câu (trung vị, lấy trung bình ba seed), nhanh gấp **3,2 lần** thầy 512 (710 ms/câu). nDCG@10 của thầy 512 là **0,852**, của trò MaxP là **0,840**. Trò nhanh gấp 5,6 lần thầy MaxP (1.258 ms/câu) và 6,9 lần thầy 1024 (1.555 ms/câu). Bản trò cắt từ vựng có 25,1M tham số so với 568M của thầy và giữ nguyên top-5 của bản trò đầy đủ. |

*Ghi chú 17/12/2026. Các tỷ lệ tốc độ ở trên chỉ tính bước rerank, theo [bảng đo trên T4](results/test-20261213.md).*

**Kết luận theo đối chứng (18/12/2026).** Trên cùng top-30 của `aiteam`, trò MaxP hơn BCE MaxP mặc định +0,0279 nDCG@10 (CI95 [+0,0139, +0,0415]). So với giữ nguyên thứ hạng truy hồi, mức tăng +0,0080 (CI95 [−0,0324, +0,0559]) chưa đủ để kết luận thêm trò MaxP giúp cải thiện truy hồi. So với thầy MaxP, trò thấp hơn 0,0286 (CI95 của hiệu trò trừ thầy [−0,0452, −0,0110]). Các khoảng tin cậy thăm dò này được tính riêng cho từng cặp trên test, lấy trung bình ba seed theo câu rồi bootstrap 442 cụm điều luật.

Kết quả test cho thấy lợi thế của **cấu hình chưng cất so với BCE mặc định**. [Đối chứng khớp LR và skip](#chấm-lại-maxp-trên-dev-ngày-17122026) chỉ có trên dev. Với LR 3e-5 và skip 2, hiệu KD trừ BCE là +0,0165 nDCG@10 (CI95 theo cụm [−0,0046, +0,0365]). Khoảng này chứa 0 nên chưa đủ bằng chứng quy mức tăng cho riêng hàm mất mát chưng cất.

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

Khi kiểm tra ngày 2026-12-13, bảy notebook thăm dò cũ dưới tài khoản `letrongnhan` không mở được công khai. Sáu notebook có tiền tố `zalo-rq3-` và hậu tố `reranker-dev`, `reranker-dev-lambda`, `maxlen`, `smoke`, `tune-distill`, `tune-distill-2`. Notebook còn lại là `zalo-token-lengths`. Đến 19/12/2026 nhóm đã mở công khai sáu notebook `zalo-rq3-` này, link ở [KAGGLE.md](KAGGLE.md); `zalo-token-lengths` chưa có trong danh sách. Bảng kết quả đóng băng và quy trình tái chấm dùng hai notebook v1 trong bảng trên.

## 3. Thiết lập

- **Dữ liệu:** Zalo Legal ([GreenNode/zalo-ai-legal-text-retrieval-vn](https://huggingface.co/datasets/GreenNode/zalo-ai-legal-text-retrieval-vn/tree/12d76d4d04b94ceada970fcfbe7fec20bfa97389), ghim revision 12d76d4d04b94ceada970fcfbe7fec20bfa97389; 61.425 điều luật). Train/dev tách từ phần train công khai (`../split.py`, dev 240 câu); test gồm 788 câu công khai dùng chung với RQ1.
- **Pool:** top-100 của `aiteam` (`pools.py --dense aiteam --no-bm25`); reranker xếp lại top-30, hạng 31–100 giữ nguyên (để `score.py` tính đủ recall@100). Recall@30 test trung bình 0,962: trần của mọi reranker. Theo câu: 757/788 có đủ điều đúng trong top-30, 2 có một phần, 29 (3,7%) không có điều đúng nào.
- **Model:** `aiteamrr` = AITeamVN/Vietnamese_Reranker (568M), reranker công khai mạnh nhất trên pool này ở dev RQ1. `mminilm` = cross-encoder/mmarco-mMiniLMv2-L12-H384-v1 (118M).
- **Train (`train.py`):** mẫu dương = điều luật đúng; mẫu âm = điều luật sai, lấy mẫu từ top-30, trừ điều đúng, bản trùng nội dung của điều đúng (`../dups.py`) và `--skip-top` hạng đầu; 7 âm mỗi câu, batch 16, tối đa 3 epoch, chọn epoch theo nDCG@10 dev. BCE: chấm từng cặp. Chưng cất dùng cross-entropy với nhãn mềm là softmax các logit của thầy `aiteamrr` công khai trên cùng nhóm. Với thầy cố định, gradient theo tham số trò tương đương khi tối thiểu hóa KL(thầy ‖ trò).
- **Chấm (`rerank.py`):** điểm = logit (`activation_fn=Identity`). MaxP: cửa sổ 512 token gối nửa, điểm điều = max các cửa sổ. `--max-len 1024`: đọc dài.
- **Cắt từ vựng (`trim_vocab.py`):** giữ mảnh token xuất hiện trong kho + câu hỏi train/dev; câu hỏi test không dùng để chọn (chi tiết: mục 7).
- **Thống kê (`../eval/score.py`):** hiệu nDCG@10 với CI95 bootstrap ghép cặp (2000 lần, seed 42) và p hoán vị đổi dấu (10.000); McNemar chính xác cho hit@1 và FE@5; Holm trên 25 phép so định trước (2 vs 1; 6 vs 5, 7 vs 5, 7 vs 6, 7 vs 2/4, mỗi seed, mỗi chế độ 512/MaxP). Tương đương: TOST Δ = 0,03, đạt khi CI90 nằm trong ±0,03 ở cả 3 seed. Δ chốt 2026-12-12 trước khi mở test (lý do ghi lúc đó: nhỏ hơn nửa mức MaxP và đọc dài mang lại trên dev, +0,06; số này đo trên pool hybrid cũ). Trên pool `aiteam` hiện tại, mức lợi trên dev nhỏ hơn: `aiteamrr` MaxP +0,0375 và 1024 +0,0404 so với `aiteamrr` 512 ([results/dev-grid-20261213.md](results/dev-grid-20261213.md)), nên 0,03 bằng khoảng 3/4 mức lợi chứ không còn dưới một nửa. Δ không đổi sau khi mở test.
- **Phần cứng:** Kaggle T4, fp16. Đo riêng thời gian rerank 30 ứng viên mỗi câu, bỏ 3 câu khởi động rồi đo 100 câu tiếp theo. Mỗi lần gọi `predict` chấm 30 cặp ở chế độ đọc một đoạn và trung bình 74,73 cặp khi MaxP chia điều luật thành nhiều cửa sổ. Bảng chính báo trung vị. Với mô hình chưng cất MaxP, p95 theo ba seed nằm trong khoảng 649–655 ms/câu. Với `aiteamrr`, p95 là 1.648 ms ở 1024 token và 4.020 ms ở MaxP. Vì vậy, các mức nhanh hơn ở mục 1 (3,2, 5,6 và 6,9 lần) chỉ áp dụng cho trung vị trên mẫu này.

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

### Kiểm tra độ nhạy theo cụm điều luật sau khi đóng băng

Nhiều câu hỏi có chung điều luật đúng nên sai số của chúng có thể liên quan. Gom các câu có chung ít nhất một ID điều luật đúng, kể cả liên kết bắc cầu, thu được 442 cụm trên 788 câu. Có 346 cụm chỉ gồm một câu. Cụm lớn nhất có 83 câu.

Bảng dưới báo hiệu nDCG@10 của cấu hình bên trái trừ bên phải. Với các mô hình đã train, lấy trung bình điểm từng câu trên ba seed trước khi so. Mỗi lượt bootstrap lấy 442 cụm có hoàn lại, dùng cùng mẫu cho hai hệ thống và tính trung bình theo câu. CI95 là phân vị 2,5% và 97,5% của 10.000 lượt (seed 42). Hai cột cuối lần lượt bỏ cụm lớn nhất và bỏ 206 câu có ít nhất một điều đúng thuộc Nghị định 100/2019/NĐ-CP. Hai cột này báo hiệu trung bình trên tập câu còn lại.

| So sánh | Hiệu trên 788 câu | CI95 theo cụm | Hiệu trên 705 câu còn lại | Hiệu trên 582 câu ngoài NĐ 100 |
|---|---:|---:|---:|---:|
| aiteamrr 512 − aiteam | +0,0202 | [+0,0029, +0,0377] | +0,0233 | +0,01478 |
| Chưng cất MaxP − aiteam | +0,0080 | [−0,0324, +0,0559] | +0,0264 | +0,02199 |
| Chưng cất MaxP − BCE MaxP | +0,0279 | [+0,0139, +0,0415] | +0,0277 | +0,02167 |
| Chưng cất MaxP − mMiniLM công khai MaxP | +0,0875 | [+0,0647, +0,1112] | +0,0898 | +0,08341 |
| Chưng cất MaxP − aiteamrr 1024 | −0,0436 | [−0,0761, −0,0096] | −0,0258 | −0,01450 |
| Chưng cất MaxP − aiteamrr MaxP | −0,0286 | [−0,0452, −0,0110] | −0,0262 | −0,01578 |

Cách đọc bảng (ghi 18/12, tách dòng 25/12):
- `aiteamrr` 512 hơn `aiteam` +0,0202 trên 788 câu. Khi bỏ 206 câu NĐ 100, mức hơn còn +0,0148 và CI95 theo cụm [−0,0013; +0,0308] chứa 0 ([cluster-ci.md](../rq1/results/v2-test/cluster-ci.md)). Lợi ích lớn đến từ việc đọc dài: `aiteamrr` 1024 và MaxP hơn `aiteam` 0,037 đến 0,052.
- Lợi thế của cấu hình chưng cất so với BCE mặc định khá ổn định khi bỏ cụm lớn nhất.
- So với `aiteam` chưa rerank, CI95 của trò chứa 0, nên chưa đủ cơ sở kết luận mô hình nhỏ cải thiện truy hồi.
- Đây là phân tích thăm dò: mỗi cặp có CI riêng, chưa hiệu chỉnh cho nhiều phép so. Bảng 25 phép so (hiệu chỉnh Holm) và TOST đã chốt thì tính theo từng câu, trên đủ 788 câu, theo quy trình ban đầu.

Chạy [mã kiểm tra](results/cluster_sensitivity.py) sau khi tải dữ liệu và output ở mục 8 bằng lệnh `$ENV artifacts/zalo-legal/rq3/results/cluster_sensitivity.py /tmp/zalo-test out/`.

## 5. Chọn trên dev (trước test)

Lưới chưng cất (seed 42, dev 240): lr 1e-5 × skip {0, 3}; lr {2e-5, 3e-5} × skip {0, 2, 3, 5}. Quy tắc: nDCG@10 cao nhất ở chế độ 512, hoà thì lr nhỏ hơn rồi skip nhỏ hơn. Chọn **lr 3e-5, skip 2** (0,7929; các ô khác 0,7832–0,7919, tức lưới gần phẳng). Trên dev, trò + MaxP đã kém `aiteamrr` 1024 −0,024 (CI90 [−0,040; −0,008]), nên kết quả test không trái với dev. Số đầy đủ: [results/dev-grid-20261213.md](results/dev-grid-20261213.md).

## 6. Lệch so với kế hoạch và hạn chế

**Lệch so với kế hoạch đã ghi:**
- Bảng chính dự kiến có ms/câu CPU, bộ nhớ GPU, dung lượng file; chỉ báo ms/câu T4 và số tham số (dung lượng file của bản cắt: mục 7). Đo CPU bị bỏ để giữ đóng băng; đo sau đóng băng ở phụ lục (mục 9), không đổi bảng chính.
- Mục "Dự đoán" không được điền; thứ tự chốt-trước-test chứng minh bằng commit 9cdd0a6 (xem HISTORY.md).
- Thầy chưng cất là `aiteamrr` công khai, không phải model lớn tự fine-tune như kế hoạch đầu (đổi 2026-12-12, trước test; lý do: GPU, và fine-tune lớn chỉ hơn công khai trong mức nhiễu trên dev pool cũ).
- Quyết định đưa MaxP vào bảng chính dựa trên dev pool hybrid cũ; trên pool mới MaxP vẫn tăng nDCG@10 cho mọi model ở cả dev và test.
- Kernel dev và test chạy ở tài khoản `ltrngnhn` vì `letrongnhan` kẹt hàng đợi T4 hơn 4 giờ. Hai commit dev `12283bf` và test `9cdd0a6` dùng cùng mã Python RQ3.

**Hạn chế:**
- Một bộ dữ liệu (luật Việt Nam), một baseline. Việc ghép với embedding RQ2 và thử trên các bộ dữ liệu khác thuộc [RQ4](../rq4/README.md) (kế hoạch đầu có bộ Trung Lâm, sau đó RQ4 đã thay bằng các bộ công khai).
- Trần của top-30: 29/788 câu (3,7%) không có điều đúng nào trong top-30 và 2 câu chỉ có một phần; reranker không cứu được các câu này (recall@30 = 0,962 là trung bình theo câu).
- **Phạm vi sử dụng test.** RQ1 đã báo điểm trên cùng 788 câu trước khi nhóm chọn nDCG@10 làm chỉ số chính của RQ3. Khi tạo pool, notebook dev cũng đã in Recall@30 = 0,9619 và tỷ lệ đủ bằng chứng ở top-30 = 0,9607 trên test. Đây là số của bộ truy hồi trước rerank. `train.py` tính điểm thầy trên train và chọn epoch trên dev. Nhóm chọn LR và skip theo nDCG@10 dev rồi khoá cấu hình trước lượt đánh giá chính trên test; mục 9.3 chấm thêm reranker lớn sau khi đóng băng. Mục Dự đoán của RQ3 bỏ trống; không bổ sung dự đoán hồi tố. Biên TOST ±0,03 do nhóm tự đặt dựa trên số dev của pool cũ.
- **Phạm vi so sánh.** BCE dùng mặc định LR 2e-5, skip 0. Chưng cất dùng LR 3e-5, skip 2 sau khi dò 10 ô. Chênh lệch phản ánh cả cấu hình huấn luyện. Thiết kế này chưa tách riêng tác động của hàm loss.
- **Cửa sổ MaxP.** [rerank.py](rerank.py) cắt theo ID token, giải mã từng cửa sổ dài thành văn bản rồi tokenizer mã hóa lại. Kiểm tra 30 câu đầu của `test-1_norerank.jsonl` với tokenizer mMiniLM BCE seed 42 cho thấy 186/1.634 cửa sổ từ điều luật dài đổi dãy ID. Trong đó 59 cửa sổ vượt ngân sách trước bước cắt về 512 token cho cả cặp. Chưa đo tác động lên nDCG@10 của việc chuyển thẳng ID vào mô hình.
- **Hòa điểm.** Khi logit bằng nhau, reranker giữ thứ tự của pool dense. Trong top-5 đã lưu của `aiteamrr` 512, 49/788 câu có hòa điểm, gồm 24 câu có cả điều đúng và điều ngoài nhãn cùng đạt điểm cao nhất. Hit@1 và nDCG@10 phản ánh cả quy tắc phá hòa này.
- **Điểm sau khi gộp trùng.** File xếp hạng lưu logit của 5 vị trí đầu. Với `aiteamrr` 1024, sau khi gộp, 44/788 câu thiếu ít nhất một logit trong top-5 mới, gồm 14 câu thiếu từ hai logit. Hàm tính MRR@5 và nDCG@5 gán giá trị mặc định 0 cho vị trí thiếu, có thể tạo hòa điểm giả. Cột nDCG@10 gộp trùng trong bảng chính dùng trực tiếp thứ tự xếp hạng.
- **Độ ổn định.** Lưới dùng một seed trên 240 câu dev. Với seed 42, LR 3e-5 và skip 2, nDCG@10 dev ở 512 token đạt 0,7929 trong lần dò và 0,7902 khi huấn luyện lại trong notebook test (cùng epoch 3). Mức lệch 0,0027 lớn hơn khoảng cách 0,0010 giữa hai ô dẫn đầu. Log Kaggle cảnh báo thuật toán attention khi lan truyền ngược có thể cho kết quả khác nhau giữa các lần chạy. PyTorch dùng `warn_only=True`. Chưa xác định nguyên nhân cụ thể của mức lệch này. Ô thắng là lựa chọn theo quy tắc đã chốt, chưa đủ bằng chứng để khẳng định tối ưu ổn định.
- Độ trễ đo trên một loại GPU (T4) với batch 30 cặp; số CPU chỉ có ở phụ lục sau đóng băng (mục 9).
- **Giới hạn của nhãn mềm trong thí nghiệm chính.** Thầy chấm cặp câu hỏi và điều luật với giới hạn tổng cộng 512 token (`RERANK_MAX_LENGTH=512`), trong khi trò được chấm bằng MaxP. Với điều luật dài, nhãn có thể bỏ sót phần chứa đáp án. Trong [`train.py`](train.py), đích của loss chưng cất gồm 100% nhãn mềm từ thầy bị cắt ở 512 token với nhiệt độ `T = 1` và 0% nhãn vàng, trong khi model nhỏ G (c) của [RQ2](../rq2/README.md) cộng thêm MNRL (multiple negatives ranking loss), một loss dùng nhãn vàng. Nếu đáp án nằm sau giới hạn 512 token và thầy chấm điều đúng quá thấp, loss trực tiếp đẩy xác suất của điều đúng xuống khi trò đang gán xác suất cao hơn thầy, đồng thời khuyến khích trò bắt chước thứ hạng sai.
  - **Ghi chú 17/12/2026.** [Thí nghiệm bổ sung ở mục 9.2](#thay-cách-sinh-nhãn-mềm-của-thầy) đã thử dùng MaxP khi thầy sinh nhãn. So với nhãn 512, nDCG@10 của trò thay đổi −0,0039 trên toàn bộ 240 câu dev và +0,0037 trên 34 câu có điều dài. Cả hai CI95 theo cụm đều chứa 0, nên chưa thấy lợi ích rõ ràng. Kết quả test vẫn dùng nhãn 512.
- Biên Δ = 0,03 do nhóm tự đặt (có lý do ghi trước, nhưng lý do dựa trên số dev của pool hybrid cũ; xem phần Thống kê), không phải chuẩn chung của ngành.

## 7. Nén model trò: cắt từ vựng (`trim_vocab.py`)

**Mảnh từ vựng (token).** Tokenizer cắt câu thành các *mảnh*; model có **bảng từ vựng** mỗi mảnh một dòng 384 số. Tokenizer của `mminilm` (giống XLM-R) có 250.002 mảnh cho 100 ngôn ngữ, nên bảng này chiếm 96M trên 118M tham số.

**Cách làm.** Cắt mảnh kho Zalo (61.425 điều), câu hỏi train và dev; giữ mảnh có xuất hiện, xoá các dòng còn lại. Câu hỏi test không dùng để chọn. Văn bản chỉ gồm mảnh đã giữ thì cắt y như cũ nên điểm y như cũ; mảnh bị xoá được cắt thành mảnh nhỏ hơn còn giữ.

| | Trước | Sau |
|---|---|---|
| Mảnh từ vựng | 250.002 | 9.109 (test, theo kho Zalo; khớp 25,1M = 21,6M phần thân + 9.109 × 384) / ~9.600 (kernel trim-vocab, thêm kho Trung Lâm, suy từ 25,3M) |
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

**Môi trường huấn luyện.** Kaggle dùng Python 3.13. Cả 6 file `train_log.json` trong output test v1 ghi `sentence-transformers 5.7.0`, `transformers 5.20.2`, `torch 2.11.0+cu130`. Lệnh local bên dưới dùng Python 3.11 và `artifacts/trunglam/rq1/uv.lock` với các phiên bản tương ứng 6.0.1, 5.24.1 và 2.14.0. Khi kiểm tra bảng điểm, ưu tiên tái chấm file đã lưu. Khi huấn luyện lại, ghi phiên bản thực tế để so sánh với log gốc.

**Chạy lại toàn bộ (GPU):** dùng đúng mã đã chạy test, `git checkout 9cdd0a6bb413890abd8dd7e9ebd9d4ebf5901ac0` (notebook Kaggle: `COMMIT = "9cdd0a6bb413890abd8dd7e9ebd9d4ebf5901ac0"`). Bản notebook của kernel test v1 là bản tham chiếu; notebook trong repo giống nó trừ `COMMIT` và `RUN_TEST`.

Trên Kaggle T4: [`notebook/rq3-zalo.ipynb`](notebook/rq3-zalo.ipynb) (điền `COMMIT`, đặt `RUN_TEST = True`; `LR`, `SKIP` đã điền). Cục bộ:

```bash
ENV="uv run --project artifacts/trunglam/rq1 --locked --python 3.11 --with pyvi --with huggingface_hub --with pytrec-eval-terrier python"
R=artifacts/zalo-legal
$ENV $R/rq3/pools.py --dense aiteam --no-bm25 --train-root /tmp/zalo-train --dev-root /tmp/zalo-dev --test-root /tmp/zalo-test --out pools/
$ENV $R/rq3/train.py --pools pools/ --train-root /tmp/zalo-train --dev-root /tmp/zalo-dev --base mminilm --loss distill --teacher aiteamrr \
     --epochs 3 --lr 3e-5 --skip-top 2 --seed 42 --out distill42/
$ENV $R/rq3/rerank.py --model distill42/best --pools-file pools/pools-test.jsonl --dataset-root /tmp/zalo-test --maxp --out test-distill42-maxp.jsonl
$ENV $R/rq3/rerank.py --model aiteamrr --pools-file pools/pools-test.jsonl --dataset-root /tmp/zalo-test --max-len 1024 --out test-aiteamrr-1024.jsonl
$ENV $R/eval/score.py --dataset-root /tmp/zalo-test --run test-distill42-maxp.jsonl --reference test-aiteamrr-1024.jsonl
```

Khi tái sử dụng cho RQ4, dùng thư mục `--pools` riêng cho từng bộ dữ liệu, fold và phiên bản thầy. `teacher_scores()` đặt tên cache theo tên thầy và giới hạn số câu, nên có thể đọc điểm cũ nếu nội dung thay đổi mà tên trùng nhau.

Pipeline: `pools.py` → `train.py` → `rerank.py` → `eval/score.py` (`--reference` cho phép so ghép cặp, `--collapse-duplicates` cho bảng gộp trùng). `train.py` không đọc test.

## 9. Phụ lục sau đóng băng (2026-12-13)

Các lượt chạy dưới đây đều làm **sau** khi đóng băng, từ 13/12 đến 17/12/2026. Mục 9.1, lưới BCE ở mục 9.2 và mục 9.3 dùng đúng commit `9cdd0a6`. Mục 9.1 và 9.2 không chấm điểm trên test; mục 9.3 có chấm thêm các reranker công khai trên test. Không lượt nào đổi bảng chính ở mục 4.

### 9.1 Độ trễ CPU ([ltrngnhn/zalo-rq3-cpu-latency](https://www.kaggle.com/code/ltrngnhn/zalo-rq3-cpu-latency))

CPU Kaggle (Intel Xeon 2,20 GHz, 4 luồng, fp32), top-30 mỗi câu trong một lần gọi, 3 câu khởi động. Câu hỏi lấy theo thứ tự `test-1_norerank.jsonl` chỉ để có văn bản; không tính metric. Model nhỏ đo 100 câu, `aiteamrr` 30 câu vì quá chậm.

| Cấu hình | Tham số | Trung vị s/câu | p95 s/câu |
|---|---:|---:|---:|
| `mminilm` công khai, 512 | 118M | 8,6 | 8,9 |
| `mminilm` công khai, MaxP | 118M | 13,8 | 45,3 |
| Trò seed 42 cắt từ vựng, 512 | 25,1M | 8,6 | 8,7 |
| **Trò seed 42 cắt từ vựng, MaxP** | 25,1M | **14,3** | 47,1 |
| Trò seed 42 chưa cắt, MaxP | 118M | 14,4 | 46,0 |
| `aiteamrr` 512 | 568M | 92,2 | 93,5 |
| `aiteamrr` 1024 | 568M | 203,1 | 205,5 |
| `aiteamrr` MaxP | 568M | 149,9 | 455,4 |

Trên CPU trò MaxP nhanh hơn `aiteamrr` MaxP khoảng 10,5 lần (14 lần so với 1024), so với 5,6 lần trên T4. Cắt từ vựng không đổi tốc độ (14,3 so với 14,4 s), chỉ giảm dung lượng. 14 s/câu vẫn quá chậm cho dùng trực tuyến trên CPU.

### 9.2 Dò lưới BCE trên dev ([ltrngnhn/zalo-rq3-bce-grid-dev](https://www.kaggle.com/code/ltrngnhn/zalo-rq3-bce-grid-dev))

Câu hỏi: chưng cất hơn BCE có phải chỉ vì chưng cất được dò lưới? BCE chạy đúng lưới 10 ô và đúng luật chọn của chưng cất (seed 42, dev 240 câu, nDCG@10 ở 512). **Chỉ dev, không chạm test.**

| lr \ skip | 0 | 2 | 3 | 5 |
|---|---:|---:|---:|---:|
| 1e-5 | 0,7875 | – | 0,7848 | – |
| 2e-5 | **0,7906** | 0,7885 | 0,7818 | 0,7803 |
| 3e-5 | 0,7849 | 0,7876 | 0,7815 | 0,7801 |

Ô BCE thắng là **lr 2e-5, skip 0, đúng cấu hình mặc định đã dùng trên test**; nên cấu hình BCE trong bảng chính cũng là cấu hình BCE tốt nhất theo cùng luật.

BCE đã dò so với chưng cất (lr 3e-5, skip 2), 3 seed, nDCG@10 dev 512 của epoch được chọn (theo `train_log.json`):

| Seed | BCE | Chưng cất |
|---:|---:|---:|
| 42 | 0,7905 | 0,7874 |
| 43 | 0,7936 | 0,7890 |
| 44 | 0,7877 | 0,7953 |
| Trung bình | 0,7906 | 0,7906 |

Trên dev ở 512 hai cách **hòa**. Không trái với test: dev chỉ có 14,2% câu có điều đúng dài hơn 1024 token (test 30,3%), và khoảng cách chưng cất − BCE trên test dồn ở điều dài. Chưng cất seed 42 lần này được 0,7874, so với 0,7929 khi dò và 0,7902 trong notebook test: thêm bằng chứng cho mức dao động giữa các lần chạy ghi ở mục 6.

#### Chấm lại MaxP trên dev ngày 17/12/2026

Dùng 12 bảng xếp hạng từ ba kernel dev. Đã kiểm tra cả 240 ID và tập 30 ứng viên của từng câu khớp giữa các lượt. KD luôn dùng LR 3e-5, skip 2. Điểm là nDCG@10 trên dev, dùng lại dữ liệu đã chọn cấu hình.

| BCE (LR, skip) | Seed | BCE | KD | KD − BCE | CI95 theo cụm |
|---|---|---:|---:|---:|---|
| 2e-5, 0 | 42 | 0,8083 | 0,8201 | +0,0119 | |
| 2e-5, 0 | 43 | 0,8199 | 0,8235 | +0,0036 | |
| 2e-5, 0 | 44 | 0,8042 | 0,8199 | +0,0157 | |
| 2e-5, 0 | Trung bình 3 seed | 0,8108 | 0,8212 | +0,0104 | [−0,0094, +0,0285] |
| 3e-5, 2 | 42 | 0,8141 | 0,8201 | +0,0060 | |
| 3e-5, 2 | 43 | 0,8088 | 0,8235 | +0,0147 | |
| 3e-5, 2 | 44 | 0,7910 | 0,8199 | +0,0289 | |
| **3e-5, 2** | **Trung bình 3 seed** | 0,8046 | 0,8212 | **+0,0165** | [−0,0046, +0,0365] |

Khi khớp LR và skip, KD cao hơn BCE ở cả ba seed. CI95 vẫn chứa 0 nên chưa đủ bằng chứng quy lợi thế trên test cho riêng loss. Các CI dưới đây và ở bảng trên dùng hiệu ghép cặp trung bình ba seed cho từng câu rồi lấy mẫu lại theo cụm điều luật 10.000 lần (seed 42). CI phản ánh biến động theo cụm trên các lần train đã có.

#### Thay cách sinh nhãn mềm của thầy

Giữ cách chấm trò bằng MaxP, LR 3e-5 và skip 2. Thầy MaxP dùng logit cao nhất qua các cửa sổ và cache riêng. Nhóm dài có ít nhất một điều đúng trên 1.024 token theo tokenizer của thầy. Δ là nDCG@10 của trò học từ thầy MaxP trừ trò học từ thầy 512.

| Nhóm | Câu / cụm | Δ seed 42 / 43 / 44 | Δ trung bình | CI95 theo cụm |
|---|---:|---|---:|---|
| Toàn dev | 240 / 167 | −0,0164 / +0,0026 / +0,0020 | −0,0039 | [−0,0140, +0,0066] |
| Điều dài | 34 / 17 | 0,0000 / +0,0145 / −0,0033 | +0,0037 | [−0,0166, +0,0205] |
| Còn lại | 206 / 150 | −0,0191 / +0,0007 / +0,0029 | −0,0052 | [−0,0163, +0,0067] |

Chưa thấy lợi ích rõ của việc đổi nhãn thầy sang MaxP. Nhóm dài chỉ có 17 cụm và hiệu đổi dấu giữa các seed. Giữ nguyên cấu hình đã đóng băng. Đây là phân tích bổ sung trên dev, không chấm lại test.

Nguồn bổ sung gồm [BCE seed 43 và 44, v2](https://www.kaggle.com/code/ltrngnhn/zalo-rq3-bce-matched-dev) và [thầy MaxP ba seed, v2](https://www.kaggle.com/code/ltrngnhn/zalo-rq3-teacher-maxp-dev). Seed 42 của BCE và đối chứng KD thầy 512 lấy từ kernel lưới ở mục 9.2.

Tái lập từ thư mục `artifacts/zalo-legal` với [script chấm dev](results/dev_bce_maxp.py) và môi trường Python của dự án.

```bash
out=$(mktemp -d)
kaggle kernels output ltrngnhn/zalo-rq3-bce-grid-dev -p "$out" --page-size 200 --file-pattern 'dev-.*(lr3e-05-skip2|lr2e-05-skip0).*maxp.jsonl'
kaggle kernels output ltrngnhn/zalo-rq3-bce-matched-dev/2 -p "$out" --file-pattern 'dev-.*-maxp.jsonl'
kaggle kernels output ltrngnhn/zalo-rq3-teacher-maxp-dev/2 -p "$out" --file-pattern 'dev-(.*-maxp.jsonl|long-ids.json)'
curl -fsSL https://huggingface.co/datasets/GreenNode/zalo-ai-legal-text-retrieval-vn/resolve/12d76d4d04b94ceada970fcfbe7fec20bfa97389/qrels/train.jsonl -o "$out/train.jsonl"
python rq3/results/dev_bce_maxp.py "$out"
```


### 9.3 So các reranker lớn có sẵn ([ltrngnhn/zalo-rq3-big-rerankers](https://www.kaggle.com/code/ltrngnhn/zalo-rq3-big-rerankers))

Câu hỏi: chọn `aiteamrr` làm thầy có hợp lý không. Chấm zero-shot (không train) trên cùng pool RQ3, mã commit 9cdd0a6, T4 fp16, logit thô. Pool test dựng lại trùng pool đã đóng băng 788/788 câu; `aiteamrr` ra lại đúng số bảng chính. Luật đọc ghi trước khi chạy: model khác cao hơn thì chỉ ghi vào hướng phát triển, kết luận RQ3 giữ nguyên. Hiệu so với `aiteamrr` cùng cách đọc, CI95 bootstrap theo cụm câu chung điều đúng (10.000 lần).

Test (788 câu), nDCG@10 / FE@5:

| Model | Tham số | 512 | 1024 | MaxP | ms/câu T4 (512 / 1024 / MaxP) |
|---|---:|---|---|---|---|
| aiteam, không rerank | – | 0,8320 / 715 | | | |
| `AITeamVN/Vietnamese_Reranker` | 568M | **0,8522** / 726 | **0,8837** / 740 | **0,8687** / 747 | 687 / 1498 / 1224 |
| `BAAI/bge-reranker-v2-m3` | 568M | 0,7663 / 678 (−0,086 [−0,141; −0,025]) | 0,7958 / 707 (−0,088 [−0,135; −0,037]) | 0,8214 / 733 (−0,047 [−0,063; −0,028]) | 689 / 1500 / 1237 |
| `Alibaba-NLP/gte-multilingual-reranker-base` | 306M | 0,6917 / 631 (−0,161 [−0,241; −0,086]) | 0,7304 / 674 (−0,153 [−0,203; −0,110]) | 0,7533 / 695 (−0,115 [−0,136; −0,096]) | 326 / 755 / 610 |
| `jinaai/jina-reranker-v2-base-multilingual`* | 278M | 0,7208 / 656 (−0,132 [−0,203; −0,065]) | 0,7491 / 677 (−0,135 [−0,200; −0,074]) | 0,7841 / 709 (−0,085 [−0,104; −0,065]) | 298 / 752 / 551 (Colab) |

Dev (240 câu) cùng thứ tự: `aiteamrr` 0,8052 / 0,8456 / 0,8427; bge 0,7588 / 0,7939 / 0,8026; gte 0,6870 / 0,7281 / 0,7259; jina 0,7254 / 0,7656 / 0,7717.

Kết luận: `aiteamrr` cao nhất ở mọi cách đọc, trên cả dev và test, CI không chứa 0, nên chọn nó làm thầy có bằng chứng. Theo nDCG@10 trên test, cả ba model còn lại đứng **dưới cả baseline không rerank** (0,8320) ở mọi cách đọc.

\* `jina` không nạp được trên Kaggle: mã riêng của model (revision 9cfeff2) import một hàm đã bị xoá trong transformers 5.20.2. Chạy riêng trên Colab T4 (2026-12-14, cùng commit 9cdd0a6 và cùng thư viện cho `aiteamrr`, rồi `transformers<5` cho `jina`); `aiteamrr` chạy lại cùng máy ra đúng 0,8522 / 0,8837 / 0,8687 trên test và 0,8052 / 0,8456 / 0,8427 trên dev, nên hiệu so được tính trong cùng máy. Script: [notebook/colab_jina.py](notebook/colab_jina.py) (chạy bằng `colab run --gpu T4`; bản chạy thật thêm checkpoint tải file về giữa chừng vì máy Colab bị thu hồi nhiều lần, phần tính toán giữ nguyên). ms/câu Colab không so trực tiếp với cột Kaggle; trên Colab `aiteamrr` là 648 / 1418 / 1061. Revision `gte`: 9ba3cad.
