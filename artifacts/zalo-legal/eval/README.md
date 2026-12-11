# Code chấm chung cho RQ2 và RQ3

Chấm một file xếp hạng bằng đúng các chỉ số của RQ1 (hàm chấm import thẳng từ [`../rq1/run.py`](../rq1/run.py)), nên số của RQ2/RQ3 so thẳng được với bảng RQ1.

## 1. Dữ liệu

```bash
# test 788 câu (chỉ mở một lần lúc cuối)
python artifacts/trunglam/rq1/tools/zalo.py /tmp/zalo-test
# dev 240 câu (chọn checkpoint, siêu tham số)
python artifacts/zalo-legal/split.py split.json
python artifacts/zalo-legal/eval/dev_data.py split.json /tmp/zalo-dev
# train 2.153 câu cùng định dạng, nếu cần
python artifacts/zalo-legal/eval/dev_data.py split.json /tmp/zalo-train --part train
```

## 2. File xếp hạng của mình

JSONL, mỗi câu hỏi một dòng, điều luật tốt nhất đứng đầu, ít nhất 100 ID (30 nếu chỉ đọc các chỉ số @5, @10, @30):

```json
{"query_id": "a525854a...", "ranked": ["47/2011/tt-bca+7", "..."]}
```

Có thể thêm `"scores": {"<id>": điểm}` cho top 5 nếu muốn tính hoà điểm như RQ1; không có thì coi như không hoà.

## 3. Chấm

```bash
python artifacts/zalo-legal/eval/score.py --dataset-root /tmp/zalo-dev --run my_run.jsonl \
    [--reference baseline_run.jsonl] [--out result.json]
```

Ra: full_evidence@5 (số câu và tỉ lệ), hit@1, recall@5, MRR@5/@10, nDCG@5/@10, recall@30/@100, CI 95% bootstrap (2.000 mẫu, seed 42, như RQ1). Có `--reference` thì thêm McNemar chính xác trên full_evidence@5.

Môi trường: như RQ1 (`uv run --project artifacts/trunglam/rq1 --locked --python 3.11 --with huggingface_hub python ...`), hoặc Kaggle có sẵn numpy, torch, sentence-transformers, huggingface_hub.
