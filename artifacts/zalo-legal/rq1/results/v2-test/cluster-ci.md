# RQ1: CI95 theo cụm điều luật (17/12/2026)

Kernel [anquocc/rq-cluster-check](https://www.kaggle.com/code/anquocc/rq-cluster-check) v1 (CPU, public), script [../../../rq4/scripts/rq_cluster.py](../../../rq4/scripts/rq_cluster.py), repo 84318dc. Chỉ chấm lại ranking đã lưu (kernel commit-6e30506, crossdomain-eval-2x2, zalo-rq2rq3-test, rq4-fix), không chạy model. Cụm = thành phần liên thông của các câu dùng chung ít nhất một điều đúng; bootstrap 10.000 lần, lấy mẫu lại theo cụm (seed 42). Cột `câu` là bootstrap theo câu để đối chiếu. Phân tích làm sau khi đã xem test (rà soát 17/12).

Cột: chênh lệch trung bình | CI95 theo cụm | CI95 theo câu | số cụm / số câu.

## Clusters
{"zalo-all788": 442, "zalo-noND100_582": 435, "zalo-test": 442, "alqac2023": 197, "alqac2024": 264, "alqac2025": 502, "alqac-multigold": 304, "csconda-multigold": 953, "educoqa-multigold": 247, "vihealthqa": 2008}

## RQ1 paired deltas (cluster CI95)
| all788/aiteam+aiteamrr - aiteam/full_evidence@5 | +0.0140 | cụm [-0.0039; +0.0314] | câu [-0.0025; +0.0305] | 442 cụm / 788 câu |
| all788/aiteam+aiteamrr - aiteam/ndcg@10 | +0.0202 | cụm [+0.0028; +0.0379] | câu [+0.0069; +0.0337] | 442 cụm / 788 câu |
| all788/hyb_aiteam+aiteamrr - aiteam/full_evidence@5 | +0.0203 | cụm [-0.0023; +0.0433] | câu [+0.0038; +0.0368] | 442 cụm / 788 câu |
| all788/hyb_aiteam+aiteamrr - aiteam/ndcg@10 | +0.0304 | cụm [+0.0093; +0.0539] | câu [+0.0166; +0.0447] | 442 cụm / 788 câu |
| all788/aiteam - hyb_aiteam/full_evidence@5 | +0.0381 | cụm [+0.0000; +0.0775] | câu [+0.0152; +0.0609] | 442 cụm / 788 câu |
| all788/aiteam - hyb_aiteam/ndcg@10 | +0.0578 | cụm [+0.0253; +0.0893] | câu [+0.0400; +0.0758] | 442 cụm / 788 câu |
| all788/aiteam - hyb_minilm+mminilm/full_evidence@5 | +0.1066 | cụm [+0.0395; +0.1637] | câu [+0.0799; +0.1332] | 442 cụm / 788 câu |
| all788/aiteam - hyb_minilm+mminilm/ndcg@10 | +0.1390 | cụm [+0.0613; +0.1992] | câu [+0.1158; +0.1621] | 442 cụm / 788 câu |
| all788/aiteam - bm25/full_evidence@5 | +0.1510 | cụm [+0.0911; +0.2054] | câu [+0.1206; +0.1815] | 442 cụm / 788 câu |
| all788/aiteam - bm25/ndcg@10 | +0.1963 | cụm [+0.1354; +0.2401] | câu [+0.1703; +0.2223] | 442 cụm / 788 câu |
| all788/hyb_aiteam+aiteamrr - aiteam+aiteamrr/full_evidence@5 | +0.0063 | cụm [-0.0031; +0.0160] | câu [-0.0025; +0.0152] | 442 cụm / 788 câu |
| all788/hyb_aiteam+aiteamrr - aiteam+aiteamrr/ndcg@10 | +0.0103 | cụm [+0.0023; +0.0203] | câu [+0.0045; +0.0165] | 442 cụm / 788 câu |
| noND100_582/aiteam+aiteamrr - aiteam/full_evidence@5 | +0.0052 | cụm [-0.0122; +0.0229] | câu [-0.0120; +0.0223] | 435 cụm / 582 câu |
| noND100_582/aiteam+aiteamrr - aiteam/ndcg@10 | +0.0148 | cụm [-0.0013; +0.0308] | câu [+0.0001; +0.0293] | 435 cụm / 582 câu |
| noND100_582/hyb_aiteam+aiteamrr - aiteam/full_evidence@5 | +0.0052 | cụm [-0.0127; +0.0236] | câu [-0.0120; +0.0223] | 435 cụm / 582 câu |
| noND100_582/hyb_aiteam+aiteamrr - aiteam/ndcg@10 | +0.0182 | cụm [+0.0020; +0.0345] | câu [+0.0031; +0.0331] | 435 cụm / 582 câu |
| noND100_582/aiteam - hyb_aiteam/full_evidence@5 | +0.0722 | cụm [+0.0442; +0.1005] | câu [+0.0464; +0.0979] | 435 cụm / 582 câu |
| noND100_582/aiteam - hyb_aiteam/ndcg@10 | +0.0822 | cụm [+0.0590; +0.1073] | câu [+0.0614; +0.1040] | 435 cụm / 582 câu |
| noND100_582/aiteam - hyb_minilm+mminilm/full_evidence@5 | +0.0979 | cụm [+0.0674; +0.1306] | câu [+0.0704; +0.1255] | 435 cụm / 582 câu |
| noND100_582/aiteam - hyb_minilm+mminilm/ndcg@10 | +0.1099 | cụm [+0.0825; +0.1385] | câu [+0.0862; +0.1351] | 435 cụm / 582 câu |
| noND100_582/aiteam - bm25/full_evidence@5 | +0.1890 | cụm [+0.1508; +0.2295] | câu [+0.1564; +0.2234] | 435 cụm / 582 câu |
| noND100_582/aiteam - bm25/ndcg@10 | +0.2069 | cụm [+0.1726; +0.2428] | câu [+0.1773; +0.2370] | 435 cụm / 582 câu |
| noND100_582/hyb_aiteam+aiteamrr - aiteam+aiteamrr/full_evidence@5 | +0.0000 | cụm [-0.0085; +0.0085] | câu [-0.0086; +0.0086] | 435 cụm / 582 câu |
| noND100_582/hyb_aiteam+aiteamrr - aiteam+aiteamrr/ndcg@10 | +0.0034 | cụm [-0.0013; +0.0083] | câu [-0.0012; +0.0084] | 435 cụm / 582 câu |
