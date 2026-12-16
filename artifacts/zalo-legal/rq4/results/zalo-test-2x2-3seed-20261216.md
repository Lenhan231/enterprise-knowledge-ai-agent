# Ô RQ2 + RQ3 trên Zalo test (788 câu), 3 seed, chạy 2026-12-16

Kernel: anquocc/zalo-rq2rq3-test v1 (script: scripts/zalo_test_2x2_3seed.py). Log stdout đầy đủ:

```
commit 93546b37f1f94d03318ea9c325fca5ff7286475f

input: /kaggle/input/notebooks/
7_distill-seed42/best -> ['/kaggle/input/notebooks/ltrngnhn/zalo-rq3-test/7_distill-seed42/best']
7_distill-seed42-trimmed -> ['/kaggle/input/notebooks/ltrngnhn/zalo-rq3-test/7_distill-seed42-trimmed']
7_distill-seed43/best -> ['/kaggle/input/notebooks/ltrngnhn/zalo-rq3-test/7_distill-seed43/best']
7_distill-seed43-trimmed -> ['/kaggle/input/notebooks/ltrngnhn/zalo-rq3-test/7_distill-seed43-trimmed']
7_distill-seed44/best -> ['/kaggle/input/notebooks/ltrngnhn/zalo-rq3-test/7_distill-seed44/best']
7_distill-seed44-trimmed -> ['/kaggle/input/notebooks/ltrngnhn/zalo-rq3-test/7_distill-seed44-trimmed']
sets [PosixPath('/tmp/zalo-test')]
test 788 recall@30 0.9619 sufficient@30 0.9607
wrote /kaggle/working/zalo-test/aiteam+aiteamrr-512.jsonl 788 questions
wrote /kaggle/working/zalo-test/aiteam+rq3-s42-maxp.jsonl 788 questions
wrote /kaggle/working/zalo-test/aiteam+rq3-s42-trim-maxp.jsonl 788 questions
wrote /kaggle/working/zalo-test/aiteam+rq3-s43-maxp.jsonl 788 questions
wrote /kaggle/working/zalo-test/aiteam+rq3-s43-trim-maxp.jsonl 788 questions
wrote /kaggle/working/zalo-test/aiteam+rq3-s44-maxp.jsonl 788 questions
wrote /kaggle/working/zalo-test/aiteam+rq3-s44-trim-maxp.jsonl 788 questions
wrote /kaggle/working/zalo-test/rq2-s42+aiteamrr-512.jsonl 788 questions
wrote /kaggle/working/zalo-test/rq2-s42+rq3-s42-maxp.jsonl 788 questions
wrote /kaggle/working/zalo-test/rq2-s42+rq3-s42-trim-maxp.jsonl 788 questions
wrote /kaggle/working/zalo-test/rq2-s43+aiteamrr-512.jsonl 788 questions
wrote /kaggle/working/zalo-test/rq2-s43+rq3-s43-maxp.jsonl 788 questions
wrote /kaggle/working/zalo-test/rq2-s43+rq3-s43-trim-maxp.jsonl 788 questions
wrote /kaggle/working/zalo-test/rq2-s44+aiteamrr-512.jsonl 788 questions
wrote /kaggle/working/zalo-test/rq2-s44+rq3-s44-maxp.jsonl 788 questions
wrote /kaggle/working/zalo-test/rq2-s44+rq3-s44-trim-maxp.jsonl 788 questions

| Bộ | Cấu hình | Recall@30 | nDCG@10 | FE@5 | hit@1 | ΔnDCG@10 vs không rerank [CI95] |
|---|---|---:|---:|---:|---:|---|
| zalo-test | phase1_recall@30/aiteam | {'test': 0.9619289340101523} |
| zalo-test | aiteam-norerank | 0.9619 | 0.8320 | 715 | 0.7081 | – |
| zalo-test | aiteam+aiteamrr-512 | 0.9619 | 0.8522 | 726 | 0.7462 | +0.0202 [+0.007; +0.034] |
| zalo-test | aiteam+rq3-s42-maxp | 0.9619 | 0.8431 | 732 | 0.7119 | +0.0110 [-0.008; +0.030] |
| zalo-test | aiteam+rq3-s42-trim-maxp | 0.9619 | 0.8431 | 732 | 0.7119 | +0.0110 [-0.008; +0.030] |
| zalo-test | aiteam+rq3-s43-maxp | 0.9619 | 0.8357 | 732 | 0.6929 | +0.0037 [-0.014; +0.022] |
| zalo-test | aiteam+rq3-s43-trim-maxp | 0.9619 | 0.8357 | 732 | 0.6929 | +0.0037 [-0.014; +0.022] |
| zalo-test | aiteam+rq3-s44-maxp | 0.9619 | 0.8414 | 728 | 0.7069 | +0.0094 [-0.009; +0.027] |
| zalo-test | aiteam+rq3-s44-trim-maxp | 0.9619 | 0.8414 | 728 | 0.7069 | +0.0094 [-0.009; +0.027] |
| zalo-test | phase1_recall@30/rq2-s42 | {'test': 0.9790609137055838, 'windows': 87347, 'docs': 61425} |
| zalo-test | rq2-s42-norerank | 0.9791 | 0.7862 | 696 | 0.6282 | – |
| zalo-test | rq2-s42_vs_aiteam_norerank | {'mean': -0.045860861180149724, 'ci95': [-0.06787327321252327, -0.024718372747210088], 'ci90': [-0.0642701175018392, -0.027617357302539856], 'p_permutation': 0.0001} |
| zalo-test | rq2-s42+aiteamrr-512 | 0.9791 | 0.8625 | 731 | 0.7551 | +0.0763 [+0.053; +0.098] |
| zalo-test | rq2-s42+rq3-s42-maxp | 0.9791 | 0.8545 | 747 | 0.7195 | +0.0683 [+0.050; +0.087] |
| zalo-test | rq2-s42+rq3-s42-trim-maxp | 0.9791 | 0.8545 | 747 | 0.7195 | +0.0683 [+0.050; +0.087] |
| zalo-test | phase1_recall@30/rq2-s43 | {'test': 0.9771573604060914, 'windows': 87347, 'docs': 61425} |
| zalo-test | rq2-s43-norerank | 0.9772 | 0.7908 | 701 | 0.6371 | – |
| zalo-test | rq2-s43_vs_aiteam_norerank | {'mean': -0.04120020603985992, 'ci95': [-0.0630129368428053, -0.019466564661056437], 'ci90': [-0.05909753650236163, -0.02264059360147755], 'p_permutation': 0.0002} |
| zalo-test | rq2-s43+aiteamrr-512 | 0.9772 | 0.8630 | 732 | 0.7551 | +0.0722 [+0.050; +0.094] |
| zalo-test | rq2-s43+rq3-s43-maxp | 0.9772 | 0.8479 | 747 | 0.7030 | +0.0571 [+0.039; +0.075] |
| zalo-test | rq2-s43+rq3-s43-trim-maxp | 0.9772 | 0.8479 | 747 | 0.7030 | +0.0571 [+0.039; +0.075] |
| zalo-test | phase1_recall@30/rq2-s44 | {'test': 0.9822335025380711, 'windows': 87347, 'docs': 61425} |
| zalo-test | rq2-s44-norerank | 0.9822 | 0.7843 | 696 | 0.6244 | – |
| zalo-test | rq2-s44_vs_aiteam_norerank | {'mean': -0.04769944633348752, 'ci95': [-0.06965538985374982, -0.02639479957420965], 'ci90': [-0.06593095599606534, -0.02908820993930418], 'p_permutation': 0.0001} |
| zalo-test | rq2-s44+aiteamrr-512 | 0.9822 | 0.8651 | 733 | 0.7551 | +0.0808 [+0.058; +0.103] |
| zalo-test | rq2-s44+rq3-s44-maxp | 0.9822 | 0.8587 | 748 | 0.7221 | +0.0743 [+0.056; +0.093] |
| zalo-test | rq2-s44+rq3-s44-trim-maxp | 0.9822 | 0.8587 | 748 | 0.7221 | +0.0743 [+0.056; +0.093] |

```
