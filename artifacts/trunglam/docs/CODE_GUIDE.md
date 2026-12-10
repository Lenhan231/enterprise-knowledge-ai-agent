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
| [README.md](../README.md), `.gitignore` | Điểm vào RQ1–RQ3 và quy tắc bỏ qua gói local, lock local, output RQ1 và cache Python. |
| [rq1/README.md](../rq1/README.md), [run.py](../rq1/run.py) | Giao thức và điểm vào điều phối benchmark. Sơ đồ thư mục và tham số nằm trong README RQ1. |
| [config.py](../rq1/config.py) | Toàn bộ tham số và danh sách bảy phương pháp. |
| [tools/](../rq1/tools/) | `data.py` nạp và kiểm bốn file dữ liệu; `zalo.py` chuyển bộ Zalo sang cùng định dạng; `runtime.py` đặt thiết bị và seed. |
| [methods/](../rq1/methods/), [lexical.py](../../../src/core/retrieval/lexical.py) | BM25 và TF-IDF (`lexical.py`), dense, RRF (`fusion.py`), rerank. `lexical_tsquery()` chuẩn hóa từ khóa truy vấn BM25. |
| [evaluation/](../rq1/evaluation/) | Metric theo câu, bootstrap, McNemar–Holm (`metrics.py`), chẩn đoán rerank (`diagnose.py`) và ghi kết quả (`report.py`). |
| [Notebook RQ1](../rq1/notebook/trunglam-rq1-expanded-eval-20261205.ipynb) | Tải code tại commit đã ghim, tìm dữ liệu theo SHA-256, chạy benchmark và hiện bảng. |
| `rq1/.python-version`, `pyproject.toml`, `uv.lock` | Pin môi trường chạy local. |
| [rq2/README.md](../rq2/README.md), [DATA_METHOD.md](../rq2/DATA_METHOD.md) | Giao thức RQ2 và mô tả dữ liệu: cách tạo, chống rò rỉ, duyệt, giới hạn. |
| [rq2/config.py](../rq2/config.py), [run.py](../rq2/run.py) | Toàn bộ tham số, prompt và checksum dữ liệu RQ2; điểm vào `train`, `generate`, `score`. |
| [rq2/tools/](../rq2/tools/), [methods/](../rq2/methods/), [evaluation/](../rq2/evaluation/) | `tools/data.py` dựng và nạp dữ liệu; `methods/` huấn luyện LoRA và sinh câu trả lời; `evaluation/` điểm citation cho production và kiểm định judge. Cùng bố cục với RQ1. |
| [rq3/README.md](../rq3/README.md) | RQ3: kết quả, code dựng dữ liệu (`rq3/run.py`, `rq3/tools/`), notebook và lệnh tái lập. |
| [shared/AGENT_GUIDE.md](../shared/AGENT_GUIDE.md) | Quy tắc chung khi làm việc trên ba câu hỏi nghiên cứu. |
| `shared/private-package/`, `rq1/runs/` | Dữ liệu local và output benchmark do Git bỏ qua. |

<a id="pipeline"></a>

## Pipeline RQ1

```mermaid
flowchart LR
    A["Dataset Kaggle: 4 file<br/>corpus, câu hỏi, qrels, bộ bằng chứng"] --> B["Kiểm dữ liệu<br/>SHA-256 trong notebook, đối chiếu ID trong `tools/data.py`"]
    B --> C["Corpus 619 chunk<br/>399 câu dùng chung"]
    C --> D["Bảy phương pháp<br/>mỗi phương pháp trả top-5"]
    D --> E["Metric, bootstrap, McNemar–Holm"]
    D --> F["Chẩn đoán rerank"]
    E --> G["Báo cáo và manifest output"]
    F --> G
```

`load()` trong `tools/data.py` kiểm ID không trùng, qrels trỏ tới chunk có thật, hợp các bộ bằng chứng của mỗi câu bằng đúng tập qrels và `evidence_size` bằng bộ nhỏ nhất. Runner đọc chunk có sẵn (tách theo câu, tối đa 600 ký tự, overlap 0).

<a id="bay-phuong-phap"></a>

## Bảy phương pháp

Thứ tự trong `METHODS` (`config.py`) là thứ tự ưu tiên khi chọn. Mỗi cấu hình trả năm chunk gốc.

| Thứ tự và ID | Cấu hình thực thi |
|---|---|
| 1. `bm25` | `bm25_rank()` dùng `k1=1.2`, `b=0.75`, Unicode word token và `casefold()`. Câu hỏi qua `lexical_tsquery()` để bỏ stop words, bỏ từ lặp và sắp từ trước khi cộng điểm. IDF là `ln(1 + (N − df + 0.5)/(df + 0.5))`. |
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

`query_metrics()`, `shared_tie_metrics()` và `score_merged()` trong `evaluation/metrics.py` tính điểm theo câu.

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

