# RQ2: bộ clean schema

Dataset Kaggle `ltrngnhn/trung-lam-rq2-clean-schema-review`: `train.jsonl` (232), `validation.jsonl` (47), mỗi file có `.metadata.jsonl` ghép theo `id`, và `manifest.json`.

Dữ liệu (ví dụ giả lập):

```json
{"id":"demo-01","question":"Bảo hành bao lâu?","context":[{"chunk_id":"demo-chunk","text":"Tài liệu:\nThiết bị được bảo hành 12 tháng."}],"answer":"Bảo hành 12 tháng [S1]."}
```

Metadata: `id`, `split`, `answerable`, `gold_evidence_ids`. Prompt nằm trong `clean_schema.py`; code điền nguồn và câu hỏi vào đó rồi gửi một user message như production.

Dựng lại từ gói gốc: `python -m artifacts.trunglam.rq2.data.clean_schema GOI_GOC THU_MUC_MOI --edits edits.tsv --edits-sha256 EDITS_SHA256`. Lệnh in checksum manifest, phải khớp `MANIFEST_SHA256`.

`edits.tsv` (cột `id`, `question`, `answer`; ô trống là giữ nguyên) là file riêng, không đưa lên repo vì chứa chữ của dữ liệu; repo chỉ ghim checksum. Câu trả lời mới tự giữ lại các mã `[S#]` ở cuối câu cũ. Lần sửa đầu (2026-12-09) đồng bộ 10 id với RQ1 v8: 8 id train và 2 id validation; nhãn, ngữ cảnh và split không đổi.

Train: `python -m artifacts.trunglam.rq2.runner.sft --data-dir DIR --out-dir DIR`.
