# Dữ liệu RQ2

Dữ liệu fine-tune và kiểm định câu trả lời tiếng Việt khi đã cấp sẵn đoạn nguồn, trên tài liệu Nhà Thép Trung Lâm. Dữ liệu là bản **Private** trên Kaggle; repo này chỉ chứa code, tài liệu và checksum.

## Số câu

| Tập | Tổng | 0 đoạn (từ chối) | 1 đoạn | 2 đoạn | từ 3 đoạn |
|---|---:|---:|---:|---:|---:|
| train | 232 | 24 | 167 | 34 | 7 |
| validation | 47 | 5 | 29 | 11 | 2 |

Cột đoạn là số đoạn bằng chứng của câu. Tập test là 72 câu Run01 đã đóng băng, không nằm trong repo và không đọc trước bước cuối.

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

Chưa kiểm: câu hỏi trùng ý nhưng khác chữ, và trùng với 72 câu test.

## Duyệt và sửa dữ liệu

- **Lượt trước:** An xem 47/279 mẫu khi chấm RQ1 (40 train, 7 validation): 43 giữ, 3 sửa, 1 bỏ.
- **Lượt hiện tại:** 232 mẫu còn lại chia cho An, Huy và Nhân; 50 mẫu chung cả ba để tính kappa. Đã nhận phiếu của An (111 mẫu) và Nhân (110 mẫu); chờ Huy. **Chưa có kappa chính thức** và chưa áp dụng các sửa từ lượt này.
- **Đồng bộ với RQ1:** RQ1 (Kaggle `trunglam-rq1-eval-20261205`, từ v8) là nguồn chuẩn cho chữ của các id dùng chung. Ngày 2026-12-09, 10 id (8 train, 2 validation) đổi theo RQ1 v8: nhãn, ngữ cảnh và split không đổi. RQ3 đã đóng băng giữ chữ cũ của 10 id này.

## Dựng lại và ghim

`python -m tools.data GOI_GOC THU_MUC_MOI --edits edits.tsv`, chạy từ thư mục này, in checksum manifest; phải khớp `MANIFEST_SHA256` trong `config.py`. `GOI_GOC` là gói nguồn có `train.jsonl` và `validation.jsonl` đúng `SOURCE_SHA256`. `edits.tsv` (cột `id`, `question`, `answer`; ô trống là giữ nguyên) là file riêng, không đưa lên repo vì chứa chữ của dữ liệu; repo chỉ ghim `EDITS_SHA256`. Câu trả lời mới tự giữ các mã `[S#]` cuối câu cũ. `tools/data.py::load` kiểm checksum và trả mẫu theo đúng định dạng train.

## Giới hạn

- Đáp án mẫu viết một lần, chưa có hai người độc lập duyệt toàn bộ.
- Đoạn gây nhiễu dùng chung giữa hai tập có thể làm validation dễ hơn thực tế.
- Thông tin chỉ có trong ảnh hoặc tệp đính kèm không nằm trong đoạn nguồn.
