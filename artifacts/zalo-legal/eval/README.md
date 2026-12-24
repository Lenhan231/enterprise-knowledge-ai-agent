# Code chấm chung cho RQ2, RQ3 và RQ4

Chấm một file xếp hạng bằng đúng các chỉ số của RQ1 (hàm chấm import thẳng từ [`../rq1/run.py`](../rq1/run.py)), nên số trên Zalo của RQ2, RQ3 và RQ4 so thẳng được với bảng RQ1. RQ5 có code chấm riêng ([`../rq5/score.py`](../rq5/score.py)) vì chấm theo trích đoạn bằng chứng.

## 1. Dữ liệu

```bash
# test 788 câu (khoá cấu hình trước lượt đánh giá chính; phân tích sau đó ghi riêng)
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

Lưu ý khi đọc số (ghi 16/12, code RQ1 đóng băng nên không sửa):

- Khi có `scores` và có hoà điểm trong top 5, `mrr@5`, `ndcg@5`, `recall@5`, `full_evidence@5` chia đều hạng giữa các điều hoà (`shared_tie_metrics` của RQ1). `hit@1`, `mrr@10`, `ndcg@10`, `recall@30/@100` lại đọc đúng thứ tự trong `ranked` (hoà được phá theo thứ tự có sẵn trong file). Vì vậy `mrr@5` có thể lớn hơn `mrr@10` một chút: gặp ở 20/51 cấu hình trong `rq1/results/v2-dev-selection/metrics.json` và 13/51 trong `rq1/results/v2-test/metrics.json` (ví dụ `aiteam` dev 0,7517 so với 0,7468). nDCG@10, chỉ số chính, không bị ảnh hưởng bởi cách chia hạng này.
- `--collapse-duplicates` gộp các điều trùng chữ ngay trên danh sách đã cắt (thường 30 hoặc 100 ID). Danh sách sau khi gộp ngắn đi k mục, nên `recall@30` sau gộp thật ra là recall trên 30 − k vị trí đầu. nDCG@10 và các chỉ số @5 không bị ảnh hưởng nếu danh sách còn ít nhất 10 mục.

## 3. Chấm

```bash
python artifacts/zalo-legal/eval/score.py --dataset-root /tmp/zalo-dev --run my_run.jsonl \
    [--reference baseline_run.jsonl] [--out result.json]
```

Ra: full_evidence@5 (số câu và tỉ lệ), hit@1, recall@5, MRR@5/@10, nDCG@5/@10, recall@30/@100, CI 95% bootstrap (2.000 mẫu, seed 42, như RQ1). Có `--reference` thì thêm phần so với file đó: McNemar chính xác trên full_evidence@5 và hit@1; hiệu nDCG@10 kèm CI 95%, CI 90% (bootstrap ghép cặp) và p hoán vị đổi dấu (10.000 lần).

Mục `pytrec_eval` trong kết quả tính lại các chỉ số chuẩn bằng [pytrec_eval](https://github.com/terrierteam/pytrec_eval) (thư viện BEIR và MTEB dùng): nDCG@10 (chỉ số chính của VN-MTEB), MAP@10, Recall@10, P@10, MRR@10, Acc@1/3/5/10 (`success_k`). Dùng để đặt cạnh số công bố và để kiểm code của mình: trên dữ liệu thử, nDCG@10, MRR@10 và Acc@1 của hai cách khớp nhau đến 6 chữ số.

Môi trường: như RQ1 (`uv run --project artifacts/trunglam/rq1 --locked --python 3.11 --with huggingface_hub --with pytrec-eval-terrier python ...`), hoặc Kaggle có sẵn numpy, torch, sentence-transformers, huggingface_hub, thêm `pip install pytrec-eval-terrier`.
