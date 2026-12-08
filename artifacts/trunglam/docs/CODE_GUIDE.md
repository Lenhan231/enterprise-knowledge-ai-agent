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
| [rq2/sft-preflight/](../rq2/sft-preflight/README.md) | `rq23_sft_qwen.ipynb` là nguồn thực thi chung, `rq23_sft_gemma.ipynb` là bản sinh cho Gemma. `generate_model_notebooks.py` sinh hoặc so khớp bản Gemma. `config.json` ghi pin, cấu hình và điều kiện preflight. Notebook lấy hằng số từ cell cấu hình. |
| [shared/AGENT_GUIDE.md](../shared/AGENT_GUIDE.md), [version_dataset.py](../shared/version_dataset.py) | Giao thức vận hành và CLI xác minh gói, lock, phiên bản dataset private. |
| [shared/dataset-package/](../shared/dataset-package/README.md) | `DATA_CARD.md` và README mô tả gói. `schema/` định nghĩa manifest và dòng multi-evidence. `examples/` chứa ví dụ giả lập. `tools/validate_package.py` kiểm checksum, đường dẫn và dòng theo schema của validator. |
| `dataset.lock.json`, `shared/private-package/`, `rq1/runs/` | Lock dataset, dữ liệu/gói local và output benchmark riêng tư do Git bỏ qua. |

<a id="pipeline"></a>

## Pipeline RQ1

```mermaid
flowchart LR
    A["Gói v7 riêng tư<br/>corpus, câu hỏi, qrels, bộ bằng chứng"] --> B["Runner pin và preflight<br/>manifest, checksum, đối chiếu bộ dữ liệu"]
    B --> C["Corpus 619 chunk<br/>399 câu dùng chung"]
    C --> D["Bảy phương pháp<br/>mỗi phương pháp trả top-5"]
    D --> E["Metric, bootstrap, McNemar–Holm"]
    D --> F["Chẩn đoán rerank và drift CPU<br/>đối chiếu tham chiếu v5"]
    E --> G["Báo cáo và manifest output"]
    F --> G
```

`verify_package()` trong `package.py` và `load_and_validate_v3()` trong `data.py` kiểm package ref/version, manifest SHA-256, checksum từng file, provenance, 619 chunk duy nhất từ 119 trang, số lượng câu/qrels/bộ bằng chứng và xác nhận loại các câu hold. Runner đọc chunk có sẵn theo snapshot tách theo câu (tối đa 600 ký tự, overlap 0). Với mỗi câu, hợp các bộ bằng chứng phải bằng tập qrels dương và mọi chunk tham chiếu phải có trong corpus. `load_cpu_reference()` kiểm độ phủ của tham chiếu CPU trên nguồn v5 và tính lại cờ đủ bằng chứng để xác minh.

<a id="bay-phuong-phap"></a>

## Bảy phương pháp

Thứ tự trong `METHODS` và ma trận là thứ tự ưu tiên khi chọn. Mỗi cấu hình trả năm chunk gốc.

| Thứ tự và ID | Cấu hình thực thi |
|---|---|
| 1. `bm25` | `bm25_rank()` dùng `k1=1.2`, `b=0.75`, Unicode word token và `casefold()`. Câu hỏi qua `lexical_tsquery()` để bỏ stop words, bỏ từ lặp và sắp từ trước khi cộng điểm trên v7. IDF là `ln(1 + (N − df + 0.5)/(df + 0.5))`. |
| 2. `tfidf` | `tfidf_rank()` fit trên corpus. Word unigram/bigram, `(?u)\b\w+\b`, chữ thường, giữ dấu, `use_idf=True`, `smooth_idf=True`, `sublinear_tf=True` và chuẩn L2. Điểm là tích vô hướng với vector câu hỏi. |
| 3. `dense` | `encode_dense()` dùng `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` revision `e8f8c211226b894fcb81acc59f3b34ba3efd5f42`, tối đa 512 token, batch 8, embedding chuẩn hóa L2 và tích vô hướng. |
| 4. `hybrid_bm25_dense_rrf` | `rrf_rank()` hợp nhất BM25 và dense. |
| 5. `hybrid_bm25_tfidf_dense_rrf` | `three_way_rrf()` hợp nhất BM25, TF-IDF và dense. |
| 6. `tfidf_top20_mminilm_rerank_top5` | `rerank_tfidf_top20()` lấy 20 chunk đầu của danh sách TF-IDF, kể cả điểm 0 nếu cần, rồi xếp lại bằng CrossEncoder. |
| 7. `hybrid_bm25_dense_rrf30_mminilm_rerank_top5` | `rerank_hybrid_top30()` lấy 30 chunk đầu từ RRF BM25 + dense của phương pháp 4, rồi xếp lại bằng cùng CrossEncoder. |

