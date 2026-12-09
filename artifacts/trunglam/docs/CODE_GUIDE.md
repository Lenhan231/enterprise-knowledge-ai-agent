# Hướng dẫn đọc code Trung Lâm

- [Bản đồ thư mục](#ban-do)
- [Pipeline và bảy phương pháp RQ1](#pipeline)
- [Metric, chẩn đoán và output RQ1](#metric)
- [Tái lập và pin RQ1](#tai-lap)
- [Notebook SFT cho RQ2 và RQ3](#notebook-sft)
- [Thuật ngữ](#thuat-ngu)

<a id="ban-do"></a>

## Bản đồ thư mục

| Đường dẫn | Vai trò |
|---|---|
| [README.md](../README.md), `.gitignore` | Điểm vào RQ1–RQ3 và quy tắc bỏ qua gói riêng tư, lock local, output RQ1 và cache Python. |
| [rq1/README.md](../rq1/README.md), [run_expanded.py](../rq1/runner/run_expanded.py), [config.py](../rq1/runner/config.py) | Giao thức, CLI, điều phối benchmark và cấu hình đã ghim. `main()` chọn preflight, smoke, probe hoặc benchmark. |
| [package.py](../rq1/runner/package.py), [data.py](../rq1/runner/data.py) | Kiểm pin và provenance, nạp corpus, qrels, bộ bằng chứng và tham chiếu CPU. |
| [retrieval.py](../rq1/runner/retrieval.py), [lexical.py](../../../src/core/retrieval/lexical.py) | BM25, TF-IDF, dense, RRF, rerank và probe model. `lexical_tsquery()` chuẩn hóa từ khóa truy vấn BM25. |
| [scoring.py](../rq1/runner/scoring.py) | Metric theo câu, phân tầng, bootstrap, McNemar–Holm và chọn phương pháp. |
| [report.py](../rq1/runner/report.py) | Chẩn đoán rerank, drift CPU và ghi artifact. `write_merged_results()` xuất báo cáo v7. |
| [smoke_checks.py](../rq1/runner/smoke_checks.py) | Kiểm tra bảy phương pháp và báo cáo với dữ liệu giả lập. |
| [runner_diagnostics.py](../rq1/runner/runner_diagnostics.py) | `run_captured()` chạy subprocess, lọc sự kiện và traceback để chẩn đoán theo bước. |
| [expanded_method_matrix.json](../rq1/runner/expanded_method_matrix.json) | Thứ tự bảy phương pháp, tham số, revision model, pin snapshot và mô tả giao thức dev/test cũ. Runner v7 áp dụng quy tắc chọn riêng bên dưới. |
| [stage_kaggle_package.py](../rq1/tools/stage_kaggle_package.py) | `build()` dựng gói chuyển từ run01. `build_merged()` dựng mount v7 từ v5 + v6r5, overlay loại trừ và predictions CPU v5. |
| [run.py](../rq1/smoke/run.py), [legacy_run01.py](../rq1/smoke/legacy_run01.py), [run_config.json](../rq1/smoke/run_config.json) | Chế độ `--mode full` tái lập run01 bốn phương pháp và giữ cấu hình, pin đầu vào gốc. Test72 thuộc tập chẩn đoán đã thấy. |
| [Notebook RQ1](../rq1/notebook/trunglam-rq1-expanded-eval-20261205.ipynb) | Tải runner đã ghim, kiểm dữ liệu, probe model, chạy một benchmark, kiểm và trình bày output. |
| `rq1/.python-version`, `pyproject.toml`, `uv.lock`, `requirements-kaggle.txt` | Pin môi trường local Python 3.11.16, dependency lock và danh sách dependency cho các lượt Kaggle cũ. |
| [rq2/README.md](../rq2/README.md), [rq3/README.md](../rq3/README.md) | Hai giao thức sinh câu trả lời với gold context và ngữ cảnh truy hồi đã đóng băng. |
| [shared/AGENT_GUIDE.md](../shared/AGENT_GUIDE.md), [version_dataset.py](../shared/version_dataset.py) | Giao thức vận hành và CLI xác minh gói, lock, phiên bản dataset private. |
| [shared/dataset-package/](../shared/dataset-package/README.md) | `DATA_CARD.md` và README mô tả gói. `schema/` định nghĩa manifest và dòng multi-evidence. `examples/` chứa ví dụ giả lập. `tools/validate_package.py` kiểm checksum, đường dẫn và dòng theo schema của validator. |
| `dataset.lock.json`, `shared/private-package/`, `rq1/runs/` | Lock dataset, dữ liệu/gói local và output benchmark riêng tư do Git bỏ qua. |

<a id="pipeline"></a>

## Tài liệu RQ1

- [Giao thức dữ liệu](../rq1/DATA_METHOD.md)
- [Phương pháp và metric](../rq1/METHODS_AND_METRICS.md)
- [Tái lập và các pin](../rq1/REPRODUCE.md)
- [Kết quả và giới hạn](../rq1/RESULTS_AND_LIMITS.md)
- [Notebook Kaggle](../rq1/notebook/trunglam-rq1-expanded-eval-20261205.ipynb)

<a id="notebook-sft"></a>

## Notebook SFT cho RQ2 và RQ3 (pipeline cũ)

**RQ2 hiện tại không dùng chỉ số citation ở phần dưới.** Xem [quy trình trả lời và chấm nội dung hiện tại](../rq2/RUNBOOK.md). Bảng dưới mô tả notebook lịch sử để tái lập, không đặt phạm vi cho RQ2 mới.

Hai notebook dùng cùng cell chạy. `generate_model_notebooks.py --check` kiểm tra bản Gemma sinh từ Qwen bằng cách thay tiêu đề và bốn hằng số model. Hai notebook đã được dọn khỏi nhánh hiện tại; nếu cần tái lập, mở [bản preflight đã lưu trong lịch sử Git](https://github.com/Lenhan231/enterprise-knowledge-ai-agent/blob/de8812a91a26b4190d88db50e8ddf1ee4956cc91/artifacts/trunglam/rq2/sft-preflight/README.md).

| Cell theo thứ tự chạy | Luồng thực thi |
|---|---|
| 1. Thiết lập (cell code 3) | `MODEL_KEY` chọn Qwen3.5-4B FP16 hoặc Gemma-4-E4B-it NF4 double quant, compute FP16. Kèm repo và revision cố định. Mặc định `RUN_ON_KAGGLE=False`, `RUN_MODE="probe"`, `TRAIN_WITH_TYPOS=True`, `RQ3_CONTEXT_PIN=None`. Seed 42, 3 epoch ở full, learning rate `5e-5`, LoRA `r=8`, `alpha=16`, `dropout=0.05`. |
| 2. Input đã ghim (cell code 5) | `resolve_inputs()` tìm gói và corpus theo SHA-256 dưới `/kaggle/input`. Có thể chỉ định `SFT_INPUT_ROOT` và `SFT_CORPUS_PATH`. `load_approved_package()` kiểm hợp đồng manifest/counts/hashes và corpus 619 chunk duy nhất. `validate_package_rows()` xác minh biến thể lỗi gõ có bản gốc trong train, cùng target/evidence, và train/validation tách biệt theo ID mẫu, ID câu nguồn, nhóm sự kiện, thành phần leakage, trang và chunk. `evaluation_cases()` giữ nguyên prompt gold context của 42 mẫu RQ2 và chỉ thay khối ngữ cảnh cho RQ3 khi đủ pin. Test split được giữ đóng băng, loader không đọc. |
| 3. Token hóa và train (cell code 7) | `install_dependencies()` dùng dependency pin trong cell 3. `training_sequence()` kiểm prefix chat-template khớp input đầy đủ, gán label `-100` cho token prefix, giữ token target và token kết thúc của template. `prepare_batches()` dừng trước khi nạp weights nếu train vượt 2.048 token hay prompt vượt 1.888 token. `attach_fresh_adapter()` gắn LoRA vào projection q/k/v/o và kiểm đường dẫn các layer Gemma. `train_fresh()` dùng AdamW, weight decay 0.01, batch 1, một bước mỗi mẫu, gradient clip 1.0 và dừng khi loss không hữu hạn. Gemma dừng nếu thiếu lớp quantized. |
| 4. Sinh và chấm (cell code 9) | `evaluate_stage()` sinh greedy tối đa 160 token trên đúng cùng prompt trước/sau SFT. `json_output()` bóc JSON và giữ văn bản khi parse lỗi, khi đó citations rỗng. `citation_scores()` tính giao của citation dự đoán, chunk đã cấp và tập bằng chứng. `score_predictions()` tính BERTScore F1 (XLM-R large pin trong cell 3, 24 layer), corpus BLEU (`13a`, exponential smoothing), citation precision/recall và thời gian sinh theo stage/RQ. RQ3 có thêm retrieval recall@5. |
| 5. Điều phối và file (cell code 11) | `run_experiment()` từ chối mode lạ, thư mục output đã tồn tại hoặc thiếu CUDA. Probe kiểm độ dài mọi mẫu rồi dùng hai mẫu train dài nhất với một bước/mẫu và hai prompt RQ2 dài nhất trước/sau. Probe ghi mốc 1.200 giây trong `probe-report.json`, bỏ qua chấm tổng hợp và sinh RQ3. Full train 3 epoch và đánh giá toàn bộ validation. Lưu `pre_predictions.jsonl`, `post_predictions.jsonl` và `adapter/` trước bước tính `metrics.json` ở full. `run-metadata.json` ghi trạng thái, lỗi theo bước, SHA-256 code thực thi, pin, số mẫu, độ dài và GPU peak. |
| 6. Bật thực thi (cell code 13) | Sau khi mount dữ liệu private trong runtime có CUDA, bật `RUN_ON_KAGGLE` trong bản chạy và chạy các cell theo thứ tự. `executed_code_sha256()` lấy lịch sử input từ marker cell 3. Thiếu marker hoặc thư mục Kaggle thì dừng. Output nằm ở `/kaggle/working/rq23-sft-results/<model>/<mode>/`. |

`frozen_rq3()` kiểm SHA-256 file trong `RQ3_CONTEXT_PIN` và tìm đúng một dòng cho mỗi query nguồn của 42 mẫu validation. Loader yêu cầu `split="dev"`, `method="hybrid_bm25_dense_rrf30_mminilm_rerank_top5"` và `top5` là danh sách năm object chứa `chunk_id` khác nhau thuộc corpus. Gói ngữ cảnh riêng tư cần chuyển `top5_chunk_ids` trong prediction RQ1 sang định dạng này, giữ nguyên thứ tự. Tập ngữ cảnh RQ3 đang chờ và mặc định có trạng thái `pin_unset`.

| Pin SFT | Giá trị |
|---|---|
| Manifest v2 | `04ccf2dffc2e904432291e783d8b28cf777365832866c064619e05f1acbc9945` |
| `train-originals.jsonl` (194) | `2108dd3043f1fc95a6305eff056ea6065a8abe854ea4518b19c1132107f7f6e2` |
| `train-typo-candidates.jsonl` (155, train-only) | `f8375be44b3cf88b8beb41d7a53b9242512d65f0ca31611d80de011789be3e38` |
| `validation.jsonl` (42) | `0aaf23dcaee661bea122ac0250a0ac8da3c130edeafee6285127e04e77f2dcaf` |
| Corpus | Cùng SHA-256 với corpus RQ1 v7. |
| Qwen / Gemma model revision | `851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a` / `4ecc2ba63bcac23ba4a767fc87025b1450f84c9c` |

Dữ liệu huấn luyện, corpus thật, câu hỏi, đáp án, nhãn, dự đoán và output thực nghiệm được lưu riêng tư.

<a id="thuat-ngu"></a>

## Thuật ngữ

| Từ | Nghĩa |
|---|---|
| Chunk | Đoạn văn bản nguồn có ID ổn định trong corpus. |
| Evidence bundle | Một tập chunk đủ để trả lời câu hỏi. Một câu có thể có nhiều bộ đủ thay thế nhau. |
| Qrels | Nhãn liên quan giữa câu hỏi và chunk. Trong v7, qrels dương của một câu là hợp các chunk trong các bộ đủ. |
| Full evidence | Top-k chứa trọn ít nhất một bộ bằng chứng đủ. |
| Pool | Danh sách ứng viên từ tầng truy hồi đầu vào của reranker. |
