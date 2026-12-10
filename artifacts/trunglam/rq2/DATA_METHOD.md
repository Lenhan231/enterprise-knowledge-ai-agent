# Dữ liệu RQ2

Dữ liệu fine-tune và kiểm định câu trả lời tiếng Việt khi đã cấp sẵn đoạn nguồn, trên tài liệu Nhà Thép Trung Lâm. Dữ liệu công khai ở [dataset Kaggle `ltrngnhn/trunglam-rq2-data-20261209`](https://www.kaggle.com/datasets/ltrngnhn/trunglam-rq2-data-20261209) để hội đồng kiểm lại; repo này chứa code, tài liệu và checksum. Bản tải về nạp được bằng `tools/data.py::load` (kiểm `MANIFEST_SHA256`). Gói test riêng tư, không nằm trong dataset công khai.

## Số câu

| Tập | Tổng | 0 đoạn (từ chối) | 1 đoạn | 2 đoạn | từ 3 đoạn |
|---|---:|---:|---:|---:|---:|
| train | 231 | 24 | 166 | 34 | 7 |
| validation | 46 | 5 | 28 | 11 | 2 |

Cột đoạn là số đoạn bằng chứng của câu.

## Bộ test đóng băng

- **Thành phần:** 81 câu, gồm 72 câu test Run01 có đáp án và 9 câu cần từ chối. Bỏ 3 câu loại "hỏi lại cho rõ" vì RQ2 không có nhãn cho hành vi này.
- **Văn bản:** giữ nguyên chữ cũ, không áp các chỉnh sửa của RQ1 v8.
- **Cách dựng:** bằng cùng logic với train và validation (`tools/data.py::split_row`). Gói `rq2-test-v1-20261211` riêng tư, manifest SHA-256 `51d15be1cf5e54ac7c16e326db038740314cbc9755f81d5d416189433ceb5c74`. Lượt sinh trên test bắt buộc ghim manifest này (`--test-manifest-sha256`).
- **Không dùng để chọn gì cả.** Seed 44 và mọi cấu hình đã chốt trên validation trước khi chạy test. 72 câu trả lời được nằm trong bộ 399 câu công khai của RQ1 (đã nêu ở tài liệu RQ1). 9 câu cần từ chối (`tl3k-v2-boundary-…`) không nằm trong bộ 399 đó. Gói test RQ2 không công khai.
- **Trùng lặp với train:** trigram Jaccard lớn nhất giữa câu hỏi test và câu hỏi train là 0,443. Prompt dài nhất 1.685 token, dưới giới hạn đầu vào 1.888 token.

## Mỗi mẫu có gì

Câu hỏi, 5 đoạn nguồn (một mẫu train có 6) gồm đoạn bằng chứng lẫn đoạn gây nhiễu, và đáp án mẫu dẫn `[S#]`. Câu không trả lời được dùng câu từ chối cố định. Biến thể lỗi gõ không có trong bộ này.

| File | Nội dung |
|---|---|
| `train.jsonl`, `validation.jsonl` | `id`, `question`, `context` (các đoạn có `chunk_id`, `text`, theo thứ tự `[S1]`, `[S2]`…), `answer`. |
| `train.metadata.jsonl`, `validation.metadata.jsonl` | `id`, `split`, `answerable`, `gold_evidence_ids`, ghép theo `id`. |
| `manifest.json` | Schema `rq2-clean-v2`, số dòng, SHA-256 từng file, và `edits_sha256`. |

Ví dụ giả lập:

```json
{"id":"demo-01","question":"Bảo hành bao lâu?","context":[{"chunk_id":"demo-chunk","text":"Tài liệu:\nThiết bị được bảo hành 12 tháng."}],"answer":"Bảo hành 12 tháng [S1]."}
```

Prompt không nằm trong dữ liệu mà ở `config.py`, giống hệt prompt production (SHA-256 `a46a8c2c…`, có test kiểm). Code điền nguồn và câu hỏi vào prompt rồi gửi **một** user message như production.

## Citation

Production chặn câu trả lời không có `[S#]` hoặc dẫn mã nguồn không được cấp, nên train và sinh giữ `[S#]`. Trước khi chấm, `[S#]` được cắt khỏi câu model sinh lẫn đáp án chuẩn, giống nhau cho Base và Fine-tuned. Citation là điều kiện đưa lên production, không phải điểm RQ2.

## Chống rò rỉ giữa train và validation

| Kiểm tra | Kết quả |
|---|---|
| Trùng ID | 0 |
| Trùng đoạn bằng chứng | 0 |
| Đoạn bằng chứng của tập này nằm trong ngữ cảnh tập kia | 0 |
| Tài liệu chứa bằng chứng có ở cả hai tập | 0 |
| Cặp câu hỏi giống nhau từ 85% (so ký tự; cao nhất 61,5%) | 0 |
| Đoạn gây nhiễu dùng chung | **Có:** 74 trong 132 đoạn ngữ cảnh của validation cũng có trong train |

Chưa kiểm: câu hỏi trùng ý nhưng khác chữ. Trùng lặp với bộ test: xem mục Bộ test đóng băng.

## Duyệt và sửa dữ liệu

- **Lượt trước:** An xem 47/279 mẫu khi chấm RQ1 (40 train, 7 validation): 43 giữ, 3 sửa, 1 bỏ.
- **Lượt hiện tại:** 232 mẫu còn lại chia cho An, Huy và Nhân; 50 mẫu chung cả ba. Đủ ba phiếu (An 111, Huy 111, Nhân 110 mẫu). Trên 50 mẫu chung, cả ba giống nhau ở 40 mẫu (80%); Fleiss kappa 0,10 cho keep/edit/drop. Kappa thấp vì gần như mọi quyết định là "keep", nên chỉ báo cùng tỷ lệ đồng thuận. Các phiếu không mù hoàn toàn: Nhân đã xem kết quả sàng lọc sơ bộ bằng AI ở một số mẫu chung.
- **Quy tắc áp dụng:** mẫu chung theo đa số (2/3 trở lên cùng sửa thì sửa; chỉ 1 người phản đối thì giữ). Mẫu một người chấm: áp dụng sửa khi người chấm viết sẵn chữ cụ thể. Đề nghị bỏ thì bỏ. Câu thiếu chữ sửa cụ thể hoặc mâu thuẫn với câu hỏi thì chưa áp dụng.
- **Đã áp dụng:** 9 mẫu sửa (`tl-audit-q026`, `tl_q07`, `tl-manual-q129`, `tl_q05`, `tl3k-q111`, `tl3k-q175`, `tl-manual-q007`, `tl-manual-q026`, `tl1000-q061`; ba mẫu cuối đối chiếu lại với đoạn nguồn trước khi sửa), 2 mẫu từ chối đổi chữ câu hỏi (`tl3k-v2-boundary-086`, `-100`), và bỏ 2 mẫu: một train, một validation.
- **Đã đối chiếu nguồn và giữ nguyên:** `tl3k-v2-q162` (An đề nghị bỏ; đáp án có đủ trong hai đoạn nguồn liền nhau nên vẫn đúng), `tl-audit-q067` và `tls_q068` (đáp án đề xuất lệch câu hỏi), và 5 mẫu một người sửa, hai người giữ (`tl-audit-q020`, `tl1000-q041`, `tl3k-q119`, `tl3k-v2-boundary-069`, `tl3k-v2-boundary-088`).
- **Đồng bộ với RQ1:** RQ1 (Kaggle `trunglam-rq1-eval-20261205`, từ v8) là nguồn chuẩn cho chữ của các id dùng chung. Ngày 2026-12-09, 10 id (8 train, 2 validation) đổi theo RQ1 v8: nhãn, ngữ cảnh và split không đổi. RQ3 đã đóng băng giữ chữ cũ của 10 id này.

## Dựng lại và ghim

`python -m tools.data GOI_GOC THU_MUC_MOI --edits edits.tsv`, chạy từ thư mục này, in checksum manifest; phải khớp `MANIFEST_SHA256` trong `config.py`. `GOI_GOC` là gói nguồn có `train.jsonl` và `validation.jsonl` đúng `SOURCE_SHA256`. `edits.tsv` (cột `id`, `question`, `answer`, `drop`; ô trống là giữ nguyên, `drop=1` là bỏ mẫu) là file sửa riêng; repo chỉ ghim `EDITS_SHA256`, còn kết quả cuối đã nằm trong dataset công khai. Gói nguồn trước khi sửa không công khai, nên người ngoài kiểm lại bằng `load` và checksum, không dựng lại từ đầu. Câu trả lời mới tự giữ các mã `[S#]` cuối câu cũ. `tools/data.py::load` kiểm checksum và trả mẫu theo đúng định dạng train.

## Giới hạn

- Đáp án mẫu viết một lần, chưa có hai người độc lập duyệt toàn bộ.
- Đoạn gây nhiễu dùng chung giữa hai tập có thể làm validation dễ hơn thực tế.
- Thông tin chỉ có trong ảnh hoặc tệp đính kèm không nằm trong đoạn nguồn.
- Đáp án mẫu là một cách trả lời ngắn, không phải mọi ý đúng nguồn. Vì người chấm không thấy nguồn, một câu đúng nguồn nhưng có thêm ý sẽ không được tính thêm điểm, xem [giới hạn của điểm RQ2](README.md#giới-hạn-của-điểm-rq2).
