# Voyage trên các bộ tiếng Việt của RQ4, chạy 19–20/12/2026

Kernel: anquocc/ti-ng-vi-t-voyage-tr-n-c-c-b-rq4 (script `../voyage_vi.py`). Số thô: `vi-crossdomain-results-20261220.json`.
Ô aiteam/RQ2/RQ3/aiteamrr là run đã freeze của `anquocc/crossdomain-eval-2x2`, chỉ chấm lại; CSConDa, EduCoQA, ALQAC (ViRE) dùng qrels đa gold như `rq4_fix.py`. Thí nghiệm bổ sung sau freeze.

Trong hai bảng dưới, `alqac` là bộ ALQAC ViRE; `alqac2023`, `alqac2024`, `alqac2025` là ba năm ALQAC đầy đủ.

nDCG@10 (trung bình 3 seed khi có seed):

| Bộ | RQ2+RQ3 | RQ2+rerank-3 | voyage+RQ3 | voyage+rerank-3 | aiteam+aiteamrr | voyage không rerank |
|---|---:|---:|---:|---:|---:|---:|
| alqac | 0,978 | 0,991 | 0,977 | 0,991 | 0,967 | 0,973 |
| alqac2023 | 0,944 | 0,963 | 0,951 | 0,969 | 0,930 | 0,923 |
| alqac2024 | 0,917 | 0,962 | 0,922 | 0,966 | 0,925 | 0,922 |
| alqac2025 | 0,925 | 0,958 | 0,929 | 0,963 | 0,924 | 0,914 |
| csconda | 0,291 | 0,347 | 0,389 | 0,488 | 0,352 | 0,402 |
| educoqa | 0,395 | 0,397 | 0,402 | 0,406 | 0,339 | 0,406 |
| vihealthqa | 0,499 | 0,611 | 0,547 | 0,675 | 0,510 | 0,657 |

ΔnDCG@10 so với RQ2+RQ3 (seed 42, CI95 theo câu hỏi):

| Bộ | chỉ thay reranker | chỉ thay embedding | thay cả hai |
|---|---|---|---|
| alqac | +0,013 [+0,005; +0,022] | -0,000 [-0,001; +0,000] | +0,013 [+0,005; +0,022] |
| alqac2023 | +0,022 [+0,011; +0,033] | +0,007 [+0,001; +0,016] | +0,027 [+0,013; +0,042] |
| alqac2024 | +0,045 [+0,027; +0,062] | +0,005 [-0,002; +0,013] | +0,048 [+0,029; +0,068] |
| alqac2025 | +0,032 [+0,023; +0,041] | +0,007 [+0,002; +0,013] | +0,037 [+0,026; +0,049] |
| csconda | +0,055 [+0,043; +0,067] | +0,096 [+0,077; +0,115] | +0,194 [+0,169; +0,217] |
| educoqa | +0,001 [-0,019; +0,020] | +0,007 [-0,002; +0,017] | +0,010 [-0,013; +0,031] |
| vihealthqa | +0,105 [+0,094; +0,117] | +0,047 [+0,038; +0,055] | +0,168 [+0,153; +0,181] |

Đọc kết quả:
- Khoảng cách với Voyage đầy đủ lớn dần khi đi xa miền huấn luyện: Zalo +0,035; ALQAC +0,013 đến +0,048; ViHealthQA +0,168; CSConDa +0,194; hợp đồng tiếng Anh (LegalBench-RAG) +0,248.
- Ở 5/7 bộ, thay reranker lấy được phần lớn khoảng cách (ALQAC, ViHealthQA). CSConDa là ngoại lệ: embedding quan trọng hơn vì recall@30 của RQ2 chỉ 0,39 (voyage 0,61), reranker không cứu được ứng viên không có trong top 30.
- EduCoQA: với embedding Voyage, không reranker nào làm điểm tăng, kể cả rerank-3 (+0,0001 so với voyage không rerank). Cả ba hiệu so với RQ2+RQ3 ở bảng trên đều có CI chứa 0.
- Trên ALQAC ViRE, RQ2 + rerank-3 bằng đúng voyage + rerank-3 (0,991) vì cả hai đều có điều đúng trong top 30; chỉ reranker quyết định.

Giới hạn: ba năm ALQAC trùng câu với nhau (tính như một bằng chứng); CI theo câu hỏi, chưa theo cụm; dữ liệu đều công khai nên không loại trừ việc Voyage đã thấy khi huấn luyện; rerank-3 đọc nguyên văn bản còn RQ3 đọc cửa sổ 512 (MaxP).
