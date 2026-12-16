# RQ4 cross-domain 2×2, 3 seed (42/43/44), chạy 2026-12-15

Kernel: anquocc/crossdomain-eval-2x2 v3 (script: scripts/crossdomain_2x2_3seed.py). Log stdout đầy đủ:

```
commit 93546b37f1f94d03318ea9c325fca5ff7286475f

input: /kaggle/input/notebooks/
7_distill-seed42/best -> ['/kaggle/input/notebooks/ltrngnhn/zalo-rq3-test/7_distill-seed42/best']
7_distill-seed42-trimmed -> ['/kaggle/input/notebooks/ltrngnhn/zalo-rq3-test/7_distill-seed42-trimmed']
7_distill-seed43/best -> ['/kaggle/input/notebooks/ltrngnhn/zalo-rq3-test/7_distill-seed43/best']
7_distill-seed43-trimmed -> ['/kaggle/input/notebooks/ltrngnhn/zalo-rq3-test/7_distill-seed43-trimmed']
7_distill-seed44/best -> ['/kaggle/input/notebooks/ltrngnhn/zalo-rq3-test/7_distill-seed44/best']
7_distill-seed44-trimmed -> ['/kaggle/input/notebooks/ltrngnhn/zalo-rq3-test/7_distill-seed44-trimmed']
sets [PosixPath('/kaggle/input/notebooks/anquocc/crossdomain-data-prep/legal-crossdomain-eval/alqac'), PosixPath('/kaggle/input/notebooks/anquocc/crossdomain-data-prep/legal-crossdomain-eval/alqac2023'), PosixPath('/kaggle/input/notebooks/anquocc/crossdomain-data-prep/legal-crossdomain-eval/alqac2024'), PosixPath('/kaggle/input/notebooks/anquocc/crossdomain-data-prep/legal-crossdomain-eval/alqac2025'), PosixPath('/kaggle/input/notebooks/anquocc/crossdomain-data-prep/legal-crossdomain-eval/csconda'), PosixPath('/kaggle/input/notebooks/anquocc/crossdomain-data-prep/legal-crossdomain-eval/educoqa'), PosixPath('/kaggle/input/notebooks/anquocc/crossdomain-data-prep/legal-crossdomain-eval/vihealthqa')]
test 530 recall@30 0.9981 sufficient@30 0.9981
wrote /kaggle/working/alqac/aiteam+aiteamrr-512.jsonl 530 questions
wrote /kaggle/working/alqac/aiteam+rq3-s42-maxp.jsonl 530 questions
wrote /kaggle/working/alqac/aiteam+rq3-s42-trim-maxp.jsonl 530 questions
wrote /kaggle/working/alqac/aiteam+rq3-s43-maxp.jsonl 530 questions
wrote /kaggle/working/alqac/aiteam+rq3-s43-trim-maxp.jsonl 530 questions
wrote /kaggle/working/alqac/aiteam+rq3-s44-maxp.jsonl 530 questions
wrote /kaggle/working/alqac/aiteam+rq3-s44-trim-maxp.jsonl 530 questions
wrote /kaggle/working/alqac/rq2-s42+aiteamrr-512.jsonl 530 questions
wrote /kaggle/working/alqac/rq2-s42+rq3-s42-maxp.jsonl 530 questions
wrote /kaggle/working/alqac/rq2-s42+rq3-s42-trim-maxp.jsonl 530 questions
wrote /kaggle/working/alqac/rq2-s43+aiteamrr-512.jsonl 530 questions
wrote /kaggle/working/alqac/rq2-s43+rq3-s43-maxp.jsonl 530 questions
wrote /kaggle/working/alqac/rq2-s43+rq3-s43-trim-maxp.jsonl 530 questions
wrote /kaggle/working/alqac/rq2-s44+aiteamrr-512.jsonl 530 questions
wrote /kaggle/working/alqac/rq2-s44+rq3-s44-maxp.jsonl 530 questions
wrote /kaggle/working/alqac/rq2-s44+rq3-s44-trim-maxp.jsonl 530 questions
test 305 recall@30 0.9913 sufficient@30 0.9869
wrote /kaggle/working/alqac2023/aiteam+aiteamrr-512.jsonl 305 questions
wrote /kaggle/working/alqac2023/aiteam+rq3-s42-maxp.jsonl 305 questions
wrote /kaggle/working/alqac2023/aiteam+rq3-s42-trim-maxp.jsonl 305 questions
wrote /kaggle/working/alqac2023/aiteam+rq3-s43-maxp.jsonl 305 questions
wrote /kaggle/working/alqac2023/aiteam+rq3-s43-trim-maxp.jsonl 305 questions
wrote /kaggle/working/alqac2023/aiteam+rq3-s44-maxp.jsonl 305 questions
wrote /kaggle/working/alqac2023/aiteam+rq3-s44-trim-maxp.jsonl 305 questions
wrote /kaggle/working/alqac2023/rq2-s42+aiteamrr-512.jsonl 305 questions
wrote /kaggle/working/alqac2023/rq2-s42+rq3-s42-maxp.jsonl 305 questions
wrote /kaggle/working/alqac2023/rq2-s42+rq3-s42-trim-maxp.jsonl 305 questions
wrote /kaggle/working/alqac2023/rq2-s43+aiteamrr-512.jsonl 305 questions
wrote /kaggle/working/alqac2023/rq2-s43+rq3-s43-maxp.jsonl 305 questions
wrote /kaggle/working/alqac2023/rq2-s43+rq3-s43-trim-maxp.jsonl 305 questions
wrote /kaggle/working/alqac2023/rq2-s44+aiteamrr-512.jsonl 305 questions
wrote /kaggle/working/alqac2023/rq2-s44+rq3-s44-maxp.jsonl 305 questions
wrote /kaggle/working/alqac2023/rq2-s44+rq3-s44-trim-maxp.jsonl 305 questions
test 402 recall@30 0.9909 sufficient@30 0.9876
wrote /kaggle/working/alqac2024/aiteam+aiteamrr-512.jsonl 402 questions
wrote /kaggle/working/alqac2024/aiteam+rq3-s42-maxp.jsonl 402 questions
wrote /kaggle/working/alqac2024/aiteam+rq3-s42-trim-maxp.jsonl 402 questions
wrote /kaggle/working/alqac2024/aiteam+rq3-s43-maxp.jsonl 402 questions
wrote /kaggle/working/alqac2024/aiteam+rq3-s43-trim-maxp.jsonl 402 questions
wrote /kaggle/working/alqac2024/aiteam+rq3-s44-maxp.jsonl 402 questions
wrote /kaggle/working/alqac2024/aiteam+rq3-s44-trim-maxp.jsonl 402 questions
wrote /kaggle/working/alqac2024/rq2-s42+aiteamrr-512.jsonl 402 questions
wrote /kaggle/working/alqac2024/rq2-s42+rq3-s42-maxp.jsonl 402 questions
wrote /kaggle/working/alqac2024/rq2-s42+rq3-s42-trim-maxp.jsonl 402 questions
wrote /kaggle/working/alqac2024/rq2-s43+aiteamrr-512.jsonl 402 questions
wrote /kaggle/working/alqac2024/rq2-s43+rq3-s43-maxp.jsonl 402 questions
wrote /kaggle/working/alqac2024/rq2-s43+rq3-s43-trim-maxp.jsonl 402 questions
wrote /kaggle/working/alqac2024/rq2-s44+aiteamrr-512.jsonl 402 questions
wrote /kaggle/working/alqac2024/rq2-s44+rq3-s44-maxp.jsonl 402 questions
wrote /kaggle/working/alqac2024/rq2-s44+rq3-s44-trim-maxp.jsonl 402 questions
test 809 recall@30 0.9831 sufficient@30 0.9815
wrote /kaggle/working/alqac2025/aiteam+aiteamrr-512.jsonl 809 questions
wrote /kaggle/working/alqac2025/aiteam+rq3-s42-maxp.jsonl 809 questions
wrote /kaggle/working/alqac2025/aiteam+rq3-s42-trim-maxp.jsonl 809 questions
wrote /kaggle/working/alqac2025/aiteam+rq3-s43-maxp.jsonl 809 questions
wrote /kaggle/working/alqac2025/aiteam+rq3-s43-trim-maxp.jsonl 809 questions
wrote /kaggle/working/alqac2025/aiteam+rq3-s44-maxp.jsonl 809 questions
wrote /kaggle/working/alqac2025/aiteam+rq3-s44-trim-maxp.jsonl 809 questions
wrote /kaggle/working/alqac2025/rq2-s42+aiteamrr-512.jsonl 809 questions
wrote /kaggle/working/alqac2025/rq2-s42+rq3-s42-maxp.jsonl 809 questions
wrote /kaggle/working/alqac2025/rq2-s42+rq3-s42-trim-maxp.jsonl 809 questions
wrote /kaggle/working/alqac2025/rq2-s43+aiteamrr-512.jsonl 809 questions
wrote /kaggle/working/alqac2025/rq2-s43+rq3-s43-maxp.jsonl 809 questions
wrote /kaggle/working/alqac2025/rq2-s43+rq3-s43-trim-maxp.jsonl 809 questions
wrote /kaggle/working/alqac2025/rq2-s44+aiteamrr-512.jsonl 809 questions
wrote /kaggle/working/alqac2025/rq2-s44+rq3-s44-maxp.jsonl 809 questions
wrote /kaggle/working/alqac2025/rq2-s44+rq3-s44-trim-maxp.jsonl 809 questions
test 1000 recall@30 0.466 sufficient@30 0.466
wrote /kaggle/working/csconda/aiteam+aiteamrr-512.jsonl 1000 questions
wrote /kaggle/working/csconda/aiteam+rq3-s42-maxp.jsonl 1000 questions
wrote /kaggle/working/csconda/aiteam+rq3-s42-trim-maxp.jsonl 1000 questions
wrote /kaggle/working/csconda/aiteam+rq3-s43-maxp.jsonl 1000 questions
wrote /kaggle/working/csconda/aiteam+rq3-s43-trim-maxp.jsonl 1000 questions
wrote /kaggle/working/csconda/aiteam+rq3-s44-maxp.jsonl 1000 questions
wrote /kaggle/working/csconda/aiteam+rq3-s44-trim-maxp.jsonl 1000 questions
wrote /kaggle/working/csconda/rq2-s42+aiteamrr-512.jsonl 1000 questions
wrote /kaggle/working/csconda/rq2-s42+rq3-s42-maxp.jsonl 1000 questions
wrote /kaggle/working/csconda/rq2-s42+rq3-s42-trim-maxp.jsonl 1000 questions
wrote /kaggle/working/csconda/rq2-s43+aiteamrr-512.jsonl 1000 questions
wrote /kaggle/working/csconda/rq2-s43+rq3-s43-maxp.jsonl 1000 questions
wrote /kaggle/working/csconda/rq2-s43+rq3-s43-trim-maxp.jsonl 1000 questions
wrote /kaggle/working/csconda/rq2-s44+aiteamrr-512.jsonl 1000 questions
wrote /kaggle/working/csconda/rq2-s44+rq3-s44-maxp.jsonl 1000 questions
wrote /kaggle/working/csconda/rq2-s44+rq3-s44-trim-maxp.jsonl 1000 questions
test 511 recall@30 0.6673 sufficient@30 0.6673
wrote /kaggle/working/educoqa/aiteam+aiteamrr-512.jsonl 511 questions
wrote /kaggle/working/educoqa/aiteam+rq3-s42-maxp.jsonl 511 questions
wrote /kaggle/working/educoqa/aiteam+rq3-s42-trim-maxp.jsonl 511 questions
wrote /kaggle/working/educoqa/aiteam+rq3-s43-maxp.jsonl 511 questions
wrote /kaggle/working/educoqa/aiteam+rq3-s43-trim-maxp.jsonl 511 questions
wrote /kaggle/working/educoqa/aiteam+rq3-s44-maxp.jsonl 511 questions
wrote /kaggle/working/educoqa/aiteam+rq3-s44-trim-maxp.jsonl 511 questions
wrote /kaggle/working/educoqa/rq2-s42+aiteamrr-512.jsonl 511 questions
wrote /kaggle/working/educoqa/rq2-s42+rq3-s42-maxp.jsonl 511 questions
wrote /kaggle/working/educoqa/rq2-s42+rq3-s42-trim-maxp.jsonl 511 questions
wrote /kaggle/working/educoqa/rq2-s43+aiteamrr-512.jsonl 511 questions
wrote /kaggle/working/educoqa/rq2-s43+rq3-s43-maxp.jsonl 511 questions
wrote /kaggle/working/educoqa/rq2-s43+rq3-s43-trim-maxp.jsonl 511 questions
wrote /kaggle/working/educoqa/rq2-s44+aiteamrr-512.jsonl 511 questions
wrote /kaggle/working/educoqa/rq2-s44+rq3-s44-maxp.jsonl 511 questions
wrote /kaggle/working/educoqa/rq2-s44+rq3-s44-trim-maxp.jsonl 511 questions
test 2013 recall@30 0.7322 sufficient@30 0.7322
wrote /kaggle/working/vihealthqa/aiteam+aiteamrr-512.jsonl 2013 questions
wrote /kaggle/working/vihealthqa/aiteam+rq3-s42-maxp.jsonl 2013 questions
wrote /kaggle/working/vihealthqa/aiteam+rq3-s42-trim-maxp.jsonl 2013 questions
wrote /kaggle/working/vihealthqa/aiteam+rq3-s43-maxp.jsonl 2013 questions
wrote /kaggle/working/vihealthqa/aiteam+rq3-s43-trim-maxp.jsonl 2013 questions
wrote /kaggle/working/vihealthqa/aiteam+rq3-s44-maxp.jsonl 2013 questions
wrote /kaggle/working/vihealthqa/aiteam+rq3-s44-trim-maxp.jsonl 2013 questions
wrote /kaggle/working/vihealthqa/rq2-s42+aiteamrr-512.jsonl 2013 questions
wrote /kaggle/working/vihealthqa/rq2-s42+rq3-s42-maxp.jsonl 2013 questions
wrote /kaggle/working/vihealthqa/rq2-s42+rq3-s42-trim-maxp.jsonl 2013 questions
wrote /kaggle/working/vihealthqa/rq2-s43+aiteamrr-512.jsonl 2013 questions
wrote /kaggle/working/vihealthqa/rq2-s43+rq3-s43-maxp.jsonl 2013 questions
wrote /kaggle/working/vihealthqa/rq2-s43+rq3-s43-trim-maxp.jsonl 2013 questions
wrote /kaggle/working/vihealthqa/rq2-s44+aiteamrr-512.jsonl 2013 questions
wrote /kaggle/working/vihealthqa/rq2-s44+rq3-s44-maxp.jsonl 2013 questions
wrote /kaggle/working/vihealthqa/rq2-s44+rq3-s44-trim-maxp.jsonl 2013 questions

| Bộ | Cấu hình | Recall@30 | nDCG@10 | FE@5 | hit@1 | ΔnDCG@10 vs không rerank [CI95] |
|---|---|---:|---:|---:|---:|---|
| alqac | phase1_recall@30/aiteam | {'test': 0.9981132075471698} |
| alqac | aiteam-norerank | 0.9981 | 0.9562 | 519 | 0.9208 | – |
| alqac | aiteam+aiteamrr-512 | 0.9981 | 0.9672 | 522 | 0.9434 | +0.0110 [-0.001; +0.023] |
| alqac | aiteam+rq3-s42-maxp | 0.9981 | 0.9776 | 522 | 0.9585 | +0.0214 [+0.011; +0.032] |
| alqac | aiteam+rq3-s42-trim-maxp | 0.9981 | 0.9776 | 522 | 0.9585 | +0.0214 [+0.011; +0.032] |
| alqac | aiteam+rq3-s43-maxp | 0.9981 | 0.9749 | 523 | 0.9528 | +0.0187 [+0.008; +0.030] |
| alqac | aiteam+rq3-s43-trim-maxp | 0.9981 | 0.9749 | 523 | 0.9528 | +0.0187 [+0.008; +0.030] |
| alqac | aiteam+rq3-s44-maxp | 0.9981 | 0.9780 | 522 | 0.9604 | +0.0218 [+0.011; +0.033] |
| alqac | aiteam+rq3-s44-trim-maxp | 0.9981 | 0.9780 | 522 | 0.9604 | +0.0218 [+0.011; +0.033] |
| alqac | phase1_recall@30/rq2-s42 | {'test': 1.0, 'windows': 323, 'docs': 304} |
| alqac | rq2-s42-norerank | 1.0000 | 0.9519 | 522 | 0.8981 | – |
| alqac | rq2-s42_vs_aiteam_norerank | {'mean': -0.004243693188161351, 'ci95': [-0.014751744039447635, 0.0073442340701268686], 'ci90': [-0.013255045625566259, 0.004959193357975629], 'p_permutation': 0.4525} |
| alqac | rq2-s42+aiteamrr-512 | 1.0000 | 0.9698 | 523 | 0.9472 | +0.0179 [+0.004; +0.032] |
| alqac | rq2-s42+rq3-s42-maxp | 1.0000 | 0.9784 | 523 | 0.9585 | +0.0265 [+0.016; +0.037] |
| alqac | rq2-s42+rq3-s42-trim-maxp | 1.0000 | 0.9784 | 523 | 0.9585 | +0.0265 [+0.016; +0.037] |
| alqac | phase1_recall@30/rq2-s43 | {'test': 1.0, 'windows': 323, 'docs': 304} |
| alqac | rq2-s43-norerank | 1.0000 | 0.9529 | 523 | 0.9000 | – |
| alqac | rq2-s43_vs_aiteam_norerank | {'mean': -0.00332396384420111, 'ci95': [-0.013946332440490953, 0.007201118106388037], 'ci90': [-0.011750761779655372, 0.005551569022989025], 'p_permutation': 0.528} |
| alqac | rq2-s43+aiteamrr-512 | 1.0000 | 0.9698 | 523 | 0.9472 | +0.0170 [+0.003; +0.031] |
| alqac | rq2-s43+rq3-s43-maxp | 1.0000 | 0.9766 | 523 | 0.9547 | +0.0237 [+0.013; +0.035] |
| alqac | rq2-s43+rq3-s43-trim-maxp | 1.0000 | 0.9766 | 523 | 0.9547 | +0.0237 [+0.013; +0.035] |
| alqac | phase1_recall@30/rq2-s44 | {'test': 1.0, 'windows': 323, 'docs': 304} |
| alqac | rq2-s44-norerank | 1.0000 | 0.9548 | 523 | 0.9019 | – |
| alqac | rq2-s44_vs_aiteam_norerank | {'mean': -0.0013960156367703721, 'ci95': [-0.011263041229780123, 0.009471634640997624], 'ci90': [-0.009656031578892227, 0.007427802691518365], 'p_permutation': 0.7925} |
| alqac | rq2-s44+aiteamrr-512 | 1.0000 | 0.9698 | 523 | 0.9472 | +0.0150 [+0.001; +0.029] |
| alqac | rq2-s44+rq3-s44-maxp | 1.0000 | 0.9786 | 523 | 0.9604 | +0.0238 [+0.013; +0.034] |
| alqac | rq2-s44+rq3-s44-trim-maxp | 1.0000 | 0.9786 | 523 | 0.9604 | +0.0238 [+0.013; +0.034] |
| alqac2023 | phase1_recall@30/aiteam | {'test': 0.991256830601093} |
| alqac2023 | aiteam-norerank | 0.9913 | 0.9107 | 285 | 0.8525 | – |
| alqac2023 | aiteam+aiteamrr-512 | 0.9913 | 0.9302 | 288 | 0.8951 | +0.0195 [+0.003; +0.037] |
| alqac2023 | aiteam+rq3-s42-maxp | 0.9913 | 0.9479 | 295 | 0.9148 | +0.0371 [+0.019; +0.058] |
| alqac2023 | aiteam+rq3-s42-trim-maxp | 0.9913 | 0.9479 | 295 | 0.9148 | +0.0371 [+0.019; +0.058] |
| alqac2023 | aiteam+rq3-s43-maxp | 0.9913 | 0.9453 | 295 | 0.9082 | +0.0346 [+0.018; +0.054] |
| alqac2023 | aiteam+rq3-s43-trim-maxp | 0.9913 | 0.9453 | 295 | 0.9082 | +0.0346 [+0.018; +0.054] |
| alqac2023 | aiteam+rq3-s44-maxp | 0.9913 | 0.9529 | 296 | 0.9246 | +0.0421 [+0.025; +0.063] |
| alqac2023 | aiteam+rq3-s44-trim-maxp | 0.9913 | 0.9529 | 296 | 0.9246 | +0.0421 [+0.025; +0.063] |
| alqac2023 | phase1_recall@30/rq2-s42 | {'test': 0.9819672131147541, 'windows': 2484, 'docs': 2249} |
| alqac2023 | rq2-s42-norerank | 0.9820 | 0.8740 | 279 | 0.7803 | – |
| alqac2023 | rq2-s42_vs_aiteam_norerank | {'mean': -0.03670407734794486, 'ci95': [-0.05950461226935838, -0.012365230024406834], 'ci90': [-0.056149717299695937, -0.016414293700790526], 'p_permutation': 0.0025} |
| alqac2023 | rq2-s42+aiteamrr-512 | 0.9820 | 0.9294 | 289 | 0.8984 | +0.0553 [+0.031; +0.081] |
| alqac2023 | rq2-s42+rq3-s42-maxp | 0.9820 | 0.9426 | 294 | 0.9082 | +0.0686 [+0.048; +0.090] |
| alqac2023 | rq2-s42+rq3-s42-trim-maxp | 0.9820 | 0.9426 | 294 | 0.9082 | +0.0686 [+0.048; +0.090] |
| alqac2023 | phase1_recall@30/rq2-s43 | {'test': 0.9819672131147541, 'windows': 2484, 'docs': 2249} |
| alqac2023 | rq2-s43-norerank | 0.9820 | 0.8789 | 285 | 0.7836 | – |
| alqac2023 | rq2-s43_vs_aiteam_norerank | {'mean': -0.03179821510397438, 'ci95': [-0.05495411726360136, -0.0075682930558084475], 'ci90': [-0.051412651478810856, -0.011903551582864418], 'p_permutation': 0.0095} |
| alqac2023 | rq2-s43+aiteamrr-512 | 0.9820 | 0.9266 | 289 | 0.8951 | +0.0476 [+0.024; +0.072] |
| alqac2023 | rq2-s43+rq3-s43-maxp | 0.9820 | 0.9416 | 293 | 0.9082 | +0.0626 [+0.042; +0.083] |
| alqac2023 | rq2-s43+rq3-s43-trim-maxp | 0.9820 | 0.9416 | 293 | 0.9082 | +0.0626 [+0.042; +0.083] |
| alqac2023 | phase1_recall@30/rq2-s44 | {'test': 0.978688524590164, 'windows': 2484, 'docs': 2249} |
| alqac2023 | rq2-s44-norerank | 0.9787 | 0.8787 | 281 | 0.7869 | – |
| alqac2023 | rq2-s44_vs_aiteam_norerank | {'mean': -0.03199898537700431, 'ci95': [-0.05428875354492486, -0.008411878600132698], 'ci90': [-0.0512180957452203, -0.011981516760118239], 'p_permutation': 0.0075} |
| alqac2023 | rq2-s44+aiteamrr-512 | 0.9787 | 0.9249 | 288 | 0.8951 | +0.0462 [+0.023; +0.071] |
| alqac2023 | rq2-s44+rq3-s44-maxp | 0.9787 | 0.9469 | 294 | 0.9213 | +0.0681 [+0.048; +0.090] |
| alqac2023 | rq2-s44+rq3-s44-trim-maxp | 0.9787 | 0.9469 | 294 | 0.9213 | +0.0681 [+0.048; +0.090] |
| alqac2024 | phase1_recall@30/aiteam | {'test': 0.9908789386401327} |
| alqac2024 | aiteam-norerank | 0.9909 | 0.9071 | 375 | 0.8458 | – |
| alqac2024 | aiteam+aiteamrr-512 | 0.9909 | 0.9253 | 376 | 0.8905 | +0.0182 [+0.004; +0.034] |
| alqac2024 | aiteam+rq3-s42-maxp | 0.9909 | 0.9215 | 377 | 0.8856 | +0.0144 [-0.005; +0.036] |
| alqac2024 | aiteam+rq3-s42-trim-maxp | 0.9909 | 0.9210 | 376 | 0.8856 | +0.0139 [-0.006; +0.035] |
| alqac2024 | aiteam+rq3-s43-maxp | 0.9909 | 0.9158 | 376 | 0.8731 | +0.0087 [-0.011; +0.030] |
| alqac2024 | aiteam+rq3-s43-trim-maxp | 0.9909 | 0.9150 | 376 | 0.8731 | +0.0079 [-0.013; +0.029] |
| alqac2024 | aiteam+rq3-s44-maxp | 0.9909 | 0.9252 | 376 | 0.8905 | +0.0181 [-0.001; +0.039] |
| alqac2024 | aiteam+rq3-s44-trim-maxp | 0.9909 | 0.9244 | 376 | 0.8905 | +0.0173 [-0.002; +0.039] |
| alqac2024 | phase1_recall@30/rq2-s42 | {'test': 0.9805140961857379, 'windows': 2484, 'docs': 2249} |
| alqac2024 | rq2-s42-norerank | 0.9805 | 0.8631 | 363 | 0.7736 | – |
| alqac2024 | rq2-s42_vs_aiteam_norerank | {'mean': -0.0440347363970649, 'ci95': [-0.06536312124235742, -0.022095861650180286], 'ci90': [-0.06202816409448403, -0.025933262440999486], 'p_permutation': 0.0002} |
| alqac2024 | rq2-s42+aiteamrr-512 | 0.9805 | 0.9259 | 378 | 0.8930 | +0.0628 [+0.041; +0.086] |
| alqac2024 | rq2-s42+rq3-s42-maxp | 0.9805 | 0.9180 | 375 | 0.8856 | +0.0550 [+0.032; +0.078] |
| alqac2024 | rq2-s42+rq3-s42-trim-maxp | 0.9805 | 0.9176 | 374 | 0.8856 | +0.0545 [+0.032; +0.078] |
| alqac2024 | phase1_recall@30/rq2-s43 | {'test': 0.9805140961857379, 'windows': 2484, 'docs': 2249} |
| alqac2024 | rq2-s43-norerank | 0.9805 | 0.8684 | 368 | 0.7786 | – |
| alqac2024 | rq2-s43_vs_aiteam_norerank | {'mean': -0.038675392557672494, 'ci95': [-0.06031289933302274, -0.016896547770365984], 'ci90': [-0.05664874389550657, -0.020623963681187157], 'p_permutation': 0.0003} |
| alqac2024 | rq2-s43+aiteamrr-512 | 0.9805 | 0.9236 | 377 | 0.8905 | +0.0552 [+0.033; +0.078] |
| alqac2024 | rq2-s43+rq3-s43-maxp | 0.9805 | 0.9149 | 372 | 0.8781 | +0.0465 [+0.025; +0.068] |
| alqac2024 | rq2-s43+rq3-s43-trim-maxp | 0.9805 | 0.9148 | 372 | 0.8781 | +0.0464 [+0.025; +0.068] |
| alqac2024 | phase1_recall@30/rq2-s44 | {'test': 0.9780265339966832, 'windows': 2484, 'docs': 2249} |
| alqac2024 | rq2-s44-norerank | 0.9780 | 0.8675 | 363 | 0.7811 | – |
| alqac2024 | rq2-s44_vs_aiteam_norerank | {'mean': -0.039581293361180145, 'ci95': [-0.06021066057452239, -0.01788122254176163], 'ci90': [-0.05778042637338538, -0.02150428008767278], 'p_permutation': 0.0002} |
| alqac2024 | rq2-s44+aiteamrr-512 | 0.9780 | 0.9224 | 376 | 0.8905 | +0.0549 [+0.032; +0.077] |
| alqac2024 | rq2-s44+rq3-s44-maxp | 0.9780 | 0.9193 | 374 | 0.8881 | +0.0518 [+0.029; +0.075] |
| alqac2024 | rq2-s44+rq3-s44-trim-maxp | 0.9780 | 0.9184 | 373 | 0.8881 | +0.0508 [+0.028; +0.074] |
| alqac2025 | phase1_recall@30/aiteam | {'test': 0.9831067161104244} |
| alqac2025 | aiteam-norerank | 0.9831 | 0.8939 | 756 | 0.8183 | – |
| alqac2025 | aiteam+aiteamrr-512 | 0.9831 | 0.9242 | 766 | 0.8813 | +0.0303 [+0.018; +0.043] |
| alqac2025 | aiteam+rq3-s42-maxp | 0.9831 | 0.9276 | 774 | 0.8801 | +0.0337 [+0.020; +0.048] |
| alqac2025 | aiteam+rq3-s42-trim-maxp | 0.9831 | 0.9276 | 774 | 0.8801 | +0.0337 [+0.020; +0.048] |
| alqac2025 | aiteam+rq3-s43-maxp | 0.9831 | 0.9234 | 770 | 0.8776 | +0.0295 [+0.016; +0.043] |
| alqac2025 | aiteam+rq3-s43-trim-maxp | 0.9831 | 0.9234 | 770 | 0.8776 | +0.0295 [+0.016; +0.043] |
| alqac2025 | aiteam+rq3-s44-maxp | 0.9831 | 0.9274 | 770 | 0.8789 | +0.0335 [+0.021; +0.047] |
| alqac2025 | aiteam+rq3-s44-trim-maxp | 0.9831 | 0.9274 | 771 | 0.8789 | +0.0335 [+0.021; +0.047] |
| alqac2025 | phase1_recall@30/rq2-s42 | {'test': 0.980840543881335, 'windows': 4130, 'docs': 3363} |
| alqac2025 | rq2-s42-norerank | 0.9808 | 0.8553 | 737 | 0.7528 | – |
| alqac2025 | rq2-s42_vs_aiteam_norerank | {'mean': -0.03858029966470858, 'ci95': [-0.05396975719461463, -0.023740461442851392], 'ci90': [-0.051539895994462154, -0.025529805681679858], 'p_permutation': 0.0} |
| alqac2025 | rq2-s42+aiteamrr-512 | 0.9808 | 0.9269 | 768 | 0.8863 | +0.0716 [+0.055; +0.089] |
| alqac2025 | rq2-s42+rq3-s42-maxp | 0.9808 | 0.9252 | 772 | 0.8776 | +0.0699 [+0.054; +0.086] |
| alqac2025 | rq2-s42+rq3-s42-trim-maxp | 0.9808 | 0.9252 | 772 | 0.8776 | +0.0699 [+0.054; +0.086] |
| alqac2025 | phase1_recall@30/rq2-s43 | {'test': 0.9833127317676144, 'windows': 4130, 'docs': 3363} |
| alqac2025 | rq2-s43-norerank | 0.9833 | 0.8610 | 747 | 0.7565 | – |
| alqac2025 | rq2-s43_vs_aiteam_norerank | {'mean': -0.0329523774357648, 'ci95': [-0.047947652369389714, -0.01763230158675964], 'ci90': [-0.04595292402904294, -0.019730866450754236], 'p_permutation': 0.0} |
| alqac2025 | rq2-s43+aiteamrr-512 | 0.9833 | 0.9274 | 770 | 0.8863 | +0.0665 [+0.050; +0.083] |
| alqac2025 | rq2-s43+rq3-s43-maxp | 0.9833 | 0.9244 | 769 | 0.8801 | +0.0634 [+0.048; +0.080] |
| alqac2025 | rq2-s43+rq3-s43-trim-maxp | 0.9833 | 0.9244 | 769 | 0.8801 | +0.0634 [+0.048; +0.080] |
| alqac2025 | phase1_recall@30/rq2-s44 | {'test': 0.980840543881335, 'windows': 4130, 'docs': 3363} |
| alqac2025 | rq2-s44-norerank | 0.9808 | 0.8586 | 742 | 0.7528 | – |
| alqac2025 | rq2-s44_vs_aiteam_norerank | {'mean': -0.03532291895533676, 'ci95': [-0.05127876999294975, -0.01995371965543918], 'ci90': [-0.04793380732658986, -0.022921778274843926], 'p_permutation': 0.0} |
| alqac2025 | rq2-s44+aiteamrr-512 | 0.9808 | 0.9262 | 769 | 0.8850 | +0.0676 [+0.052; +0.084] |
| alqac2025 | rq2-s44+rq3-s44-maxp | 0.9808 | 0.9252 | 772 | 0.8789 | +0.0667 [+0.051; +0.083] |
| alqac2025 | rq2-s44+rq3-s44-trim-maxp | 0.9808 | 0.9249 | 772 | 0.8789 | +0.0663 [+0.051; +0.083] |
| csconda | phase1_recall@30/aiteam | {'test': 0.466} |
| csconda | aiteam-norerank | 0.4660 | 0.2642 | 318 | 0.1610 | – |
| csconda | aiteam+aiteamrr-512 | 0.4660 | 0.3247 | 392 | 0.2110 | +0.0605 [+0.045; +0.077] |
| csconda | aiteam+rq3-s42-maxp | 0.4660 | 0.3176 | 373 | 0.2180 | +0.0534 [+0.036; +0.071] |
| csconda | aiteam+rq3-s42-trim-maxp | 0.4660 | 0.3046 | 361 | 0.2010 | +0.0403 [+0.022; +0.058] |
| csconda | aiteam+rq3-s43-maxp | 0.4660 | 0.3178 | 372 | 0.2230 | +0.0536 [+0.035; +0.071] |
| csconda | aiteam+rq3-s43-trim-maxp | 0.4660 | 0.3043 | 362 | 0.2010 | +0.0401 [+0.022; +0.057] |
| csconda | aiteam+rq3-s44-maxp | 0.4660 | 0.3147 | 372 | 0.2130 | +0.0505 [+0.033; +0.067] |
| csconda | aiteam+rq3-s44-trim-maxp | 0.4660 | 0.3001 | 351 | 0.1990 | +0.0359 [+0.018; +0.053] |
| csconda | phase1_recall@30/rq2-s42 | {'test': 0.385, 'windows': 8349, 'docs': 8349} |
| csconda | rq2-s42-norerank | 0.3850 | 0.2025 | 239 | 0.1210 | – |
| csconda | rq2-s42_vs_aiteam_norerank | {'mean': -0.061681434608444656, 'ci95': [-0.08003815353656947, -0.04245666139598274], 'ci90': [-0.07702646012836105, -0.04560242200312146], 'p_permutation': 0.0} |
| csconda | rq2-s42+aiteamrr-512 | 0.3850 | 0.2844 | 334 | 0.2010 | +0.0819 [+0.065; +0.099] |
| csconda | rq2-s42+rq3-s42-maxp | 0.3850 | 0.2740 | 316 | 0.1940 | +0.0714 [+0.055; +0.088] |
| csconda | rq2-s42+rq3-s42-trim-maxp | 0.3850 | 0.2636 | 305 | 0.1810 | +0.0611 [+0.043; +0.079] |
| csconda | phase1_recall@30/rq2-s43 | {'test': 0.387, 'windows': 8349, 'docs': 8349} |
| csconda | rq2-s43-norerank | 0.3870 | 0.2044 | 243 | 0.1270 | – |
| csconda | rq2-s43_vs_aiteam_norerank | {'mean': -0.05977933391133212, 'ci95': [-0.07760518387018935, -0.04079116559238648], 'ci90': [-0.07492318912297172, -0.044100531721035646], 'p_permutation': 0.0} |
| csconda | rq2-s43+aiteamrr-512 | 0.3870 | 0.2867 | 337 | 0.2010 | +0.0822 [+0.064; +0.100] |
| csconda | rq2-s43+rq3-s43-maxp | 0.3870 | 0.2782 | 320 | 0.1960 | +0.0738 [+0.056; +0.091] |
| csconda | rq2-s43+rq3-s43-trim-maxp | 0.3870 | 0.2677 | 310 | 0.1820 | +0.0633 [+0.046; +0.080] |
| csconda | phase1_recall@30/rq2-s44 | {'test': 0.372, 'windows': 8349, 'docs': 8349} |
| csconda | rq2-s44-norerank | 0.3720 | 0.2018 | 237 | 0.1210 | – |
| csconda | rq2-s44_vs_aiteam_norerank | {'mean': -0.06243347039008518, 'ci95': [-0.08070302758507313, -0.04366873441941078], 'ci90': [-0.077491532275415, -0.047008610036165424], 'p_permutation': 0.0} |
| csconda | rq2-s44+aiteamrr-512 | 0.3720 | 0.2750 | 320 | 0.1930 | +0.0732 [+0.057; +0.089] |
| csconda | rq2-s44+rq3-s44-maxp | 0.3720 | 0.2596 | 305 | 0.1790 | +0.0579 [+0.041; +0.074] |
| csconda | rq2-s44+rq3-s44-trim-maxp | 0.3720 | 0.2525 | 294 | 0.1740 | +0.0507 [+0.034; +0.067] |
| educoqa | phase1_recall@30/aiteam | {'test': 0.6673189823874756} |
| educoqa | aiteam-norerank | 0.6673 | 0.3301 | 213 | 0.1781 | – |
| educoqa | aiteam+aiteamrr-512 | 0.6673 | 0.3381 | 213 | 0.1898 | +0.0080 [-0.014; +0.030] |
| educoqa | aiteam+rq3-s42-maxp | 0.6673 | 0.3899 | 239 | 0.2544 | +0.0598 [+0.037; +0.083] |
| educoqa | aiteam+rq3-s42-trim-maxp | 0.6673 | 0.3923 | 240 | 0.2603 | +0.0622 [+0.038; +0.085] |
| educoqa | aiteam+rq3-s43-maxp | 0.6673 | 0.3848 | 235 | 0.2466 | +0.0548 [+0.031; +0.077] |
| educoqa | aiteam+rq3-s43-trim-maxp | 0.6673 | 0.3895 | 237 | 0.2583 | +0.0594 [+0.036; +0.082] |
| educoqa | aiteam+rq3-s44-maxp | 0.6673 | 0.3873 | 238 | 0.2564 | +0.0572 [+0.033; +0.080] |
| educoqa | aiteam+rq3-s44-trim-maxp | 0.6673 | 0.3890 | 236 | 0.2544 | +0.0589 [+0.035; +0.082] |
| educoqa | phase1_recall@30/rq2-s42 | {'test': 0.6810176125244618, 'windows': 274, 'docs': 248} |
| educoqa | rq2-s42-norerank | 0.6810 | 0.3738 | 229 | 0.2270 | – |
| educoqa | rq2-s42_vs_aiteam_norerank | {'mean': 0.043772304525932476, 'ci95': [0.019881925557620504, 0.0679924313780089], 'ci90': [0.02349727643665165, 0.06457408095951277], 'p_permutation': 0.0003} |
| educoqa | rq2-s42+aiteamrr-512 | 0.6810 | 0.3377 | 213 | 0.1879 | -0.0361 [-0.059; -0.013] |
| educoqa | rq2-s42+rq3-s42-maxp | 0.6810 | 0.3966 | 250 | 0.2583 | +0.0228 [+0.003; +0.044] |
| educoqa | rq2-s42+rq3-s42-trim-maxp | 0.6810 | 0.3991 | 248 | 0.2661 | +0.0253 [+0.005; +0.046] |
| educoqa | phase1_recall@30/rq2-s43 | {'test': 0.6810176125244618, 'windows': 274, 'docs': 248} |
| educoqa | rq2-s43-norerank | 0.6810 | 0.3812 | 236 | 0.2368 | – |
| educoqa | rq2-s43_vs_aiteam_norerank | {'mean': 0.05118257698016828, 'ci95': [0.026748013739130296, 0.07612578218859703], 'ci90': [0.030264282742623775, 0.07268343038694085], 'p_permutation': 0.0} |
| educoqa | rq2-s43+aiteamrr-512 | 0.6810 | 0.3373 | 213 | 0.1879 | -0.0440 [-0.068; -0.021] |
| educoqa | rq2-s43+rq3-s43-maxp | 0.6810 | 0.3897 | 236 | 0.2544 | +0.0085 [-0.010; +0.029] |
| educoqa | rq2-s43+rq3-s43-trim-maxp | 0.6810 | 0.3962 | 238 | 0.2661 | +0.0150 [-0.004; +0.036] |
| educoqa | phase1_recall@30/rq2-s44 | {'test': 0.6790606653620352, 'windows': 274, 'docs': 248} |
| educoqa | rq2-s44-norerank | 0.6791 | 0.3777 | 230 | 0.2309 | – |
| educoqa | rq2-s44_vs_aiteam_norerank | {'mean': 0.047641472377508945, 'ci95': [0.02381233549267976, 0.07195981181901595], 'ci90': [0.02698728860880962, 0.0689709681557845], 'p_permutation': 0.0} |
| educoqa | rq2-s44+aiteamrr-512 | 0.6791 | 0.3382 | 212 | 0.1859 | -0.0395 [-0.062; -0.016] |
| educoqa | rq2-s44+rq3-s44-maxp | 0.6791 | 0.3959 | 241 | 0.2642 | +0.0182 [-0.002; +0.039] |
| educoqa | rq2-s44+rq3-s44-trim-maxp | 0.6791 | 0.3947 | 239 | 0.2622 | +0.0170 [-0.003; +0.038] |
| vihealthqa | phase1_recall@30/aiteam | {'test': 0.73224043715847} |
| vihealthqa | aiteam-norerank | 0.7322 | 0.5112 | 1143 | 0.4009 | – |
| vihealthqa | aiteam+aiteamrr-512 | 0.7322 | 0.5095 | 1145 | 0.3915 | -0.0017 [-0.014; +0.010] |
| vihealthqa | aiteam+rq3-s42-maxp | 0.7322 | 0.5176 | 1129 | 0.4133 | +0.0064 [-0.006; +0.019] |
| vihealthqa | aiteam+rq3-s42-trim-maxp | 0.7322 | 0.5190 | 1137 | 0.4163 | +0.0077 [-0.004; +0.021] |
| vihealthqa | aiteam+rq3-s43-maxp | 0.7322 | 0.5124 | 1137 | 0.4014 | +0.0012 [-0.011; +0.013] |
| vihealthqa | aiteam+rq3-s43-trim-maxp | 0.7322 | 0.5126 | 1141 | 0.3999 | +0.0014 [-0.011; +0.013] |
| vihealthqa | aiteam+rq3-s44-maxp | 0.7322 | 0.5015 | 1118 | 0.3850 | -0.0098 [-0.022; +0.003] |
| vihealthqa | aiteam+rq3-s44-trim-maxp | 0.7322 | 0.5043 | 1120 | 0.3905 | -0.0069 [-0.019; +0.006] |
| vihealthqa | phase1_recall@30/rq2-s42 | {'test': 0.7098857426726279, 'windows': 10145, 'docs': 9885} |
| vihealthqa | rq2-s42-norerank | 0.7099 | 0.4785 | 1096 | 0.3547 | – |
| vihealthqa | rq2-s42_vs_aiteam_norerank | {'mean': -0.032738705911975724, 'ci95': [-0.04606485536802973, -0.019209275281611392], 'ci90': [-0.04390601343634459, -0.021463648510979597], 'p_permutation': 0.0} |
| vihealthqa | rq2-s42+aiteamrr-512 | 0.7099 | 0.5038 | 1120 | 0.3910 | +0.0253 [+0.013; +0.037] |
| vihealthqa | rq2-s42+rq3-s42-maxp | 0.7099 | 0.5069 | 1112 | 0.4044 | +0.0284 [+0.017; +0.039] |
| vihealthqa | rq2-s42+rq3-s42-trim-maxp | 0.7099 | 0.5071 | 1116 | 0.4049 | +0.0286 [+0.017; +0.040] |
| vihealthqa | phase1_recall@30/rq2-s43 | {'test': 0.7108792846497765, 'windows': 10145, 'docs': 9885} |
| vihealthqa | rq2-s43-norerank | 0.7109 | 0.4744 | 1089 | 0.3502 | – |
| vihealthqa | rq2-s43_vs_aiteam_norerank | {'mean': -0.03689107592541235, 'ci95': [-0.05025038318949896, -0.02321214308333696], 'ci90': [-0.048107267752554, -0.025398695848670234], 'p_permutation': 0.0} |
| vihealthqa | rq2-s43+aiteamrr-512 | 0.7109 | 0.5036 | 1118 | 0.3900 | +0.0293 [+0.018; +0.041] |
| vihealthqa | rq2-s43+rq3-s43-maxp | 0.7109 | 0.4991 | 1111 | 0.3880 | +0.0248 [+0.013; +0.036] |
| vihealthqa | rq2-s43+rq3-s43-trim-maxp | 0.7109 | 0.4978 | 1121 | 0.3860 | +0.0234 [+0.012; +0.035] |
| vihealthqa | phase1_recall@30/rq2-s44 | {'test': 0.7088922006954794, 'windows': 10145, 'docs': 9885} |
| vihealthqa | rq2-s44-norerank | 0.7089 | 0.4736 | 1079 | 0.3453 | – |
| vihealthqa | rq2-s44_vs_aiteam_norerank | {'mean': -0.03767962844013626, 'ci95': [-0.051331451907307896, -0.024264572401068052], 'ci90': [-0.04875757470036163, -0.026180560807318617], 'p_permutation': 0.0} |
| vihealthqa | rq2-s44+aiteamrr-512 | 0.7089 | 0.5028 | 1112 | 0.3905 | +0.0293 [+0.018; +0.041] |
| vihealthqa | rq2-s44+rq3-s44-maxp | 0.7089 | 0.4917 | 1111 | 0.3751 | +0.0181 [+0.007; +0.030] |
| vihealthqa | rq2-s44+rq3-s44-trim-maxp | 0.7089 | 0.4938 | 1113 | 0.3790 | +0.0202 [+0.009; +0.032] |

```
