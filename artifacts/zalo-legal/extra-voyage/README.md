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

## Mở rộng 19/12: đa ngôn ngữ, đa dataset (chưa chạy)

- `voyage_vi.py`: thêm ô Voyage (voyage-4-large, rerank-3) vào các bộ tiếng Việt của RQ4. Các ô aiteam/RQ2/RQ3 lấy lại run đã freeze từ kernel `anquocc/crossdomain-eval-2x2`, chỉ chấm lại (CSConDa, EduCoQA, ALQAC-ViRE dùng qrels đa gold như `rq4_fix.py`). Input: `anquocc/crossdomain-data-prep`, `anquocc/crossdomain-eval-2x2`, `ltrngnhn/zalo-rq3-test`.
- `legalbench_rag.py`: LegalBench-RAG mini (tiếng Anh, hợp đồng; 776 câu, chọn đúng như `benchmark.py` của tác giả). Chunk 500 ký tự như bài báo, đo precision/recall@k theo ký tự (công thức của `run_benchmark.py`) và nDCG@10 theo chunk. Lưới embedding {aiteam, RQ2, voyage} × reranker {không, aiteamrr, RQ3, rerank-3}, rerank top-100. Dữ liệu tải từ Dropbox của tác giả, hoặc từ Kaggle dataset có `data/corpus` + `data/benchmarks`.

## Độ trễ toàn pipeline (21/12, chưa chạy)

`latency_pipeline.py` (metadata: `kernel-latency.json`) đo từng câu một, kho thật 61.425 điều, top 30 thật, trên GPU T4 (FP16, 100 câu dev) và CPU (FP32, 4 luồng, 10 câu): mã hoá câu hỏi, tìm top 30 (MaxP), rerank, tổng. Bảy cấu hình: aiteam 512 + aiteamrr 512, aiteam MaxP + aiteamrr MaxP, aiteam MaxP + RQ3, RQ2 + RQ3 (cặp nhỏ), RQ2 + aiteamrr, và hai dòng không rerank. Kèm thời gian mã hoá kho, kích thước chỉ mục, số tham số, bộ nhớ GPU đỉnh. Không tính điểm chính xác, không dùng câu test.

## Tách Zalo test theo Nghị định 100/2019 (21/12/2026)

`nd100_split.py` chấm lại các file xếp hạng đã lưu (không chạy model) trên hai nhóm: câu có gold thuộc NĐ 100/2019 (206 câu, 7 cụm) và các câu còn lại (582). Kết quả: [results/nd100-split-20261221.md](results/nd100-split-20261221.md). Lợi ích +0,014 của RQ2 đến hết từ nhóm ND100. RQ3 giúp +0,022 ở các câu còn lại nhưng không giúp ở ND100. Cấu hình 0,887 đứng đầu ở cả hai nhóm.

## Độ trễ toàn pipeline (21/12/2026)

Script `latency_pipeline.py`, kernel anquocc/full-pipeline-latency-test v3. Kết quả: [results/latency-20261221.md](results/latency-20261221.md). Trên T4, cấu hình 0,887 mất 1,66 s median (p95 4,7 s). aiteam MaxP không rerank đạt 0,854 với 46 ms. RQ2 + RQ3 cũng đạt 0,854 nhưng mất 324 ms.

## Độ trễ trên các bộ RQ4 (21/12/2026)

`latency_rq4.py` lặp lại phép đo độ trễ trên 6 bộ ngoài Zalo (5 cấu hình, GPU T4). Kết quả: [results/latency-20261221.md](results/latency-20261221.md) (mục "Các bộ RQ4 ngoài Zalo"). Văn bản ngắn hơn nên rerank nhanh hơn Zalo: cấu hình đã chọn mất 0,4–0,9 s. RQ3 nhanh hơn 4–6 lần. Ngoài Zalo, aiteam MaxP + RQ3 đạt ngang cấu hình đã chọn ở 4 trên 6 bộ.

## S0 của RQ5 trên 6 bộ RQ4 (24/12/2026)

`s0_rq4.py` đo S0 (multilingual-e5-base gốc + mMiniLM gốc, cả hai MaxP) trên Zalo test, ALQAC 2025, CSConDa, EduCoQA, ViHealthQA và LegalBench-RAG mini, chất lượng và phần cứng. Cấu hình D (RQ2 + RQ3, seed 42) chạy lại cùng lượt để kiểm tra khớp số đã đóng băng và để tính D − S0 theo cặp, là so sánh chính của RQ5. Dữ liệu và nhãn lấy từ phần đầu của `hybrid_rrf.py`. Khác RQ5: ở đây văn bản dài được cắt cửa sổ 512 token (stride 256), còn chunk RQ5 đã vừa 512 token.

Chạy: Kaggle, GPU T4, bật Internet, Add Input > Notebook > `anquocc/crossdomain-data-prep` và `ltrngnhn/zalo-rq3-test`, không cần secret. Kết quả: `s0-rq4.json`.

Kết quả: [results/s0-rq4-20261224.md](results/s0-rq4-20261224.md). D hơn S0 rõ trên Zalo (+0,109), hơn ở ALQAC 2025 và EduCoQA, chưa thấy khác biệt ở CSConDa, kém ở LegalBench (−0,058).
