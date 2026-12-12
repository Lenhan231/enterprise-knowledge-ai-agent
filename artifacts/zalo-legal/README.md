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

## Quy ước cho RQ2 (embedding) và RQ3 (reranker)

RQ2 và RQ3 làm song song, hai người. Người làm được tự chọn model nền, cách lấy hard negative, loss, siêu tham số và số epoch. Năm điều dưới đây phải giữ chung, để bảng 2×2 (embedding × reranker) và RQ4 ghép được:

1. **Dữ liệu.** Chỉ train trên 2.153 câu train và chỉ chọn mọi thứ (checkpoint, siêu tham số, cách lấy negative) trên 240 câu dev, theo [`split.py`](split.py). Hard negative chỉ lấy từ câu train. Không đụng 788 câu test cho tới lần chạy cuối, và chỉ mở test **một lần**.
2. **Model nền.** Phải công khai và không rò rỉ: **không dùng bkai** (đã train trên Zalo, xem mục dưới).
3. **Chấm.** Dùng [`eval/score.py`](eval/), so với baseline RQ1 bằng `--reference`. Không tự viết code chấm khác.
4. **Ghi trước khi mở test.** Viết cấu hình cuối và dự đoán kết quả vào README của `rq2/` hoặc `rq3/` (có ngày), commit, rồi mới chạy test. Chạy 3 seed.
5. **Nộp lại.**
   - checkpoint model (Kaggle dataset hoặc Hugging Face, private cũng được);
   - file xếp hạng trên test theo định dạng của `eval/score.py` (top 100 cho embedding, top 30 đã xếp lại cho reranker);
   - script train chạy lại được từ đầu, vì RQ4 kiểu B phải train lại 5 lần trên Trung Lâm.

Hai việc còn phụ thuộc RQ1: chọn model nền cho đúng (RQ1 cho biết bge-m3 hay AITeamVN tốt hơn trên Zalo), và top-30 của baseline RQ1 làm đầu vào cho reranker. Mọi thứ khác (code train, hard negative bằng BM25, chạy thử trên dev) làm được ngay.

## Rò rỉ ở model công khai

| Model | Đã train trên Zalo? | Xử lý |
|---|---|---|
| [bkai-foundation-models/vietnamese-bi-encoder](https://huggingface.co/bkai-foundation-models/vietnamese-bi-encoder) | Có: model card ghi 80% tập train Zalo 2021. Test GreenNode cắt từ cùng tập đó, nên model gần như chắc đã thấy phần lớn câu test. | Chạy và báo riêng, đánh dấu "rò rỉ"; không được chọn làm baseline tốt nhất |
| [AITeamVN/Vietnamese_Embedding](https://huggingface.co/AITeamVN/Vietnamese_Embedding), [AITeamVN/Vietnamese_Reranker](https://huggingface.co/AITeamVN/Vietnamese_Reranker) | Model card ghi không train trên tập này. Nhưng card không công bố dữ liệu train (chỉ ghi khoảng 300 nghìn và 1,1 triệu bộ ba), và tác giả tự đánh giá model trên chính toàn bộ tập train Zalo 2021, nơi GreenNode cắt test ra. Không kiểm được | Dùng bình thường, ghi rõ đây là lời tác giả |
| bge-m3, bge-reranker-v2-m3, multilingual-e5-base, MiniLM, mMiniLM | Không công bố có Zalo | Dùng bình thường |
