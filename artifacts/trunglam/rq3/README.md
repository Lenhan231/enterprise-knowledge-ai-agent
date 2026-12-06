# RQ3 — Sinh câu trả lời với ngữ cảnh truy hồi đã đóng băng

**Trạng thái: chưa chạy.** Gói ngữ cảnh đang chờ tạo và ghim SHA-256. Chủ dự án chốt cấu hình RQ1 **BM25 + dense RRF top-30 + mMiniLM rerank top-5** (`hybrid_bm25_dense_rrf30_mminilm_rerank_top5`) cho RQ3.

Dùng cùng 42 mẫu validation và các model trước/sau SFT của [RQ2](../rq2/README.md). Với mỗi mẫu, thay khối gold context bằng năm chunk theo đúng thứ tự xếp hạng đã đóng băng. Hai lượt sinh dùng cùng prompt truy hồi. Test split được giữ đóng băng.

Notebook chỉ tạo ca RQ3 khi `RQ3_CONTEXT_PIN` trỏ đến gói đã duyệt. Gói cần đúng một dòng cho mỗi query validation, đúng method, `split: "dev"` theo hợp đồng riêng của loader và năm chunk khác nhau thuộc corpus đã ghim. [Định dạng gói ngữ cảnh](../docs/CODE_GUIDE.md#notebook-sft)

Dữ liệu, nhãn và dự đoán thật nằm trong gói riêng tư.
