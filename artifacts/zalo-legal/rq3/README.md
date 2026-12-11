# RQ3: fine-tune reranker trên Zalo Legal

**Câu hỏi.** Fine-tune cross-encoder reranker trên tập train Zalo có hơn reranker công khai không, khi cả hai xếp lại cùng top-30 của hybrid (BM25 + dense, RRF k=60) mà baseline RQ1 dùng? Phần "gộp với RQ2" làm sau, khi có embedding của RQ2.

Quy ước chung (train chỉ trên train, chọn chỉ trên dev, test một lần, không bkai, chấm bằng `eval/score.py`, 3 seed): xem [`../README.md`](../README.md).

## Pipeline

```
pools.py  ->  train.py  ->  rerank.py  ->  eval/score.py
```

1. `pools.py`: một lần cho cả train, dev, test. BM25 + dense (cùng mã với `rq1/run.py`) -> RRF -> top 100 mỗi câu, ghi `pools-{train,dev,test}.jsonl` và `pools-meta.json` (recall@30 từng phần). Pool test trùng `hyb_<dense>` của RQ1 vì dùng chung code (`bm25_rank`, `rrf_rank`).
2. `train.py`: fine-tune từ model nền. Dương = điều luật đúng; âm = lấy mẫu từ top-30 của pool, trừ điều đúng và `--skip-top` hạng đầu; mỗi epoch lấy mẫu lại. Loss BCE. Sau mỗi epoch xếp lại pool dev, chọn epoch theo full_evidence@5 trên dev (hoà: nDCG@10). Không đọc test. Ra `best/` và `train_log.json`.
3. `rerank.py`: xếp lại top-30 của một file pool bằng model fine-tune (thư mục) hoặc reranker công khai (mã trong `rq1/config.py`), ghi top-30 đã xếp lại + phần còn lại của pool, kèm điểm top 5.
4. `eval/score.py` chấm file đó; `--reference` là file của reranker công khai trên cùng pool.

## Chạy lại

```bash
ENV="uv run --project artifacts/trunglam/rq1 --locked --python 3.11 --with pyvi --with huggingface_hub --with pytrec-eval-terrier python"
$ENV artifacts/zalo-legal/rq3/pools.py --dense <DENSE> --train-root /tmp/zalo-train --dev-root /tmp/zalo-dev --test-root /tmp/zalo-test --out pools/
$ENV artifacts/zalo-legal/rq3/train.py --pools pools/ --train-root /tmp/zalo-train --dev-root /tmp/zalo-dev --base <BASE> --seed 42 --skip-top 0 --out ft42/
$ENV artifacts/zalo-legal/rq3/rerank.py --model ft42/best --pools-file pools/pools-dev.jsonl --dataset-root /tmp/zalo-dev --out dev-ft42.jsonl
$ENV artifacts/zalo-legal/rq3/rerank.py --model <BASE> --pools-file pools/pools-dev.jsonl --dataset-root /tmp/zalo-dev --out dev-base.jsonl
$ENV artifacts/zalo-legal/eval/score.py --dataset-root /tmp/zalo-dev --run dev-ft42.jsonl --reference dev-base.jsonl
```

Trên Kaggle T4: [`notebook/rq3-zalo.ipynb`](notebook/rq3-zalo.ipynb). Với bge-reranker-v2-m3 (568M) thêm `--grad-ckpt` cho khỏi hết bộ nhớ.

## Quyết định còn mở

Chờ RQ1: `DENSE` (dense trong hybrid của baseline tốt nhất, không bkai), `BASE` (reranker của baseline đó). Mã lấy từ `Z.DENSE`, `Z.RERANKERS`, không ghim thêm.

Chờ dev (chọn rồi ghi vào mục dưới, chỉ trên dev):
- `--skip-top` 0 hay 3 (3 = không lấy hạng 1–3 làm âm, bớt dương chưa gán nhãn);
- số epoch (mặc định 2; log có điểm dev từng epoch), `--lr` 2e-5, `--neg-per-query` 7, `--batch` 16.

Ghi chú: `pools.py` cũng in recall@30 của test (như RQ1 đã có); `train.py` không đọc test.

## Dự đoán (ghi trước khi mở test)

(điền sau khi chốt cấu hình trên dev)