RRF tính điểm bằng tổng `1 / (60 + rank)` qua các danh sách có chunk đó, rank bắt đầu từ 1 và mỗi nguồn có trọng số 1. BM25 và TF-IDF chỉ đóng góp chunk có điểm dương vào RRF. Dense đóng góp toàn bộ bảng xếp hạng. BM25, TF-IDF, dense và RRF sắp theo điểm giảm dần rồi theo chunk ID tăng dần khi bằng điểm.

Hai reranker dùng `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` revision `1427fd652930e4ba29e8149678df786c240d8825`, tối đa 512 token mỗi cặp truy vấn–chunk, batch 8. `rerank_candidates()` giữ thứ tự pool khi điểm CrossEncoder bằng nhau, nối lại phần ngoài pool để chẩn đoán thứ hạng, rồi runner lấy top-5 để chấm. Encoder được giải phóng sau khi xong dense ranking và trước khi nạp reranker.

<a id="metric"></a>

## Metric và chẩn đoán

`query_metrics()`, `shared_tie_metrics()` và `score_merged()` trong `scoring.py` tính điểm theo câu.

| Metric | Cách tính |
|---|---|
| `full_evidence@5` | 1 nếu ít nhất một bộ bằng chứng đủ là tập con của top-5. Các chunk trong cùng bộ là điều kiện AND, các bộ thay thế là OR. |
| `recall@5` | Số chunk thuộc qrels dương trong top-5 chia cho tổng số chunk có qrel dương của câu. |
| `mrr@5` | Nghịch đảo hạng của chunk có qrel dương đầu tiên trong top-5, hoặc 0 nếu không có. |
| `ndcg@5` | Tổng `1 / log2(rank + 1)` cho chunk có qrel dương trong top-5, chia cho tổng lý tưởng khi có tối đa năm chunk liên quan ở đầu. |
| `hit@k` | 1 nếu có ít nhất một chunk có qrel dương trong k kết quả đầu, với k từ 1 đến 5. |
| `evidence_complete@budget` | Cờ trong từng prediction cho biết có bộ đủ nằm trong top-b hay không, với b bằng kích thước bộ đủ nhỏ nhất. |

MRR và nDCG dùng hạng trung bình của các mục có điểm bằng nhau trong top-5. Các metric còn lại dùng top-k theo đúng thứ tự trả về. `summarize_merged()` lấy trung bình theo câu và tính CI percentile 95% (phân vị 2,5 và 97,5) từ 2.000 lần lấy mẫu lại có hoàn lại, NumPy seed 42. Các phương pháp dùng chung chỉ số mẫu trong từng nhóm. Phân tầng theo nguồn (346 v5, 53 v6r5) và kích thước bộ đủ nhỏ nhất (1, 2, 3, 5+ tương ứng 307, 76, 13, 3 câu).

`select_by_full_evidence()` chọn phương pháp có nhiều câu đạt `full_evidence@5` nhất trên cả 399 câu. Hạng bằng 1 cộng số phương pháp có nhiều câu đạt hơn. Các phương pháp đồng hạng được phân xử khi chọn bằng thứ tự cố định trong bảng phương pháp. `mcnemar_holm()` so sánh cờ đủ bằng chứng theo cặp trên cùng câu, dùng kiểm định nhị thức chính xác hai phía dựa vào hai ô bất đồng. Holm hiệu chỉnh 21 p-value riêng trong mỗi nhóm 399 câu và 53 câu. Đây là benchmark chẩn đoán trên tập đã biết.

