# RQ2: SFT và đánh giá ngữ cảnh vàng

Gói này tách logic huấn luyện, tạo câu trả lời và tính điểm của RQ2 thành lệnh chạy lại được. Dữ liệu thật là gói riêng được ghim checksum, không lưu trong repo. Mã bám theo notebook của lượt đang chạy.

## Chỉ mục

- [Runner](runner/): SFT và tạo dự đoán.
- [Eval](eval/): điểm tự động và tổng hợp điểm judge.
- [Data](data/): hướng dẫn gắn dữ liệu và schema.
- [Data card](data/DATA_CARD.md): nguồn, chia tập, pins và giới hạn.

## Thứ tự chạy

1. Gắn dữ liệu riêng theo [ATTACH](data/ATTACH.md).
2. Chạy `python -m rq2.runner.sft --data-dir DIR --out-dir DIR`.
3. Chạy `python -m rq2.runner.generate --model base --split validation --data-dir DIR --out FILE`.
4. Chạy `python -m rq2.runner.generate --model finetuned --split validation --adapter-dir DIR --data-dir DIR --out FILE`.
5. Chuẩn hóa gold theo [schema](data/SCHEMA.md); chạy `python -m rq2.eval.scores --predictions FILE --gold FILE --split validation` cho mỗi tệp dự đoán.

Đường dẫn dữ liệu và đầu ra do người chạy cấp. Chạy hai model với hai tệp đầu ra khác nhau.

## Quy tắc điểm

Notebook nguồn đã có `citation_correct` và `refusal`. Gói này dùng đúng điều kiện citation của notebook: có marker, marker hợp lệ, mọi nguồn dẫn thuộc gold. `citation_accuracy` lấy trung bình điều kiện đó trên mục trả lời được. `refusal_accuracy` lấy trung bình `refused == not answerable` trên mọi mục. Điểm nội dung là đầu vào judge riêng, chỉ được tổng hợp.

## Trạng thái

### Đã kiểm tra trong gói

- Kiểm tra tĩnh, biên dịch Python và CLI help.
- Unit test và smoke bằng dữ liệu giả.

### Chưa kiểm tra

- Chưa chạy GPU.
- Chưa chạy Kaggle.
- Chưa tạo dự đoán thật.
- Chưa có điểm validation.

### Kết quả

- Base: chưa có kết quả.
- Fine-tuned: chưa có kết quả.

## Kiểm tra cục bộ

Từ gốc repo, chạy:

```sh
python -m py_compile rq2/runner/sft.py rq2/runner/generate.py rq2/eval/scores.py
python -m unittest discover -s rq2/eval/tests -t .
python -m rq2.runner.sft --help
python -m rq2.runner.generate --help
```

Các lệnh help chỉ dùng thư viện chuẩn ở lúc import. Chúng không nạp model.
Unit test tạo mẫu giả trong bộ nhớ; nó không dùng bản ghi riêng.
Tệp `manifest_example.json` cũng chỉ chứa ví dụ giả và checksum được ghim.
Khi chạy thật, môi trường phải có GPU và đúng thư viện của notebook nguồn.
Không ghi adapter hoặc dự đoán vào thư mục source của repo.
