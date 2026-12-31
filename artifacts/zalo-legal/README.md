# Zalo Legal: truy hồi nhỏ, fine-tune embedding và reranker

> **ĐÓNG BĂNG 17/12/2026 (FREEZE).** Mọi thí nghiệm RQ1–RQ4 đã dừng. Số của RQ1–RQ4 trong báo cáo lấy từ thư mục này ở trạng thái commit freeze cuối 18/12/2026 (`9bf7148b`); mốc đóng băng gốc là `3628773`. Sau mốc gốc chỉ có ba nhóm thay đổi, không đổi số chính của RQ1, RQ3, RQ4:
>
> 1. 17/12: người đọc thứ hai (Huy) hoàn tất phiếu đọc tay 50 câu trượt của RQ1, đồng ý 38/50, κ = 0,698.
> 2. 18/12: thống nhất 12 câu hai người đọc lệch nhau. Claude đề xuất, chủ đề tài chốt (cột `nhom_thong_nhat` của [phiếu](rq1/results/v2-test/human-read/)).
> 3. RQ2 chấm lại G + BM25 hybrid với đủ top-100 điểm dense (w = 0,3 chọn trên dev), thêm báo cáo test đã khoá ([rq2/README.md](rq2/README.md)).
>
> Không chạy thêm, không sửa kết quả; chỉ được thêm ghi chú hoặc sửa lỗi chữ, và phải ghi ngày. Không còn việc mở. Các mục "nếu mở lại" trong [tasks/README.md](tasks/README.md) chỉ ghi là hạn chế.
>
> _Ghi chú 25/12/2026:_ hai thư mục được thêm sau mốc đóng băng, để riêng và không đổi số RQ1–RQ4: [`extra-voyage/`](extra-voyage/README.md) (thí nghiệm bổ sung, 19–24/12) và [`rq5/`](rq5/README.md) (tài liệu doanh nghiệp, từ 22/12). Đoạn này được tách dòng cho dễ đọc và ghi rõ hash của commit freeze cuối; nội dung giữ nguyên.
>
> _Ghi chú 30/12/2026:_ thêm [`rq5-luat/`](rq5-luat/README.md): 100 file thật của ngành tư pháp (Sở Tư pháp các tỉnh, văn bản hợp nhất trên datafiles.chinhphu.vn), cùng khuôn `documents.csv` với `rq5/`. Chỉ là dữ liệu, chưa có câu hỏi hay kết quả chạy.
>
> _Ghi chú 31/12/2026 (sau freeze, bổ sung):_ [`rq5-luat/`](rq5-luat/README.md#kết-quả-phần-1-7-cấu-hình-như-rq5-31122026) có 100 câu hỏi (An duyệt đủ, Nhân duyệt Q001–Q072) và kết quả 7 cấu hình như RQ5 trên T4, file đọc bằng bước parse của luồng upload: B 0.626, E 0.616, C 0.611, D 0.606, S0 0.558 nDCG@10; D − S0 chưa xác nhận. File gốc không có trong repo, chỉ có link. Không đổi số RQ1–RQ4.

Ba câu đầu dùng dữ liệu công khai Zalo Legal. RQ4 kết hợp hai thành phần đã fine-tune, đánh giá trên Zalo Legal, rồi kiểm tra cấu hình đã chốt đó trên 7 bộ dữ liệu công khai khác nguồn: văn bản luật ALQAC và ba miền ngoài luật (chăm sóc khách hàng, giáo dục, y tế). Không train thêm trên các bộ này.

| RQ | Câu hỏi | Thư mục |
|---|---|---|
| RQ1 | Với một GPU T4, các phương pháp truy hồi công khai đánh đổi chất lượng và chi phí ra sao trên văn bản luật tiếng Việt, và hỏng ở loại câu nào? | [`rq1/`](rq1/) |
| RQ2 | Fine-tune embedding trên tập train Zalo có hơn dense và hybrid công khai tốt nhất của RQ1 không? | [`rq2/`](rq2/README.md) (đóng băng 17/12; G + BM25 hybrid chấm lại sau mốc đóng băng) |
| RQ3 | Thêm reranker có cải thiện truy hồi trên cùng pool `aiteam` không? Reranker nhỏ sau chưng cất gần tới mức nào so với reranker lớn về chất lượng và độ trễ? | [`rq3/`](rq3/README.md) (đóng băng 2026-12-13; chấm lại MaxP trên dev ngày 17/12) |
| RQ4 | Embedding RQ2 và reranker RQ3 có cộng dồn không, và pipeline nhỏ sau chưng cất có giữ được chất lượng khi chuyển sang văn bản luật khác nguồn (ALQAC) và các miền ngoài luật không? | [`rq4/`](rq4/README.md) (đã chạy 15–16/12, audit và đóng băng 16/12; ngoài Zalo: 7 bộ công khai, 3 seed) |
| RQ5 | Khi tài liệu doanh nghiệp nhiều định dạng đi qua luồng upload thật, thứ hạng các cấu hình ở RQ1–RQ4 có còn giữ không, và hệ thống trả lời đúng, có nguồn, đúng quyền tới mức nào? | [`rq5/`](rq5/README.md) (thêm 22/12/2026 sau mốc đóng băng; không dùng dữ liệu Zalo, không đổi số RQ1–RQ4; đã có kết quả tìm kiếm của 7 cấu hình và bước viết lại câu hỏi, chưa chấm câu trả lời của LLM; cập nhật 25/12) |

Thư mục khác: [`eval/`](eval/README.md) là code chấm chung, [`extra-voyage/`](extra-voyage/README.md) là thí nghiệm bổ sung sau đóng băng (so với Voyage, độ trễ, BM25), [`tasks/`](tasks/README.md) là danh sách việc rà soát 17/12.

## Đối chiếu với báo cáo

_Thêm 25/12/2026._ Báo cáo gộp năm câu hỏi của repo thành phần chọn baseline và ba câu hỏi. Repo giữ số cũ, nên cùng một số có thể chỉ hai việc khác nhau.

| Thư mục trong repo | Trong báo cáo |
|---|---|
| `rq1` | Phần chọn baseline, không đánh số |
| `rq2` | RQ1, phần embedding nhỏ |
| `rq3` | RQ1, phần reranker nhỏ |
| `rq4` | RQ1, phần ghép hai model nhỏ; và RQ2, các bộ dữ liệu khác |
| `rq5` | RQ3, tài liệu doanh nghiệp và cấu hình cho server |
| `extra-voyage` | Số đo bổ sung cho RQ2 và RQ3 |

## Từ và ký hiệu dùng chung

_Thêm 25/12/2026._

- **Embedding (dense):** đổi câu hỏi và văn bản thành vector, rồi tìm văn bản gần câu hỏi nhất. **BM25:** tìm theo từ trùng nhau. **Hybrid** (tên bắt đầu bằng `hyb_`): gộp hai cách trên. **Reranker:** đọc lại các văn bản đầu bảng (thường là 30) và xếp hạng lại.
- **`aiteam`**, **`aiteamrr`:** embedding và reranker công khai của AITeamVN, 568 triệu tham số mỗi model.
- **"RQ2" và "RQ3" trong tên cấu hình** là hai model nhỏ của nhóm: embedding e5-small train ở RQ2 và reranker mMiniLM train ở RQ3. "RQ2 + RQ3" là dùng cả hai.
- **Chưng cất:** model nhỏ ("trò") học theo điểm của model lớn ("thầy").
- **512:** chỉ đọc 512 token đầu của văn bản. **MaxP:** cắt văn bản dài thành nhiều cửa sổ 512 token gối nhau, lấy điểm của cửa sổ cao nhất.
- **nDCG@10** (từ 0 đến 1): điều đúng đứng càng cao trong top 10 thì điểm càng cao. **FE@5** (full_evidence@5): số câu, hoặc tỷ lệ câu, có đủ mọi điều đúng trong top 5. **hit@1:** kết quả đứng đầu có đúng không. **recall@30:** tỷ lệ điều đúng nằm trong top 30.
- **CI95:** khoảng tin cậy 95%. Khoảng của một hiệu số chứa 0 nghĩa là chưa đủ để kết luận hai bên khác nhau, không có nghĩa là hai bên bằng nhau. **CI theo cụm:** các câu hỏi chung điều luật được tính thành một nhóm. **Holm:** cách chỉnh p khi so nhiều cặp cùng lúc. **TOST ±0,03:** phép thử "tương đương", chỉ đạt khi cả khoảng tin cậy 90% nằm trong ±0,03.
- **seed 42, 43, 44** (viết tắt s42, s43, s44): ba lần train cùng cấu hình. **κ (kappa):** mức đồng ý giữa hai người đọc, đã trừ phần trùng ngẫu nhiên.

Các mã cấu hình dùng ở `extra-voyage` và `rq5`:

| Mã | Embedding | Reranker |
|---|---|---|
| A | `aiteam`, 512 token đầu | `aiteamrr`, 512 token đầu |
| B | `aiteam` | `aiteamrr` |
| C | `aiteam` | RQ3 |
| D | RQ2 | RQ3 |
| E | RQ2 | `aiteamrr` |
| F | `aiteam` | không |
| G | RQ2 | không |
| S0 | multilingual-e5-base gốc | mMiniLM gốc |

Trừ A, văn bản dài được đọc bằng MaxP. Ở `rq2/`, các chữ C, F, G là tên thí nghiệm, không phải mã trong bảng này. Embedding "RQ2" ở đây là model của thí nghiệm G (c).

Thư mục `../trunglam/` giữ nguyên, phần RQ1 ở đó đã đóng băng. Code ở đây chỉ import lại các hàm của `../trunglam/rq1/` (BM25, RRF, rerank, chấm điểm), không sửa chúng.

## Dữ liệu

[GreenNode/zalo-ai-legal-text-retrieval-vn](https://huggingface.co/datasets/GreenNode/zalo-ai-legal-text-retrieval-vn), revision `12d76d4d04b94ceada970fcfbe7fec20bfa97389`.

- Kho: 61.425 điều luật (3.271 văn bản). Tiêu đề điều được ghép vào nội dung (quy ước BEIR), như lần chạy ngày 2026-12-09.
- `queries.jsonl` có 3.196 câu, đúng bằng số câu có nhãn của tập train Zalo AI 2021. Nghĩa là cả train lẫn test của GreenNode đều cắt từ tập train gốc của cuộc thi.
- `qrels/test.jsonl`: 788 câu có nhãn dương (793 cặp). Đây là tập test của RQ1–RQ3.
- `qrels/train.jsonl`: 2.432 câu (2.505 cặp).
- GreenNode chia theo điều luật: không điều luật đúng nào của test là điều luật đúng của câu train nào (0/447). Điều đã kiểm chỉ là: 0/447 ID điều đúng của test trùng ID điều đúng của train. Như vậy model fine-tune không thấy cặp (câu, điều đúng) của test lúc train, nhưng vẫn còn đường lộ chưa loại trừ: model gốc có thể đã thấy văn bản luật khi pretrain; cùng nội dung có thể nằm ở điều khác ID (kho có 715 nhóm điều trùng chữ khác ID, xem [rq1/README.md](rq1/README.md)); điều đúng của test có thể xuất hiện làm negative khi đào hard negative; và câu hỏi train/test có thể chung khuôn mẫu (ghi chú 17/12, sau audit ngoài; câu cũ "không thể học thuộc đáp án test" nói quá).
- **24 câu có mặt ở cả train và test** (cùng ID, cùng chữ, nhưng gán điều luật khác nhau). Thêm 15 câu train gần trùng chữ với một câu test (Jaccard tập từ ≥ 0,8). RQ1 không train nên không bị ảnh hưởng.

## Chia train/dev chung cho RQ2 và RQ3

[`split.py`](split.py) (seed 42, chạy lại cho cùng kết quả): bỏ 24 + 15 câu trên, gom các câu train dùng chung điều luật thành nhóm, rồi đưa nguyên nhóm vào dev đến khi dev đủ 10%. Kết quả: **2.153 train, 240 dev**, dev không chung điều luật nào với train, giống quan hệ giữa train và test. Cả bốn RQ dùng lại cùng 788 câu test Zalo.

**Lịch sử chọn baseline RQ1.** [V1](rq1/results/metrics.json) so 33 cấu hình trên test và chọn `hyb_aiteam+aiteamrr` (731/788 FE@5). Sau khi đã xem kết quả đó, [V2](rq1/results/v2-dev-selection/metrics.json) chọn `aiteam` trên dev (211/240, so với 207/240 của hybrid có reranker). Trong [51 cấu hình V2 trên test](rq1/results/v2-test/metrics.json), hai hệ thống lần lượt đạt 715 và 731/788. Trường `selection` của bảng test chỉ mô tả thứ hạng. V2 tách bước chọn baseline sang dev, nhưng 788 câu này đã được xem ở V1 nên không thể coi là tập kiểm chứng độc lập cho thiết kế V2.

```bash
python artifacts/zalo-legal/split.py split.json   # chỉ ghi ID câu hỏi
```

Ba điều cần biết khi đọc kết quả (kiểm 16/12 trên đúng revision và split trên, kernel [anquocc/zalo-split-check](https://www.kaggle.com/code/anquocc/zalo-split-check)):

- **Nghị định 100/2019/NĐ-CP chiếm 26,1% test** (206/788 câu), nhưng chỉ 8,5% train (183/2.153) và 9,6% dev (23/240). Bốn điều có nhiều câu nhất trong test đều thuộc nghị định này: Điều 5 (83 câu), Điều 6 (73), Điều 15 (30), Điều 23 (13). Các điều này dài, nên model đọc 512 token đầu bị thiệt ở test nhiều hơn ở dev. Đây là một lý do số dev và số test có thể đổi chiều.
- `split.py` chỉ lọc câu gần trùng giữa train và **test** (Jaccard ≥ 0,8). Giữa train và dev còn 2 cặp ≥ 0,8 và 14 cặp trong [0,65; 0,8). Giữa train và test còn 53 cặp trong [0,65; 0,8), phần lớn là câu cùng khuôn hỏi về các điều kề nhau của cùng một văn bản; không có cặp nào ≥ 0,8.
- Các câu trong test không độc lập: 788 câu chỉ dùng 447 điều đúng. CI bootstrap theo câu vì vậy hẹp hơn CI bootstrap theo cụm điều.

## Quy ước cho RQ2 (embedding) và RQ3 (reranker)

RQ2 và RQ3 làm song song, hai người. Người làm được tự chọn model nền, cách lấy hard negative, loss, siêu tham số và số epoch. Năm điều dưới đây phải giữ chung, để bảng 2×2 (embedding × reranker) và RQ4 ghép được:

1. **Dữ liệu.** Chỉ train trên 2.153 câu train và chỉ chọn mọi thứ (checkpoint, siêu tham số, cách lấy negative) trên 240 câu dev, theo [`split.py`](split.py). Hard negative chỉ lấy từ câu train. Khóa cấu hình của từng RQ trước khi chấm test. Ghi riêng các phân tích sau khi đã xem test.
2. **Model nền.** Phải công khai và không rò rỉ: **không dùng bkai** (đã train trên Zalo, xem mục dưới).
3. **Chấm.** Dùng [`eval/score.py`](eval/), so với baseline RQ1 bằng `--reference`. Không tự viết code chấm khác.
4. **Ghi trước khi mở test.** Viết cấu hình cuối và dự đoán kết quả vào README của `rq2/` hoặc `rq3/` (có ngày), commit, rồi mới chạy test. Chạy 3 seed.
5. **Nộp lại.**
   - checkpoint model (Kaggle dataset hoặc Hugging Face, private cũng được);
   - file xếp hạng trên test theo định dạng của `eval/score.py` (top 100 cho embedding, top 30 đã xếp lại cho reranker);
   - script train chạy lại được từ đầu, để RQ4 và người sau tái lập được model.

RQ3 dùng cùng top-30 từ `aiteam` dense riêng cho mọi reranker. Baseline được chọn trên dev RQ1 trước khi chạy test RQ3. Xem cấu hình đã chốt và cách tái chấm trong [README RQ3](rq3/README.md).

## Rò rỉ ở model công khai

| Model | Đã train trên Zalo? | Xử lý |
|---|---|---|
| [bkai-foundation-models/vietnamese-bi-encoder](https://huggingface.co/bkai-foundation-models/vietnamese-bi-encoder) | Có: model card ghi 80% tập train Zalo 2021. Test GreenNode cắt từ cùng tập đó, nên model gần như chắc đã thấy phần lớn câu test. | Chạy và báo riêng, đánh dấu "rò rỉ"; không được chọn làm baseline tốt nhất |
| [AITeamVN/Vietnamese_Embedding](https://huggingface.co/AITeamVN/Vietnamese_Embedding), [AITeamVN/Vietnamese_Reranker](https://huggingface.co/AITeamVN/Vietnamese_Reranker) | Model card ghi không train trên tập này. Nhưng card không công bố dữ liệu train (chỉ ghi khoảng 300 nghìn và 1,1 triệu bộ ba), và tác giả tự đánh giá model trên chính toàn bộ tập train Zalo 2021, nơi GreenNode cắt test ra. Không kiểm được | Dùng bình thường, ghi rõ đây là lời tác giả |
| bge-m3, bge-reranker-v2-m3, multilingual-e5-base, MiniLM, mMiniLM | Không công bố có Zalo | Dùng bình thường |
