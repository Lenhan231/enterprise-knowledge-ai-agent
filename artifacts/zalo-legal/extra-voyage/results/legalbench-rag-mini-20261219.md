# LegalBench-RAG mini (tiếng Anh, hợp đồng), chạy 19/12/2026

Kernel: anquocc/legalbench-rag-ti-ng-anh (script `../legalbench_rag.py`). Số thô: `legalbench-results-20261219.json`.
776 câu (194 × PrivacyQA, ContractNLI, MAUD, CUAD; chọn bằng code `benchmark.py` của tác giả), 72 hợp đồng, 17.403 chunk 500 ký tự.
Dense top-100 → rerank → top-k. Các bộ con có trọng số bằng nhau. Thí nghiệm bổ sung sau freeze.

nDCG@10 theo chunk (trung bình 3 seed khi có seed):

| | Không rerank | aiteamrr | RQ3 | Voyage rerank-3 |
|---|---:|---:|---:|---:|
| aiteam (bge-m3 VN) | 0,185 | 0,188 | 0,111 | 0,315 |
| RQ2 e5-small | 0,143 | 0,189 | 0,100 | 0,313 |
| voyage-4-large | 0,298 | 0,203 | 0,128 | 0,345 |

Recall@64 theo ký tự (thước đo chính của bài báo):

| | Không rerank | aiteamrr | RQ3 | rerank-3 |
|---|---:|---:|---:|---:|
| aiteam | 0,489 | 0,509 | 0,486 | 0,552 |
| RQ2 | 0,458 | 0,478 | 0,448 | 0,522 |
| voyage-4-large | 0,726 | 0,653 | 0,664 | 0,771 |

Recall@64 theo bộ con, voyage + rerank-3: PrivacyQA 0,887, ContractNLI 0,848, MAUD 0,484, CUAD 0,865. Bài báo (OpenAI text-embedding-3-large, chunk 500 ký tự hoặc cắt theo ranh giới đoạn và câu, gọi là RCTS) báo cáo Recall@64 (R@64) tốt nhất trung bình 0,622; MAUD là bộ khó nhất ở cả hai.

ΔnDCG@10 theo cặp so với RQ2+RQ3 (seed 42, bootstrap trong từng bộ con):
- voyage + rerank-3: +0,248 [+0,229; +0,267]
- RQ2 + rerank-3 (chỉ thay reranker): +0,212 [+0,194; +0,230]
- voyage + RQ3 (chỉ thay embedding): +0,030 [+0,024; +0,036]
- aiteam + aiteamrr: +0,091 [+0,075; +0,107]

Đọc kết quả:
- Ra khỏi tiếng Việt và văn bản luật, RQ3 làm thứ hạng tệ hơn không rerank ở cả 3 embedding (ví dụ voyage 0,298 → 0,128). RQ3 học trên điều luật tiếng Việt, nên không chuyển được sang đoạn hợp đồng tiếng Anh. aiteamrr thì tùy embedding: gần như không đổi với aiteam (0,185 → 0,188), tăng với RQ2 (0,143 → 0,189) và giảm với voyage (0,298 → 0,203) (sửa 25/12, câu cũ ghi "chỉ giữ ngang hoặc kéo xuống").
- rerank-3 là reranker duy nhất tăng điểm rõ ở cả 3 embedding. Khoảng cách với API thương mại lần này rất lớn và nằm chủ yếu ở reranker, giống kết luận trên Zalo nhưng mạnh hơn nhiều.
- Embedding: voyage hơn hẳn ở recall@64 (0,73 so với 0,46–0,49). aiteam vẫn hơn RQ2 khi không rerank (0,185 so với 0,143 nDCG@10).

Giới hạn: chỉ bản mini; rerank top-100 (bài báo dùng 300); nDCG@10 theo chunk là thước đo nhóm tự thêm, bài báo chỉ báo precision và recall theo ký tự; CI theo câu hỏi.
