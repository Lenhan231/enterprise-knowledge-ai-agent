# RQ3 — Sinh câu trả lời với ngữ cảnh truy hồi đã đóng băng

**Trạng thái: chưa chạy.** Gói ngữ cảnh đã dựng cục bộ (riêng tư), chờ duyệt và ghim SHA-256 qua `RQ3_CONTEXT_PIN`. Chủ dự án chốt cấu hình RQ1 **BM25 + dense RRF top-30 + mMiniLM rerank top-5** (`hybrid_bm25_dense_rrf30_mminilm_rerank_top5`) cho RQ3.

Dùng cùng 41 mẫu validation có đáp án (sau khi RQ2 bỏ `tls_q067` ngày 2026-12-09, trước đó là 42) và các model trước/sau SFT của [RQ2](../rq2/README.md). Với mỗi mẫu, thay khối gold context bằng năm chunk theo đúng thứ tự xếp hạng đã đóng băng. Hai lượt sinh dùng cùng prompt truy hồi. Test split được giữ đóng băng.

Notebook chỉ tạo ca RQ3 khi `RQ3_CONTEXT_PIN` trỏ đến gói đã duyệt. Gói cần đúng một dòng cho mỗi query validation, đúng method, `split: "dev"` theo hợp đồng riêng của loader và năm chunk khác nhau thuộc corpus đã ghim. [Định dạng gói ngữ cảnh](../docs/CODE_GUIDE.md#notebook-sft)

Dữ liệu, nhãn và dự đoán thật nằm trong gói riêng tư.

## Ghi chú về phiên bản câu hỏi

Top 5 cho RQ3 được ghim vào lượt RQ1 notebook v24, run `trunglam-rq1-kaggle-expanded-20261207T030316Z-d502bf3e` (dataset v7, câu hỏi bản trước v8), file `predictions.jsonl` SHA-256 `f2db3d77467c…` (đầy đủ trong manifest của gói riêng tư), corpus SHA-256 `4cd701051ea2c51d41aee9b5f4387ce7f98660f7c1e552ea0b9c3fde9f8aafa4`. Không còn file nào của lượt v20/v21; chủ dự án duyệt ghim v24 ngày 2026-12-10. Chọn v25 sẽ đổi 3/41 dòng, v26–v28 đổi 5/41 dòng. Gói ngữ cảnh gồm 41 dòng validation có đáp án. Dataset v8 (2026-12-09) viết lại 8 câu hỏi và sửa đáp án của 4 câu khác. Trong đó 10 mã nằm trong dữ liệu RQ2: tám mã thuộc train và hai mã thuộc validation (`tl-manual-q061`, `tls_q129`). Với các mã này, top 5 được tính trên **câu hỏi bản cũ** và không được tính lại. Khi báo cáo RQ3 phải nêu rõ sự khác biệt này nếu RQ2 đã cập nhật theo v8.
