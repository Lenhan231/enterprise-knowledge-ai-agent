# RQ3 — Sinh câu trả lời với ngữ cảnh truy hồi đã đóng băng

**Trạng thái: chưa chạy.** Gói ngữ cảnh đang chờ tạo và ghim SHA-256. Chủ dự án chốt cấu hình RQ1 **BM25 + dense RRF top-30 + mMiniLM rerank top-5** (`hybrid_bm25_dense_rrf30_mminilm_rerank_top5`) cho RQ3.

Dùng cùng 41 mẫu validation có đáp án (sau khi RQ2 bỏ `tls_q067` ngày 2026-12-09, trước đó là 42) và các model trước/sau SFT của [RQ2](../rq2/README.md). Với mỗi mẫu, thay khối gold context bằng năm chunk theo đúng thứ tự xếp hạng đã đóng băng. Hai lượt sinh dùng cùng prompt truy hồi. Test split được giữ đóng băng.

Notebook chỉ tạo ca RQ3 khi `RQ3_CONTEXT_PIN` trỏ đến gói đã duyệt. Gói cần đúng một dòng cho mỗi query validation, đúng method, `split: "dev"` theo hợp đồng riêng của loader và năm chunk khác nhau thuộc corpus đã ghim. [Định dạng gói ngữ cảnh](../docs/CODE_GUIDE.md#notebook-sft)

Dữ liệu, nhãn và dự đoán thật nằm trong gói riêng tư.

## Ghi chú về phiên bản câu hỏi

Top 5 đã đóng băng cho RQ3 lấy từ các lượt RQ1 v20 và v21, tức dataset RQ1 trước v8. Dataset v8 (2026-12-09) viết lại 8 câu hỏi và sửa đáp án của 4 câu khác. Trong đó 10 mã nằm trong dữ liệu RQ2: tám mã thuộc train và hai mã thuộc validation (`tl-manual-q061`, `tls_q129`). Với các mã này, top 5 của RQ3 được tính trên **câu hỏi bản cũ**. Top 5 không được tính lại. Khi báo cáo RQ3 phải nêu rõ sự khác biệt này nếu RQ2 đã cập nhật theo v8.
