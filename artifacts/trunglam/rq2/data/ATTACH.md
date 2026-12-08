# Attach private data

> Hướng dẫn gắn gói cũ, giữ để tái lập. Không dùng file nhãn citation cho [benchmark RQ2 hiện tại](../README.md).

Attach the private Kaggle dataset `<owner>/<private-dataset-slug>` to an authorized notebook. Keep the attached files outside this repository. Supply the mounted dataset directory with `--data-dir`; it must contain the pinned `manifest.json`, `train.jsonl`, `train-typo-candidates.jsonl`, `validation.jsonl`, and `corpus.jsonl`. The runner verifies their SHA-256 hashes before use. Supply output paths in the writable runtime. Do not commit generated adapters, predictions, or private rows.
