# Trung Lâm evaluation

Điểm vào duy nhất cho ba câu hỏi nghiên cứu (RQ) trên corpus Trung Lâm. Cây public chỉ chứa code runner, tài liệu, schema và dữ liệu giả lập (synthetic). Corpus thật, câu hỏi, đáp án tham chiếu, qrels, input/output Kaggle và checkpoint nằm trong package private bị Git ignore tại `shared/private-package/` — không stage, không push.

## Bản đồ thư mục

```text
artifacts/trunglam/
├── README.md                      # file này: trạng thái RQ + cách chạy
├── .gitignore                     # lock, private package, rq1/runs/, __pycache__
├── rq1/                           # RQ1 — retrieval (chi tiết: rq1/README.md)
│   ├── run_expanded.py            # runner chính cho Kaggle (6 phương pháp)   [pin bởi notebook]
│   ├── full_engine.py             # BM25 / TF-IDF / dense / RRF + metric     [pin bởi notebook]
│   ├── runner_diagnostics.py      # bọc subprocess, log stage an toàn        [pin bởi notebook]
│   ├── expanded_method_matrix.json# ma trận phương pháp đã khoá              [pin bởi notebook]
│   ├── requirements-kaggle.txt    # pin dependency khi chạy trên Kaggle
│   ├── pyproject.toml, uv.lock, .python-version   # môi trường local (Python 3.11.16)
│   ├── stage_kaggle_package.py    # dựng transfer package Kaggle từ package run01 private
│   ├── run.py, run_config.json    # runner run01 gốc (baseline 4 phương pháp) + smoke
└── shared/
    ├── AGENT_GUIDE.md             # quy tắc vận hành cho agent / người chạy
    ├── version_dataset.py         # cập nhật version dataset Kaggle có kiểm tra (mặc định dry-run)
    └── dataset-package/           # data card, schema, validator, ví dụ synthetic
```

Các file đánh dấu *[pin bởi notebook]* được notebook Kaggle tải từ commit `4762637eb48ffa96b4a3a95256df936ed42003cc`; không đổi tên hay sửa logic. `full_engine.py` import `src/core/retrieval/lexical.py` từ gốc repo.

## Trạng thái

| RQ | Trạng thái |
|---|---|
| RQ1 — retrieval | Xem [rq1/README.md](rq1/README.md). Lần chạy Kaggle gần nhất được ghi nhận dừng ở bước import dependency trước dev selection; chưa có metric/prediction. Test72 chỉ là diagnostic trên tập đã xem (seen-test). |
| RQ2 — sinh câu trả lời với gold context | **Chưa chạy** trên tập đánh giá đã review. So sánh dự kiến: base vs SFT của cùng một LLM, cùng câu hỏi, gold context, prompt, schema và decoding. Các pilot cũ (pre-SFT 16 câu; SFT Qwen/Gemma với 9 dòng train, 15 câu holdout nháp) dùng nhãn nháp, chỉ mang tính khám phá. |
| RQ3 — RAG end-to-end với TF-IDF top-5 đã đóng băng | **Chưa chạy.** Ranking TF-IDF top-5 của run01 đã được lưu trong package RQ1 private. Pilot RQ2/RQ3 cũ dùng ngữ cảnh BM25 top-5 và nhãn nháp, chỉ là lưu trữ lịch sử. |

Input, notebook, cấu hình và output của pilot RQ2/RQ3 chung được lưu một lần ở `shared/private-package/shared/kaggle/rq23-joint-pilot/` (RQ2 dùng điều kiện `rq2_gold_context`). Thư mục `rq2/`, `rq3/` giữ trạng thái và code cho từng RQ (README mỗi thư mục mô tả hiện trạng).

## Tái lập RQ1

Chạy từ gốc repo.

1. Smoke không cần dữ liệu (import engine thật rồi chạy trên dữ liệu giả lập; metric smoke không phải kết quả benchmark):

   ```bash
   uv run --project artifacts/trunglam/rq1 --locked python artifacts/trunglam/rq1/run_expanded.py --smoke
   python3.11 artifacts/trunglam/rq1/runner_diagnostics.py --smoke
   ```

2. Chạy đầy đủ (cần package private đã được cấp quyền; notebook Kaggle làm đúng các bước này với dataset private đã pin):

   ```bash
   uv run --project artifacts/trunglam/rq1 --locked python artifacts/trunglam/rq1/run_expanded.py \
     --dataset-root /path/to/rq1-transfer-package \
     --expected-dataset-ref <owner/slug> --expected-dataset-version <N> \
     --expected-manifest-sha256 <sha256> --output-root /path/to/runs
   ```

   Runner kiểm tra hash của package trước khi nạp model; package thiếu hoặc khác pin sẽ dừng trước retrieval. Chọn phương pháp chỉ dựa trên dev; test72 chỉ báo cáo diagnostic.

3. Tái lập baseline run01 gốc (4 phương pháp) từ package `rq1/` private: xem mục *Run01 baseline* trong [rq1/README.md](rq1/README.md).

## Package private và dataset Kaggle

- Bố cục package và validator: [shared/dataset-package/README.md](shared/dataset-package/README.md); mô tả dữ liệu: [DATA_CARD.md](shared/dataset-package/DATA_CARD.md).
- Quy tắc vận hành: [shared/AGENT_GUIDE.md](shared/AGENT_GUIDE.md).
- Cập nhật version dataset Kaggle: `python3 artifacts/trunglam/shared/version_dataset.py --self-test`, sau đó `--verify-only`. Kiểm tra thật cần `artifacts/trunglam/dataset.lock.json` (local, bị ignore), bản sao byte-for-byte của release đã pin và Kaggle CLI xác thực qua `KAGGLE_API_TOKEN`. Chỉ `--publish` mới ghi; mặc định là dry-run.

Trước khi chia sẻ package private, hãy validate manifest và xác nhận người nhận có quyền với corpus và artifact Kaggle.
