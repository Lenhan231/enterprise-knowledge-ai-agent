# Thí nghiệm bổ sung sau khi đóng băng (17/12): so với Voyage, độ trễ, BM25

Không sửa số RQ1–RQ4 đã đóng băng. Trong báo cáo, các số này nằm ở RQ2 và RQ3. Tên model, chỉ số và mã cấu hình A–G, S0: [Từ và ký hiệu dùng chung](../README.md#từ-và-ký-hiệu-dùng-chung).

| Ngày | Đo gì | Kết quả |
|---|---|---|
| 19/12 | Thay embedding hoặc reranker bằng Voyage, Zalo test | [voyage-2x2-20261219.md](results/voyage-2x2-20261219.md) |
| 19/12 | LegalBench-RAG mini, hợp đồng tiếng Anh | [legalbench-rag-mini-20261219.md](results/legalbench-rag-mini-20261219.md) |
| 19–20/12 | Voyage trên các bộ tiếng Việt của RQ4 | [vi-crossdomain-voyage-20261220.md](results/vi-crossdomain-voyage-20261220.md) |
| 21/12 | Tách Zalo test theo Nghị định 100/2019 | [nd100-split-20261221.md](results/nd100-split-20261221.md) |
| 21–23/12 | Độ trễ toàn pipeline; bổ sung: cấu hình A, API Voyage, `aiteam` đọc 1.024 và 2.048 token, BM25 | [latency-20261221.md](results/latency-20261221.md) |
| 21/12 | So sánh để chọn cấu hình khi có GPU | [deploy-config-choice.md](deploy-config-choice.md) |
| 24/12 | S0 của RQ5 trên 6 bộ | [s0-rq4-20261224.md](results/s0-rq4-20261224.md) |
| 25/12 | RQ2 + `aiteamrr` MaxP trên Zalo test (cấu hình E) | [rq2-aiteamrr-maxp-20261225.md](results/rq2-aiteamrr-maxp-20261225.md) |
| 25/12 | Kiểm định cặp còn thiếu của RQ2 trong report, từ thứ hạng đã lưu | [rq2-paired-saved-20261225.md](results/rq2-paired-saved-20261225.md) |
| 25/12 | Mọi ô và kiểm định còn thiếu của RQ2 trong report (E, BM25, S0, E5-small gốc, aiteam đọc dài ngoài Zalo) | [rq2-missing-20261225.md](results/rq2-missing-20261225.md) |

## So với Voyage trên Zalo test (19/12)

Bảng 2×2 trên Zalo test (788 câu), cùng pipeline với ô RQ2+RQ3 (`../rq4/scripts/zalo_test_2x2_3seed.py`):

| | Reranker RQ3 (MaxP) | Voyage rerank-3 |
|---|---|---|
| **Embedding RQ2** | 0,854 ± 0,005 (đã có từ RQ4) | 0,883 ± 0,001 (chỉ thay reranker) |
| **voyage-4-large** | 0,862 ± 0,005 (chỉ thay embedding) | 0,890 (toàn bộ API thương mại, một lần chạy) |

Số trong bảng là nDCG@10, trung bình 3 seed.

- Embedding Voyage dùng đúng các cửa sổ 512 token (stride 256, cắt bằng tokenizer RQ2) và MaxP theo điều, nên chỉ có model thay đổi.
- rerank-3 đọc nguyên điều (ngữ cảnh 32k); MaxP của RQ3 chỉ để vượt giới hạn 512.
- Script tự chạy lại ô RQ2+RQ3 để kiểm tra khớp số đã đóng băng.

Chạy: Kaggle, GPU T4, bật Internet, thêm notebook input `ltrngnhn/zalo-rq3-test`, thêm secret `VOYAGE_API_KEY` (Add-ons → Secrets, gắn vào notebook). Script đếm token trước khi gọi API và dừng nếu vượt `VOYAGE_TOKEN_LIMIT` (mặc định 150M/model, dưới 200M token miễn phí); embedding và điểm rerank được cache trong `/kaggle/working`.

## Mở rộng 19/12: đa ngôn ngữ, đa dataset (đã chạy 19–20/12)

- `voyage_vi.py`: thêm ô Voyage (voyage-4-large, rerank-3) vào các bộ tiếng Việt của RQ4. Các ô aiteam/RQ2/RQ3 lấy lại run đã freeze từ kernel `anquocc/crossdomain-eval-2x2`, chỉ chấm lại (CSConDa, EduCoQA, ALQAC-ViRE dùng qrels đa gold như `rq4_fix.py`). Input: `anquocc/crossdomain-data-prep`, `anquocc/crossdomain-eval-2x2`, `ltrngnhn/zalo-rq3-test`.
- `legalbench_rag.py`: LegalBench-RAG mini (tiếng Anh, hợp đồng; 776 câu, chọn đúng như `benchmark.py` của tác giả). Chunk 500 ký tự như bài báo, đo precision/recall@k theo ký tự (công thức của `run_benchmark.py`) và nDCG@10 theo chunk. Lưới embedding {aiteam, RQ2, voyage} × reranker {không, aiteamrr, RQ3, rerank-3}, rerank top-100. Dữ liệu tải từ Dropbox của tác giả, hoặc từ Kaggle dataset có `data/corpus` + `data/benchmarks`.

## Độ trễ toàn pipeline: cách đo (21/12)

`latency_pipeline.py` (metadata: `kernel-latency.json`) đo từng câu một, kho thật 61.425 điều, top 30 thật, trên GPU T4 (FP16, 100 câu dev) và CPU (FP32, 4 luồng, 10 câu): mã hoá câu hỏi, tìm top 30 (MaxP), rerank, tổng. Bảy cấu hình: aiteam 512 + aiteamrr 512, aiteam MaxP + aiteamrr MaxP, aiteam MaxP + RQ3, RQ2 + RQ3 (cặp nhỏ), RQ2 + aiteamrr, và hai dòng không rerank. Kèm thời gian mã hoá kho, kích thước chỉ mục, số tham số, bộ nhớ GPU đỉnh. Không tính điểm chính xác, không dùng câu test.

## Tách Zalo test theo Nghị định 100/2019 (21/12/2026)

`nd100_split.py` chấm lại các file xếp hạng đã lưu (không chạy model) trên hai nhóm: câu có gold thuộc NĐ 100/2019 (206 câu, 7 cụm) và các câu còn lại (582). Kết quả: [results/nd100-split-20261221.md](results/nd100-split-20261221.md). Khi cùng dùng reranker RQ3, embedding RQ2 hơn `aiteam` 0,014 nDCG@10, và toàn bộ mức hơn này đến từ nhóm NĐ 100. Reranker RQ3 làm điểm của `aiteam` tăng 0,022 ở các câu còn lại, nhưng không tăng ở nhóm NĐ 100. Cấu hình B (`aiteam` + `aiteamrr`, cả hai MaxP, nDCG@10 0,887) đứng đầu ở cả hai nhóm.

## Độ trễ toàn pipeline: kết quả (21/12/2026)

Script `latency_pipeline.py`, kernel anquocc/full-pipeline-latency-test v3. Kết quả: [results/latency-20261221.md](results/latency-20261221.md). Trên T4, B (nDCG@10 0,887) mất 1,66 s mỗi câu (median; p95 4,7 s). F (`aiteam` MaxP, không rerank) đạt 0,854 với 46 ms. D (RQ2 + RQ3) cũng đạt 0,854 nhưng mất 324 ms. File này còn có các phép đo thêm ngày 22–23/12.

## Độ trễ trên các bộ RQ4 (21/12/2026)

`latency_rq4.py` lặp lại phép đo độ trễ trên 6 bộ ngoài Zalo (5 cấu hình, GPU T4). Kết quả: [results/latency-20261221.md](results/latency-20261221.md) (mục "Các bộ RQ4 ngoài Zalo"). Văn bản ngắn hơn nên rerank nhanh hơn Zalo: B mất 0,4–0,9 s mỗi câu. C (`aiteam` MaxP + RQ3) nhanh hơn B 3,7–4,9 lần, và có nDCG@10 bằng hoặc cao hơn B ở 4 trên 6 bộ (so trung bình, chưa kiểm định).

## S0 của RQ5 trên 6 bộ RQ4 (24/12/2026)

`s0_rq4.py` đo S0 (multilingual-e5-base gốc + mMiniLM gốc, cả hai MaxP) trên Zalo test, ALQAC 2025, CSConDa, EduCoQA, ViHealthQA và LegalBench-RAG mini, chất lượng và phần cứng. Cấu hình D (RQ2 + RQ3, seed 42) chạy lại cùng lượt để kiểm tra khớp số đã đóng băng và để tính D − S0 theo cặp, là so sánh chính của RQ5. Dữ liệu và nhãn lấy từ phần đầu của `hybrid_rrf.py`. Khác RQ5: ở đây văn bản dài được cắt cửa sổ 512 token (stride 256), còn chunk RQ5 đã vừa 512 token.

Chạy: Kaggle, GPU T4, bật Internet, Add Input > Notebook > `anquocc/crossdomain-data-prep` và `ltrngnhn/zalo-rq3-test`, không cần secret. Kết quả: `s0-rq4.json`.

Kết quả: [results/s0-rq4-20261224.md](results/s0-rq4-20261224.md). D hơn S0 rõ trên Zalo (+0,109), hơn ở ALQAC 2025 (+0,036) và EduCoQA (+0,038), hơn rất ít ở ViHealthQA (+0,011), chưa thấy khác biệt ở CSConDa, kém ở LegalBench (−0,058).

## Ô còn thiếu của bảng 2×2 cùng MaxP: RQ2 + `aiteamrr` MaxP (25/12/2026)

`rq2_aiteamrr_maxp.py` rerank top 30 đã đóng băng của RQ2 (MaxP, 3 seed) bằng `aiteamrr` MaxP trên Zalo test, dùng đúng `../rq3/rerank.py --maxp` của ô 0,887. Trước đó cấu hình E chỉ có điểm khi `aiteamrr` đọc 512 token (0,864). Script chấm lại bốn cấu hình đã lưu và dừng nếu không ra số đóng băng, rồi tính chênh lệch và tương tác với CI95 theo cụm.

Chạy: Kaggle, GPU T4 x2, bật Internet, Add Input > Notebook > `anquocc/zalo-rq2rq3-test` và `anquocc/rq4-fix`, không cần secret. Kết quả: [results/rq2-aiteamrr-maxp-20261225.md](results/rq2-aiteamrr-maxp-20261225.md). nDCG@10 là 0,885, chưa thấy khác B (0,887; chênh −0,003, CI95 theo cụm [−0,009; +0,002]).

## Các ô còn thiếu của RQ2 trong report

`rq2_missing.py` đo mọi ô và phép so sánh chưa có ở phần ngoài Zalo: E trên 6 bộ và LegalBench, BM25 (K, L) và S0 trên ViRE, S0 trên ALQAC 2023 và 2024, `aiteam` đọc 1.024 và 2.048 token ngoài Zalo, E5-small gốc trên mọi bộ với nhãn nhiều gold, kiểm định cặp theo cụm, và ms mỗi câu của A, E ngoài Zalo. Script chấm lại số cũ trước, dòng `CONTROL` phải khớp report.

Chạy: Kaggle, GPU T4 x2, bật Internet, không cần secret; danh sách Add Input nằm ở đầu script. Đã chạy 25/12 (kernel `anquocc/rq2-rerun`): [results/rq2-missing-20261225.md](results/rq2-missing-20261225.md). Phần không cần GPU: [results/rq2-paired-saved-20261225.md](results/rq2-paired-saved-20261225.md).
