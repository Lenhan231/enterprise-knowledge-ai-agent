# Quy trình RQ2: trả lời theo ngữ cảnh vàng

Xem [phạm vi RQ2](README.md) trước. Train và sinh câu trả lời giữ citation `[S#]` như production (production chặn câu không có `[S#]`). Không báo điểm citation trong benchmark.

1. **Khóa dữ liệu và prompt.** Mỗi mẫu có mã, câu hỏi, đoạn nguồn và đáp án mẫu có `[S#]`. Prompt chung nằm trong code; điền nguồn và câu hỏi vào mẫu rồi gửi thành một user message, như production. Train trên 232 mẫu gốc, không dùng 145 biến thể lỗi gõ. Giữ nguyên các đoạn nguồn và thứ tự giữa hai lượt; validation không dùng để huấn luyện.
2. **Sinh Base và Fine-tuned.** So sánh hai bản của cùng model, trên cùng câu hỏi, cùng ngữ cảnh, cùng prompt và cấu hình sinh. Chỉ bản Fine-tuned có adapter. Lưu đầu ra theo ID; không trộn với kết quả của lượt dựng prompt kiểu cũ (system + user).
3. **Kiểm judge trước khi chấm đầu ra thật.** Bộ judge và quy trình theo tầng ở [JUDGE_SELECTION](eval/judge_validation/JUDGE_SELECTION.md). Quy trình này chưa chạy trên lô mới: thử trước trên một lô nhỏ chưa dùng để chọn judge, có nhãn người chấm mù. Độ khớp trên 50 ca không phải chất lượng của Qwen.
4. **Chấm chất lượng câu trả lời.** Judge và người chấm nhận câu hỏi, đáp án chuẩn đã cắt `[S#]` và `judge_answer` (câu model sinh đã cắt `[S#]`) ở dạng ẩn danh, cắt giống nhau cho Base và Fine-tuned. Điểm cuối theo [quy trình chấm theo tầng](eval/judge_validation/JUDGE_SELECTION.md#quy-trình-chấm-theo-tầng), không lấy trung bình ba judge. Báo từng tiêu chí, số đầu ra không hợp lệ, số ca chuyển người và chênh lệch Fine-tuned so với Base. Không dùng chỉ số citation để kết luận RQ2.
5. **Điều kiện đưa lên production (ngoài điểm RQ2).** Trên validation, đếm tỷ lệ câu trả lời được có ít nhất một `[S#]` và không dẫn mã không được cấp, cho Base và Fine-tuned.

## Lệnh và điểm tự động

Điểm citation trong `eval/scores.py` chỉ dùng cho điều kiện production ở bước 5.


- [Runner](runner/): SFT và tạo dự đoán.
- [Eval](eval/): điểm tự động và tổng hợp điểm judge.
- [Data](data/): hướng dẫn gắn dữ liệu và schema.
- [Data card](data/DATA_CARD.md): nguồn, chia tập, pins và giới hạn.

### Lệnh chạy cũ

1. Gắn dữ liệu riêng theo [ATTACH](data/ATTACH.md).
2. Chạy `python -m artifacts.trunglam.rq2.runner.sft --data-dir DIR --out-dir DIR`.
3. Chạy `python -m artifacts.trunglam.rq2.runner.generate --model base --split validation --data-dir DIR --out FILE`.
4. Chạy `python -m artifacts.trunglam.rq2.runner.generate --model finetuned --split validation --adapter-dir DIR --data-dir DIR --out FILE`.
5. Chạy `python -m artifacts.trunglam.rq2.eval.scores --predictions FILE --gold FILE --split validation` trực tiếp với tệp gold đã gắn cho mỗi tệp dự đoán.

Đường dẫn dữ liệu và đầu ra do người chạy cấp. Chạy hai model với hai tệp đầu ra khác nhau.

### Điểm cũ (ngoài benchmark hiện tại)

Notebook nguồn đã có `citation_correct` và `refusal`. `citation_accuracy` lấy trung bình trên mục trả lời được: có ít nhất một nguồn dẫn, mọi marker hợp lệ và mọi ID được dẫn thuộc gold. `refusal_rate_insufficient` là tỷ lệ từ chối trên mục không trả lời được; `false_refusal_rate_answerable` là tỷ lệ từ chối trên mục trả lời được. Nếu nhóm tương ứng rỗng, tỷ lệ là `None`. Điểm nội dung là đầu vào judge riêng, chỉ được tổng hợp.

### Trạng thái ghi ở bản cũ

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

### Kiểm tra code cũ

Từ gốc repo, chạy:

```sh
python -m py_compile artifacts/trunglam/rq2/runner/sft.py artifacts/trunglam/rq2/runner/generate.py artifacts/trunglam/rq2/eval/scores.py
python -m unittest artifacts.trunglam.rq2.eval.tests.test_scores
python -m artifacts.trunglam.rq2.runner.sft --help
python -m artifacts.trunglam.rq2.runner.generate --help
```

Các lệnh help chỉ dùng thư viện chuẩn ở lúc import. Chúng không nạp model.
Unit test tạo mẫu giả trong bộ nhớ; nó không dùng bản ghi riêng.
Tệp `manifest_example.json` cũng chỉ chứa ví dụ giả và checksum được ghim.
Khi chạy thật, môi trường phải có GPU và đúng thư viện của notebook nguồn.
Không ghi adapter hoặc dự đoán vào thư mục source của repo.

### Baseline Qwen3.5-2B cũ dùng prompt có citation

[Runner baseline](runner/rq2_baseline_qwen2b.py): chỉ sinh câu trả lời gốc trên 47 mẫu validation, không fine-tune. Bản chạy đặt cùng version 2 của [dataset Kaggle](https://www.kaggle.com/datasets/ltrngnhn/trung-lam-rq2-clean-schema-review); không chạy được với bản clean mới. Repo chỉ lưu code, không lưu dữ liệu hoặc kết quả riêng tư.