`setup_inference()` hỗ trợ `--device cpu|cuda|auto`, ghi môi trường thực tế, đặt seed 42 cho Python, NumPy và PyTorch, giới hạn PyTorch tối đa bốn luồng, dùng FP32, tắt autocast và TF32, bật thuật toán deterministic ở mức cảnh báo.

## Output RQ1

Mỗi lượt ghi vào một thư mục theo `run_id`.

| File | Nội dung |
|---|---|
| `metrics.json` | Bảng chính, phân tầng theo nguồn và số chunk, bootstrap, McNemar, lý do rerank trượt, cấu hình, runtime, SHA-256 dữ liệu. |
| `predictions.jsonl` | Top-5 và metric của từng cặp câu–phương pháp. |
| `diagnostics.jsonl` | Hạng và điểm của từng chunk đúng. |
| `run_config.json`, `run_manifest.json`, `warnings.json` | Cấu hình lượt chạy, SHA-256 output, cảnh báo lexical. |

Một dòng `predictions.jsonl` rút gọn với ID giả lập.

```json
{"run_id":"example-run","method":"bm25","query_id":"example-query","source_set":"v5","evidence_size":1,"top5_chunk_ids":["example-a","example-b","example-c","example-d","example-e"],"metrics":{"full_evidence@5":1.0}}
```

<a id="tai-lap"></a>

## Tái lập RQ1

**Kaggle:** mở notebook trong `rq1/notebook/`, gắn dataset `ltrngnhn/trunglam-rq1-eval-20261205`, tắt Accelerator, bật Internet, chạy hết.

**Local:** tải bốn file dữ liệu vào một thư mục rồi chạy từ gốc repo. Thêm `--check-only` để chỉ kiểm dữ liệu.

```bash
uv run --project artifacts/trunglam/rq1 --locked python artifacts/trunglam/rq1/run.py \
  --dataset-root path/to/data --device cpu --output-root artifacts/trunglam/rq1/runs
```

<a id="notebook-sft"></a>

## Notebook SFT cho RQ2 và RQ3 (pipeline cũ)

> **Pipeline cũ, không dùng cho kết quả cuối.** Phần dưới tả notebook SFT đời đầu (biến `RQ3_CONTEXT_PIN`, 42 mẫu validation). Kết quả RQ2 dùng code trong [rq2/](../rq2/README.md); RQ3 dùng code và notebook trong [rq3/](../rq3/README.md).