`diagnose_merged()` đo độ phủ bộ đủ trong pool của từng reranker, rồi phân loại câu reranker thất bại khi ít nhất một trong BM25 và TF-IDF thành công. Thứ tự ưu tiên như sau.

1. `pool_miss` khi pool không có đủ chunk cho bất kỳ bộ bằng chứng đủ nào.
2. `gold_demoted_by_reranker` khi top-5 của tầng đầu có bộ đủ và top-5 sau rerank mất bộ đủ.
3. `short_chunk` khi mỗi bộ đủ có thể lấy từ pool còn thiếu ít nhất một chunk dưới 100 ký tự. Đây là dấu hiệu mô tả.
4. `other` cho trường hợp còn lại.

`compare_cpu_reference()` đối chiếu top-5 theo thứ tự, tập chunk trong top-5 và trạng thái đủ bằng chứng trên 346 câu v5 với tham chiếu đã ghim. `setup_inference()` hỗ trợ `--device cpu|cuda|auto`, ghi môi trường thực tế, đặt seed 42 cho Python, NumPy và PyTorch, giới hạn PyTorch tối đa bốn luồng, dùng FP32, tắt autocast và TF32, bật thuật toán deterministic ở mức cảnh báo. Đối chiếu hai lượt Kaggle CPU đã quan sát thấy thay đổi thứ tự và thành phần top-5, còn cờ đủ bằng chứng giữ nguyên trên phần v5 được đối chiếu.

## Output RQ1 v7

`write_merged_results()` ghi vào thư mục riêng theo `run_id`. Các file chi tiết chứa ID hoặc nhãn của benchmark và được lưu riêng tư.

| File | Nội dung |
|---|---|
| `metrics.json` | Trạng thái, `methods`, `selected_method`, `selection`, `primary_results`, `by_source_set`, `by_evidence_size`, `bootstrap`, `mcnemar`, `candidate_pool_full_evidence`, `reranker_failure_causes`, `cpu_drift`, `configuration`, `runtime` và `integrity`. Dòng bảng chính có số câu đạt, điểm trung bình, CI, hạng và latency mỗi câu. Latency tính thời gian các bước truy hồi/rerank, tách thời gian nạp model. |
| `predictions.jsonl` | Mỗi cặp câu–phương pháp có `run_id`, `method`, `query_id`, `source_set`, `evidence_size`, `top5_chunk_ids` theo thứ tự và `metrics` theo câu. |
| `diagnostics.jsonl` | ID truy vết, qrels, bộ bằng chứng, method và cờ đủ của tầng đầu, kích thước/độ phủ pool. `gold_chunks` chứa hạng tầng đầu, hạng cuối, điểm/hạng rerank và độ dài từng chunk. Có hạng tốt nhất của gold chunk nằm ngoài top-5, các lexical method đạt và `failure_cause`. |
| `drift_report.json` | `reference` là provenance tham chiếu CPU, `by_method` đếm thay đổi và `changes` ghi chi tiết top-5 cùng cờ đủ bằng chứng trước và sau. |
| `run_config.json` (output) | ID và profile lượt chạy, pin dataset/ma trận, snapshot, cấu hình bảy phương pháp, runtime, chunker, top-k, giao thức và luật chọn. File cùng tên trong source thuộc run01. |
| `run_manifest.json` | ID, trạng thái, thời gian, `integrity`, SHA-256 ma trận, phương pháp được chọn và `output_sha256`. |
| `run_started.json`, `warnings.json`, `report.md` | Trạng thái lúc khởi động, cảnh báo lexical khi thiếu kết quả điểm dương và bảng Markdown. |

Một dòng `predictions.jsonl` rút gọn với toàn bộ ID giả lập và một trường metric minh họa.

```json
{"run_id":"example-run","method":"bm25","query_id":"example-query","source_set":"v5","evidence_size":1,"top5_chunk_ids":["example-a","example-b","example-c","example-d","example-e"],"metrics":{"full_evidence@5":1.0}}
```

<a id="tai-lap"></a>

## Tái lập RQ1

### Local

