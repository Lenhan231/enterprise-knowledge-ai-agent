# Quy trình RQ2: trả lời theo ngữ cảnh vàng

Xem [phạm vi RQ2](README.md) trước. Không dùng nhãn citation để tạo đáp án train, không yêu cầu trích nguồn trong prompt, không báo điểm citation trong benchmark.

1. **Khóa dữ liệu và prompt.** Mỗi mẫu có mã, câu hỏi, đoạn nguồn và đáp án mẫu. Prompt chung nằm trong code. Giữ nguyên các đoạn nguồn và thứ tự giữa hai lượt; validation không dùng để huấn luyện.
2. **Sinh Base và Fine-tuned.** So sánh hai bản của cùng model, trên cùng câu hỏi, cùng ngữ cảnh, cùng prompt và cấu hình sinh. Chỉ bản Fine-tuned có adapter. Lưu đầu ra theo ID; không trộn kết quả dùng prompt yêu cầu citation với lượt không yêu cầu citation.
3. **Kiểm judge trước khi chấm đầu ra thật.** Dùng [bộ 50 ca mô phỏng và phiếu gộp](eval/judge_validation/README.md). Kết quả ở đây là độ khớp của judge với người chấm, không phải chất lượng của Qwen. Lượt kiểm 50 ca đã hoàn tất nhưng bộ ba hiện chưa đủ tin cậy để dùng chấm Base/Fine-tuned.
4. **Chấm chất lượng câu trả lời.** Judge nhận câu hỏi, đáp án chuẩn và câu model sinh ở dạng ẩn danh. Báo từng tiêu chí, số trường hợp đầu ra không hợp lệ, và chênh lệch Fine-tuned so với Base. Mỗi điểm liên tục là trung bình của ba judge chia 2, chỉ khi đủ ba điểm hợp lệ; báo riêng số ca đủ điểm. Không dùng chỉ số citation để kết luận.

## Tham chiếu: pipeline cũ có citation

Các lệnh dưới đây chỉ để tái lập code cũ. Không dùng bước citation của nó cho RQ2 hiện tại.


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

[Runner baseline](runner/rq2_baseline_qwen2b.py): chỉ sinh câu trả lời gốc trên 47 mẫu validation, không fine-tune. Bản chạy đặt cùng [dataset Kaggle Private v2](https://www.kaggle.com/datasets/ltrngnhn/trung-lam-rq2-clean-schema-review) để giữ code và dữ liệu cùng phiên bản. Repo chỉ lưu code, không lưu dữ liệu hoặc kết quả riêng tư.