**RQ2 hiện tại không dùng chỉ số citation ở phần dưới.** Xem [quy trình trả lời và chấm nội dung hiện tại](../rq2/README.md#quy-trình). Bảng dưới mô tả notebook lịch sử để tái lập, không đặt phạm vi cho RQ2 mới.

Hai notebook dùng cùng cell chạy. `generate_model_notebooks.py --check` kiểm tra bản Gemma sinh từ Qwen bằng cách thay tiêu đề và bốn hằng số model. Hai notebook đã được dọn khỏi nhánh hiện tại; nếu cần tái lập, mở [bản preflight đã lưu trong lịch sử Git](https://github.com/Lenhan231/enterprise-knowledge-ai-agent/blob/de8812a91a26b4190d88db50e8ddf1ee4956cc91/artifacts/trunglam/rq2/sft-preflight/README.md).

| Cell theo thứ tự chạy | Luồng thực thi |
|---|---|
| 1. Thiết lập (cell code 3) | `MODEL_KEY` chọn Qwen3.5-4B FP16 hoặc Gemma-4-E4B-it NF4 double quant, compute FP16. Kèm repo và revision cố định. Mặc định `RUN_ON_KAGGLE=False`, `RUN_MODE="probe"`, `TRAIN_WITH_TYPOS=True`, `RQ3_CONTEXT_PIN=None`. Seed 42, 3 epoch ở full, learning rate `5e-5`, LoRA `r=8`, `alpha=16`, `dropout=0.05`. |
| 2. Input đã ghim (cell code 5) | `resolve_inputs()` tìm gói và corpus theo SHA-256 dưới `/kaggle/input`. Có thể chỉ định `SFT_INPUT_ROOT` và `SFT_CORPUS_PATH`. `load_approved_package()` kiểm hợp đồng manifest/counts/hashes và corpus 619 chunk duy nhất. `validate_package_rows()` xác minh biến thể lỗi gõ có bản gốc trong train, cùng target/evidence, và train/validation tách biệt theo ID mẫu, ID câu nguồn, nhóm sự kiện, thành phần leakage, trang và chunk. `evaluation_cases()` giữ nguyên prompt gold context của 42 mẫu RQ2 và chỉ thay khối ngữ cảnh cho RQ3 khi đủ pin. Test split được giữ đóng băng, loader không đọc. |
| 3. Token hóa và train (cell code 7) | `install_dependencies()` dùng dependency pin trong cell 3. `training_sequence()` kiểm prefix chat-template khớp input đầy đủ, gán label `-100` cho token prefix, giữ token target và token kết thúc của template. `prepare_batches()` dừng trước khi nạp weights nếu train vượt 2.048 token hay prompt vượt 1.888 token. `attach_fresh_adapter()` gắn LoRA vào projection q/k/v/o và kiểm đường dẫn các layer Gemma. `train_fresh()` dùng AdamW, weight decay 0.01, batch 1, một bước mỗi mẫu, gradient clip 1.0 và dừng khi loss không hữu hạn. Gemma dừng nếu thiếu lớp quantized. |
| 4. Sinh và chấm (cell code 9) | `evaluate_stage()` sinh greedy tối đa 160 token trên đúng cùng prompt trước/sau SFT. `json_output()` bóc JSON và giữ văn bản khi parse lỗi, khi đó citations rỗng. `citation_scores()` tính giao của citation dự đoán, chunk đã cấp và tập bằng chứng. `score_predictions()` tính BERTScore F1 (XLM-R large pin trong cell 3, 24 layer), corpus BLEU (`13a`, exponential smoothing), citation precision/recall và thời gian sinh theo stage/RQ. RQ3 có thêm retrieval recall@5. |
| 5. Điều phối và file (cell code 11) | `run_experiment()` từ chối mode lạ, thư mục output đã tồn tại hoặc thiếu CUDA. Probe kiểm độ dài mọi mẫu rồi dùng hai mẫu train dài nhất với một bước/mẫu và hai prompt RQ2 dài nhất trước/sau. Probe ghi mốc 1.200 giây trong `probe-report.json`, bỏ qua chấm tổng hợp và sinh RQ3. Full train 3 epoch và đánh giá toàn bộ validation. Lưu `pre_predictions.jsonl`, `post_predictions.jsonl` và `adapter/` trước bước tính `metrics.json` ở full. `run-metadata.json` ghi trạng thái, lỗi theo bước, SHA-256 code thực thi, pin, số mẫu, độ dài và GPU peak. |
| 6. Bật thực thi (cell code 13) | Sau khi mount dữ liệu private trong runtime có CUDA, bật `RUN_ON_KAGGLE` trong bản chạy và chạy các cell theo thứ tự. `executed_code_sha256()` lấy lịch sử input từ marker cell 3. Thiếu marker hoặc thư mục Kaggle thì dừng. Output nằm ở `/kaggle/working/rq23-sft-results/<model>/<mode>/`. |

`frozen_rq3()` kiểm SHA-256 file trong `RQ3_CONTEXT_PIN` và tìm đúng một dòng cho mỗi query nguồn của 42 mẫu validation. Loader yêu cầu `split="dev"`, `method="hybrid_bm25_dense_rrf30_mminilm_rerank_top5"` và `top5` là danh sách năm object chứa `chunk_id` khác nhau thuộc corpus. Gói ngữ cảnh riêng tư cần chuyển `top5_chunk_ids` trong prediction RQ1 sang định dạng này, giữ nguyên thứ tự. Trong pipeline cũ này, ngữ cảnh RQ3 chưa từng được ghim (trạng thái `pin_unset`). Ngữ cảnh RQ3 đã dùng thật được dựng bằng `rq3/run.py context`, xem [rq3/README.md](../rq3/README.md).

| Pin SFT | Giá trị |
|---|---|
| Manifest v2 | `04ccf2dffc2e904432291e783d8b28cf777365832866c064619e05f1acbc9945` |
| `train-originals.jsonl` (194) | `2108dd3043f1fc95a6305eff056ea6065a8abe854ea4518b19c1132107f7f6e2` |
| `train-typo-candidates.jsonl` (155, train-only) | `f8375be44b3cf88b8beb41d7a53b9242512d65f0ca31611d80de011789be3e38` |
| `validation.jsonl` (42) | `0aaf23dcaee661bea122ac0250a0ac8da3c130edeafee6285127e04e77f2dcaf` |
| Corpus | Cùng SHA-256 với corpus RQ1. |
| Qwen / Gemma model revision | `851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a` / `4ecc2ba63bcac23ba4a767fc87025b1450f84c9c` |

Dữ liệu huấn luyện, corpus thật, câu hỏi, đáp án, nhãn, dự đoán và output thực nghiệm được lưu riêng tư.

<a id="thuat-ngu"></a>

## Thuật ngữ

| Từ | Nghĩa |
|---|---|
| Chunk | Đoạn văn bản nguồn có ID ổn định trong corpus. |
| Evidence bundle | Một tập chunk đủ để trả lời câu hỏi. Một câu có thể có nhiều bộ đủ thay thế nhau. |
| Qrels | Nhãn liên quan giữa câu hỏi và chunk. Trong RQ1, qrels dương của một câu là hợp các chunk trong các bộ đủ. |
| Full evidence | Top-k chứa trọn ít nhất một bộ bằng chứng đủ. |
| Pool | Danh sách ứng viên từ tầng truy hồi đầu vào của reranker. |