Chạy [smoke local](../rq1/README.md#smoke-local) từ gốc repo bằng môi trường `uv` đã khóa. Smoke dùng dữ liệu giả lập và không nạp checkpoint model.

Các lệnh bên dưới dùng runner trong checkout hiện tại. Notebook Kaggle v25 chạy CPU với mã nguồn đã ghim. Đặt `TRUNGLAM_RQ1_DATASET_ROOT` tới mount v7 riêng tư và `TRUNGLAM_RQ1_DATASET_REF` bằng hằng `DATASET` trong notebook. Dùng `--preflight-only` để chỉ kiểm pin và cấu trúc. Bỏ cờ này để chạy một lượt CPU đầy đủ. Lượt đầy đủ cần quyền lấy hai revision model hoặc cache tương ứng.

```bash
uv run --project artifacts/trunglam/rq1 --locked python artifacts/trunglam/rq1/runner/run_expanded.py \
  --dataset-root "$TRUNGLAM_RQ1_DATASET_ROOT" --expected-dataset-ref "$TRUNGLAM_RQ1_DATASET_REF" \
  --expected-dataset-version 7 --expected-manifest-sha256 93f49f03f40a8f7f0609fb418f920fd1eb3d390e3cc8285ddc4f2575c4312c50 \
  --device cpu --output-root artifacts/trunglam/rq1/runs --preflight-only
```

Nếu cần dựng lại mount, dùng gói cha đã xác minh và chỉ định file overlay cùng dự đoán CPU v5 đã ghim.

```bash
python3.11 artifacts/trunglam/rq1/tools/stage_kaggle_package.py \
  --merge-v7-from "$COMBINED_MOUNT" --hold-overlay "$HOLD_OVERLAY" \
  --v5-cpu-predictions "$V5_CPU_PREDICTIONS" --destination "$TRUNGLAM_RQ1_DATASET_ROOT"
```

| Pin SHA-256 | Giá trị |
|---|---|
| Manifest v7 | `93f49f03f40a8f7f0609fb418f920fd1eb3d390e3cc8285ddc4f2575c4312c50` |
| Manifest v5 | `a5387bf32ceaac81bf30df89629c22a1c06d5b835049e125f3595ff52412f732` |
| Manifest multi-chunk v6r5 | `8a01e7e557193eff2cd2fd8fb69a50e3325bbf1e0497089c337f6db658c10d32` |
| Corpus | `4cd701051ea2c51d41aee9b5f4387ce7f98660f7c1e552ea0b9c3fde9f8aafa4` |
| Predictions CPU v5 gốc | `1d4d24f4385d070d13231cdc18c598e76af472e457995b7eb0bdf4f29b95426b` |

### Kaggle

Mount đúng dataset v7. Notebook tìm đúng một manifest theo SHA-256 dưới `/kaggle/input`, hoặc dùng `TRUNGLAM_RQ1_DATASET_ROOT`. Cell 3 xác minh commit và lấy `runner/run_expanded.py`, các module trong `runner/`, ma trận và helper lexical. Môi trường stock được ghi phiên bản, rồi `guarded()` chạy preflight và `--probe-only` để thử model bằng input giả lập. `run_benchmark()` thực thi đúng một benchmark khi `RUN_BENCHMARK=True`. `verify_metrics()` kiểm runtime, kích thước dataset, SHA-256 output và độ phủ đối chiếu CPU trước khi hiển thị bảng.

Bản notebook Kaggle v25 trong repo ghim commit `af05ee5a7772fdb0db77dc62395b0b9e314e6b36`, dùng `DEVICE="cpu"` và kiểm CPU FP32 trong `verify_metrics()`. Chạy trên Kaggle với Accelerator tắt.

<a id="notebook-sft"></a>

## Notebook SFT cho RQ2 và RQ3 (pipeline cũ)

**RQ2 hiện tại không dùng chỉ số citation ở phần dưới.** Xem [quy trình trả lời và chấm nội dung hiện tại](../rq2/RUNBOOK.md). Bảng dưới mô tả notebook lịch sử để tái lập, không đặt phạm vi cho RQ2 mới.

Hai notebook dùng cùng cell chạy. `generate_model_notebooks.py --check` kiểm tra bản Gemma sinh từ Qwen bằng cách thay tiêu đề và bốn hằng số model. Có thể chạy lệnh bằng Python từ thư mục `rq2/sft-preflight/` mà không cần mount dữ liệu.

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
