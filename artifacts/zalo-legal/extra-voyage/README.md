# Thí nghiệm bổ sung: so với Voyage (sau freeze 17/12)

Không sửa số RQ1–RQ4 đã đóng băng. Bảng 2×2 trên Zalo test (788 câu), cùng pipeline với ô RQ2+RQ3 (`../rq4/scripts/zalo_test_2x2_3seed.py`):

| | Reranker RQ3 (MaxP) | Voyage rerank-3 |
|---|---|---|
| **Embedding RQ2** | đã có: nDCG@10 0,854 ± 0,005 (3 seed) | chỉ thay reranker |
| **voyage-4-large** | chỉ thay embedding | toàn bộ API thương mại |

- Embedding Voyage dùng đúng các cửa sổ 512 token (stride 256, cắt bằng tokenizer RQ2) và MaxP theo điều, nên chỉ có model thay đổi.
- rerank-3 đọc nguyên điều (ngữ cảnh 32k); MaxP của RQ3 chỉ để vượt giới hạn 512.
- Script tự chạy lại ô RQ2+RQ3 để kiểm tra khớp số đã đóng băng.

Chạy: Kaggle, GPU T4, bật Internet, thêm notebook input `ltrngnhn/zalo-rq3-test`, thêm secret `VOYAGE_API_KEY` (Add-ons → Secrets, gắn vào notebook). Script đếm token trước khi gọi API và dừng nếu vượt `VOYAGE_TOKEN_LIMIT` (mặc định 150M/model, dưới 200M token miễn phí); embedding và điểm rerank được cache trong `/kaggle/working`.
