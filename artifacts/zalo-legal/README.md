# Zalo Legal: truy hồi nhỏ, fine-tune embedding và reranker

Hướng mới của đề tài (2026-12-11). Ba câu đầu chạy trên dữ liệu công khai Zalo Legal; câu cuối áp kết quả lên bộ Trung Lâm.

| RQ | Câu hỏi | Thư mục |
|---|---|---|
| RQ1 | Với một GPU T4, các phương pháp truy hồi công khai đánh đổi chất lượng và chi phí ra sao trên văn bản luật tiếng Việt, và hỏng ở loại câu nào? | [`rq1/`](rq1/) |
| RQ2 | Fine-tune embedding trên tập train Zalo có hơn dense và hybrid công khai tốt nhất của RQ1 không? | `rq2/` (chưa làm) |
| RQ3 | Fine-tune reranker có hơn reranker công khai không, và gộp với RQ2 có cộng thêm lợi thế không? | `rq3/` (chưa làm) |
| RQ4 | Pipeline cuối từ RQ1–RQ3 trên 399 câu Trung Lâm: (A) train trên Zalo, dùng luôn; (B) train tiếp trên Trung Lâm bằng 5-fold chia theo trang nguồn. So với pipeline đang dùng (343/399) | `rq4/` (chưa làm) |

Thư mục `../trunglam/` giữ nguyên, phần RQ1 ở đó đã đóng băng. Code ở đây chỉ import lại các hàm của `../trunglam/rq1/` (BM25, RRF, rerank, chấm điểm), không sửa chúng.

## Dữ liệu

[GreenNode/zalo-ai-legal-text-retrieval-vn](https://huggingface.co/datasets/GreenNode/zalo-ai-legal-text-retrieval-vn), revision `12d76d4d04b94ceada970fcfbe7fec20bfa97389`.

- Kho: 61.425 điều luật (3.271 văn bản). Tiêu đề điều được ghép vào nội dung (quy ước BEIR), như lần chạy ngày 2026-12-09.
- `queries.jsonl` có 3.196 câu, đúng bằng số câu có nhãn của tập train Zalo AI 2021. Nghĩa là cả train lẫn test của GreenNode đều cắt từ tập train gốc của cuộc thi.
- `qrels/test.jsonl`: 788 câu có nhãn dương (793 cặp). Đây là tập test của RQ1–RQ3.
- `qrels/train.jsonl`: 2.432 câu (2.505 cặp).
- GreenNode chia theo điều luật: không điều luật đúng nào của test là điều luật đúng của câu train nào (0/447). Model fine-tune vì vậy không thể học thuộc đáp án test.
- **24 câu có mặt ở cả train và test** (cùng ID, cùng chữ, nhưng gán điều luật khác nhau). Thêm 15 câu train gần trùng chữ với một câu test (Jaccard tập từ ≥ 0,8). RQ1 không train nên không bị ảnh hưởng.

## Chia train/dev chung cho RQ2 và RQ3

[`split.py`](split.py) (seed 42, chạy lại cho cùng kết quả): bỏ 24 + 15 câu trên, gom các câu train dùng chung điều luật thành nhóm, rồi đưa nguyên nhóm vào dev đến khi dev đủ 10%. Kết quả: **2.153 train, 240 dev**, dev không chung điều luật nào với train, giống quan hệ giữa train và test. Test 788 câu chỉ mở một lần lúc cuối mỗi RQ.

```bash
python artifacts/zalo-legal/split.py split.json   # chỉ ghi ID câu hỏi
```

## Rò rỉ ở model công khai

| Model | Đã train trên Zalo? | Xử lý |
|---|---|---|
| [bkai-foundation-models/vietnamese-bi-encoder](https://huggingface.co/bkai-foundation-models/vietnamese-bi-encoder) | Có: model card ghi 80% tập train Zalo 2021. Test GreenNode cắt từ cùng tập đó, nên model gần như chắc đã thấy phần lớn câu test. | Chạy và báo riêng, đánh dấu "rò rỉ"; không được chọn làm baseline tốt nhất |
| [AITeamVN/Vietnamese_Embedding](https://huggingface.co/AITeamVN/Vietnamese_Embedding), [AITeamVN/Vietnamese_Reranker](https://huggingface.co/AITeamVN/Vietnamese_Reranker) | Model card ghi không train trên tập này | Dùng bình thường, ghi rõ đây là lời tác giả |
| bge-m3, bge-reranker-v2-m3, multilingual-e5-base, MiniLM, mMiniLM | Không công bố có Zalo | Dùng bình thường |
