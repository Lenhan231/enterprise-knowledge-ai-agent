# RQ2 JSONL schema

> Đây là schema của runner cũ có citation. Xem [phạm vi RQ2 hiện tại](../README.md) trước khi dùng.

Each file has one JSON object per line. Text uses UTF-8.

## Gold

- `sample_id` or `id`: string, unique sample ID. The attached package uses `sample_id`.
- `split`: string, `train` or `validation`.
- `question`: string. The attached package provides its rendered `user` message.
- `context`: string. The attached package includes context in `user`.
- `answer`: string. The attached package uses `target`.
- `gold_evidence_ids` or `evidence_ids`: array of strings. The attached package uses `gold_evidence_ids`.
- `answerable`: boolean.

The scorer reads either the attached package's native field names or the alternate names directly.

## Predictions

- `id`: string, matching gold `id`.
- `model`: string, `base` or `finetuned`.
- `answer`: string, visible generated answer.
- `cited_ids`: array of strings, mapped from source markers to supplied chunk IDs.
- `refused`: boolean, true only for the exact pinned insufficient-evidence answer.

## Content judge

- `id`: string, matching gold `id`.
- `model`: string.
- `criterion`: string.
- `score`: number.

The judge file is an external input. This package only aggregates its numeric scores.
