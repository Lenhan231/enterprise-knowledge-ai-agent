# RQ4: interaction, CI theo cụm, ALQAC bỏ câu rò rỉ (17/12/2026)

Kernel [anquocc/rq-cluster-check](https://www.kaggle.com/code/anquocc/rq-cluster-check) v1 (CPU, public), script [../scripts/rq_cluster.py](../scripts/rq_cluster.py), repo 84318dc. Chỉ chấm lại ranking đã lưu (kernel commit-6e30506, crossdomain-eval-2x2, zalo-rq2rq3-test, rq4-fix), không chạy model. Cụm = thành phần liên thông của các câu dùng chung ít nhất một điều đúng; bootstrap 10.000 lần, lấy mẫu lại theo cụm (seed 42). Cột `câu` là bootstrap theo câu để đối chiếu. Phân tích làm sau khi đã xem test (rà soát 17/12).

Phần RQ1 của cùng kernel ở [../../rq1/results/v2-test/cluster-ci.md](../../rq1/results/v2-test/cluster-ci.md).

## Clusters
{"zalo-all788": 442, "zalo-noND100_582": 435, "zalo-test": 442, "alqac2023": 197, "alqac2024": 264, "alqac2025": 502, "alqac-multigold": 304, "csconda-multigold": 953, "educoqa-multigold": 247, "vihealthqa": 2008}

## RQ4 interaction I = Y11 - Y10 - Y01 + Y00 (nDCG@10, seed mean); cells Y00 Y01 Y10 Y11
| zalo-test | +0.0023 | cụm [-0.0120; +0.0244] | câu [-0.0070; +0.0123] | 442 cụm / 788 câu | cells 0.8522 0.8401 0.8635 0.8537 |
| alqac2023 | -0.0018 | cụm [-0.0058; +0.0023] | câu [-0.0060; +0.0021] | 197 cụm / 305 câu | cells 0.9302 0.9487 0.9270 0.9437 |
| alqac2024 | -0.0021 | cụm [-0.0060; +0.0018] | câu [-0.0062; +0.0019] | 264 cụm / 402 câu | cells 0.9253 0.9208 0.9240 0.9174 |
| alqac2025 | -0.0039 | cụm [-0.0087; +0.0002] | câu [-0.0091; +0.0009] | 502 cụm / 809 câu | cells 0.9242 0.9261 0.9269 0.9249 |
| alqac-multigold | -0.0016 | cụm [-0.0053; +0.0018] | câu [-0.0050; +0.0016] | 304 cụm / 529 câu | cells 0.9671 0.9768 0.9698 0.9778 |
| csconda-multigold | -0.0019 | cụm [-0.0124; +0.0089] | câu [-0.0124; +0.0089] | 953 cụm / 953 câu | cells 0.3520 0.3382 0.3064 0.2908 |
| educoqa-multigold | +0.0072 | cụm [-0.0058; +0.0209] | câu [-0.0039; +0.0190] | 247 cụm / 509 câu | cells 0.3385 0.3875 0.3383 0.3945 |
| vihealthqa | -0.0051 | cụm [-0.0119; +0.0018] | câu [-0.0121; +0.0017] | 2008 cụm / 2013 câu | cells 0.5095 0.5105 0.5034 0.4992 |

## RQ4 family + RQ3 vs aiteamrr-maxp (cluster CI95)
| zalo-test/vs_aiteam+aiteamrr-512 | +0.0015 | cụm [-0.0467; +0.0696] | câu [-0.0174; +0.0206] | 442 cụm / 788 câu |
| zalo-test/vs_rq2+aiteamrr-512 | -0.0099 | cụm [-0.0556; +0.0499] | câu [-0.0271; +0.0077] | 442 cụm / 788 câu |
| zalo-test/vs_aiteam+rq3 | +0.0136 | cụm [-0.0060; +0.0468] | câu [+0.0033; +0.0250] | 442 cụm / 788 câu |
| zalo-test/rq3_vs_aiteamrr-maxp | -0.0286 | cụm [-0.0452; -0.0104] | câu [-0.0401; -0.0173] | 442 cụm / 788 câu |
| alqac2023/vs_aiteam+aiteamrr-512 | +0.0135 | cụm [-0.0064; +0.0336] | câu [-0.0037; +0.0313] | 197 cụm / 305 câu |
| alqac2023/vs_rq2+aiteamrr-512 | +0.0167 | cụm [-0.0002; +0.0349] | câu [+0.0011; +0.0335] | 197 cụm / 305 câu |
| alqac2023/vs_aiteam+rq3 | -0.0050 | cụm [-0.0139; +0.0004] | câu [-0.0134; +0.0002] | 197 cụm / 305 câu |
| alqac2023/rq3_vs_aiteamrr-maxp | +0.0077 | cụm [-0.0039; +0.0196] | câu [-0.0044; +0.0200] | 197 cụm / 305 câu |
| alqac2024/vs_aiteam+aiteamrr-512 | -0.0078 | cụm [-0.0290; +0.0127] | câu [-0.0263; +0.0106] | 264 cụm / 402 câu |
| alqac2024/vs_rq2+aiteamrr-512 | -0.0066 | cụm [-0.0259; +0.0127] | câu [-0.0246; +0.0111] | 264 cụm / 402 câu |
| alqac2024/vs_aiteam+rq3 | -0.0034 | cụm [-0.0108; +0.0025] | câu [-0.0103; +0.0024] | 264 cụm / 402 câu |
| alqac2024/rq3_vs_aiteamrr-maxp | -0.0144 | cụm [-0.0303; -0.0002] | câu [-0.0298; +0.0001] | 264 cụm / 402 câu |
| alqac2025/vs_aiteam+aiteamrr-512 | +0.0008 | cụm [-0.0138; +0.0147] | câu [-0.0117; +0.0130] | 502 cụm / 809 câu |
| alqac2025/vs_rq2+aiteamrr-512 | -0.0019 | cụm [-0.0147; +0.0106] | câu [-0.0134; +0.0095] | 502 cụm / 809 câu |
| alqac2025/vs_aiteam+rq3 | -0.0012 | cụm [-0.0075; +0.0051] | câu [-0.0071; +0.0046] | 502 cụm / 809 câu |
| alqac2025/rq3_vs_aiteamrr-maxp | -0.0073 | cụm [-0.0170; +0.0023] | câu [-0.0166; +0.0018] | 502 cụm / 809 câu |
| alqac-multigold/vs_aiteam+aiteamrr-512 | +0.0107 | cụm [-0.0019; +0.0247] | câu [+0.0002; +0.0219] | 304 cụm / 529 câu |
| alqac-multigold/vs_rq2+aiteamrr-512 | +0.0080 | cụm [-0.0035; +0.0211] | câu [-0.0025; +0.0194] | 304 cụm / 529 câu |
| alqac-multigold/vs_aiteam+rq3 | +0.0010 | cụm [-0.0006; +0.0038] | câu [-0.0007; +0.0038] | 304 cụm / 529 câu |
| alqac-multigold/rq3_vs_aiteamrr-maxp | +0.0023 | cụm [-0.0056; +0.0104] | câu [-0.0057; +0.0103] | 304 cụm / 529 câu |
| csconda-multigold/vs_aiteam+aiteamrr-512 | -0.0611 | cụm [-0.0812; -0.0410] | câu [-0.0812; -0.0410] | 953 cụm / 953 câu |
| csconda-multigold/vs_rq2+aiteamrr-512 | -0.0156 | cụm [-0.0267; -0.0047] | câu [-0.0267; -0.0047] | 953 cụm / 953 câu |
| csconda-multigold/vs_aiteam+rq3 | -0.0474 | cụm [-0.0648; -0.0306] | câu [-0.0648; -0.0306] | 953 cụm / 953 câu |
| csconda-multigold/rq3_vs_aiteamrr-maxp | -0.0137 | cụm [-0.0267; -0.0008] | câu [-0.0267; -0.0008] | 953 cụm / 953 câu |
| educoqa-multigold/vs_aiteam+aiteamrr-512 | +0.0560 | cụm [+0.0309; +0.0819] | câu [+0.0346; +0.0780] | 247 cụm / 509 câu |
| educoqa-multigold/vs_rq2+aiteamrr-512 | +0.0562 | cụm [+0.0353; +0.0773] | câu [+0.0373; +0.0759] | 247 cụm / 509 câu |
| educoqa-multigold/vs_aiteam+rq3 | +0.0070 | cụm [-0.0064; +0.0221] | câu [-0.0057; +0.0207] | 247 cụm / 509 câu |
| educoqa-multigold/rq3_vs_aiteamrr-maxp | +0.0428 | cụm [+0.0204; +0.0656] | câu [+0.0237; +0.0615] | 247 cụm / 509 câu |
| vihealthqa/vs_aiteam+aiteamrr-512 | -0.0103 | cụm [-0.0229; +0.0022] | câu [-0.0230; +0.0020] | 2008 cụm / 2013 câu |
| vihealthqa/vs_rq2+aiteamrr-512 | -0.0042 | cụm [-0.0146; +0.0062] | câu [-0.0147; +0.0061] | 2008 cụm / 2013 câu |
| vihealthqa/vs_aiteam+rq3 | -0.0113 | cụm [-0.0189; -0.0037] | câu [-0.0191; -0.0036] | 2008 cụm / 2013 câu |
| vihealthqa/rq3_vs_aiteamrr-maxp | -0.0003 | cụm [-0.0106; +0.0100] | câu [-0.0105; +0.0100] | 2008 cụm / 2013 câu |

## ALQAC without leaked questions
### alqac2023: 305 -> 279
| rq2_vs_aiteam/all | -0.0335 | cụm [-0.0604; -0.0061] | câu [-0.0572; -0.0100] | 197 cụm / 305 câu |
| rq2_vs_aiteam/clean | -0.0445 | cụm [-0.0669; -0.0221] | câu [-0.0668; -0.0234] | 187 cụm / 279 câu |
| rq3_vs_aiteamrr-maxp/all | +0.0077 | cụm [-0.0039; +0.0196] | câu [-0.0044; +0.0200] | 197 cụm / 305 câu |
| rq3_vs_aiteamrr-maxp/clean | +0.0082 | cụm [-0.0045; +0.0214] | câu [-0.0046; +0.0220] | 187 cụm / 279 câu |
| both_vs_aiteam+aiteamrr-512/all | +0.0135 | cụm [-0.0064; +0.0336] | câu [-0.0037; +0.0313] | 197 cụm / 305 câu |
| both_vs_aiteam+aiteamrr-512/clean | +0.0081 | cụm [-0.0093; +0.0246] | câu [-0.0084; +0.0252] | 187 cụm / 279 câu |
| ndcg/aiteam-norerank/clean | 0.9220 |
| ndcg/aiteam+aiteamrr-512/clean | 0.9349 |
| ndcg/aiteam+aiteamrr-maxp/clean | 0.9388 |
| ndcg/rq2-sS-norerank/clean | 0.8775 |
| ndcg/aiteam+rq3-sS-maxp/clean | 0.9471 |
| ndcg/rq2-sS+rq3-sS-maxp/clean | 0.9430 |
### alqac2024: 402 -> 371
| rq2_vs_aiteam/all | -0.0408 | cụm [-0.0638; -0.0169] | câu [-0.0614; -0.0193] | 264 cụm / 402 câu |
| rq2_vs_aiteam/clean | -0.0491 | cụm [-0.0695; -0.0295] | câu [-0.0689; -0.0299] | 250 cụm / 371 câu |
| rq3_vs_aiteamrr-maxp/all | -0.0144 | cụm [-0.0303; -0.0002] | câu [-0.0298; +0.0001] | 264 cụm / 402 câu |
| rq3_vs_aiteamrr-maxp/clean | -0.0130 | cụm [-0.0288; +0.0020] | câu [-0.0290; +0.0024] | 250 cụm / 371 câu |
| both_vs_aiteam+aiteamrr-512/all | -0.0078 | cụm [-0.0290; +0.0127] | câu [-0.0263; +0.0106] | 264 cụm / 402 câu |
| both_vs_aiteam+aiteamrr-512/clean | -0.0124 | cụm [-0.0309; +0.0051] | câu [-0.0304; +0.0049] | 250 cụm / 371 câu |
| ndcg/aiteam-norerank/clean | 0.9184 |
| ndcg/aiteam+aiteamrr-512/clean | 0.9319 |
| ndcg/aiteam+aiteamrr-maxp/clean | 0.9368 |
| ndcg/rq2-sS-norerank/clean | 0.8693 |
| ndcg/aiteam+rq3-sS-maxp/clean | 0.9238 |
| ndcg/rq2-sS+rq3-sS-maxp/clean | 0.9195 |
### alqac2025: 809 -> 776
| rq2_vs_aiteam/all | -0.0356 | cụm [-0.0551; -0.0170] | câu [-0.0509; -0.0203] | 502 cụm / 809 câu |
| rq2_vs_aiteam/clean | -0.0406 | cụm [-0.0595; -0.0222] | câu [-0.0558; -0.0254] | 486 cụm / 776 câu |
| rq3_vs_aiteamrr-maxp/all | -0.0073 | cụm [-0.0170; +0.0023] | câu [-0.0166; +0.0018] | 502 cụm / 809 câu |
| rq3_vs_aiteamrr-maxp/clean | -0.0080 | cụm [-0.0183; +0.0015] | câu [-0.0175; +0.0013] | 486 cụm / 776 câu |
| both_vs_aiteam+aiteamrr-512/all | +0.0008 | cụm [-0.0138; +0.0147] | câu [-0.0117; +0.0130] | 502 cụm / 809 câu |
| both_vs_aiteam+aiteamrr-512/clean | -0.0021 | cụm [-0.0160; +0.0114] | câu [-0.0142; +0.0101] | 486 cụm / 776 câu |
| ndcg/aiteam-norerank/clean | 0.8972 |
| ndcg/aiteam+aiteamrr-512/clean | 0.9258 |
| ndcg/aiteam+aiteamrr-maxp/clean | 0.9327 |
| ndcg/rq2-sS-norerank/clean | 0.8566 |
| ndcg/aiteam+rq3-sS-maxp/clean | 0.9247 |
| ndcg/rq2-sS+rq3-sS-maxp/clean | 0.9237 |
### alqac-multigold: 529 -> 510
| rq2_vs_aiteam/all | -0.0030 | cụm [-0.0155; +0.0110] | câu [-0.0134; +0.0074] | 304 cụm / 529 câu |
| rq2_vs_aiteam/clean | -0.0024 | cụm [-0.0149; +0.0115] | câu [-0.0131; +0.0082] | 291 cụm / 510 câu |
| rq3_vs_aiteamrr-maxp/all | +0.0023 | cụm [-0.0056; +0.0104] | câu [-0.0057; +0.0103] | 304 cụm / 529 câu |
| rq3_vs_aiteamrr-maxp/clean | +0.0024 | cụm [-0.0058; +0.0109] | câu [-0.0060; +0.0109] | 291 cụm / 510 câu |
| both_vs_aiteam+aiteamrr-512/all | +0.0107 | cụm [-0.0019; +0.0247] | câu [+0.0002; +0.0219] | 304 cụm / 529 câu |
| both_vs_aiteam+aiteamrr-512/clean | +0.0111 | cụm [-0.0019; +0.0258] | câu [+0.0002; +0.0228] | 291 cụm / 510 câu |
| ndcg/aiteam-norerank/clean | 0.9545 |
| ndcg/aiteam+aiteamrr-512/clean | 0.9659 |
| ndcg/aiteam+aiteamrr-maxp/clean | 0.9735 |
| ndcg/rq2-sS-norerank/clean | 0.9521 |
| ndcg/aiteam+rq3-sS-maxp/clean | 0.9759 |
| ndcg/rq2-sS+rq3-sS-maxp/clean | 0.9770 |

## ALQAC question overlap across years
{"2023&2024": 303, "2023&2025": 305, "2024&2025": 303, "all3": 303, "sizes": {"alqac2023": 305, "alqac2024": 402, "alqac2025": 809}}
