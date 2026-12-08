# RQ2: schema dữ liệu tách câu hỏi, nguồn và đáp án

> Trang này mô tả bộ chuyển schema cũ, trước khi bỏ citation. Bản RQ2 chỉ sinh câu trả lời giữ `id`, `question`, `context`, `answer`; prompt nằm trong code, không yêu cầu citation và không dùng nhãn citation để chấm. Xem [quy trình hiện tại](../RUNBOOK.md).

Mỗi dòng JSONL trong `data/` chỉ có bốn trường:

```json
{"id":"demo-01","question":"Bảo hành bao lâu?","context":[{"chunk_id":"demo-chunk","text":"Tài liệu:\nThiết bị được bảo hành 12 tháng."}],"answer":"Bảo hành 12 tháng [S1]."}
```

Ví dụ trên là giả lập. `question` là câu hỏi người dùng. `context` là các đoạn nguồn theo thứ tự; code đánh [S1], [S2] theo vị trí. `answer` là chuỗi đáp án mẫu. Các nhãn chấm trích dẫn và split được lưu riêng trong `data/*.metadata.jsonl` và ghép bằng ID. `prompt_config.json` đặt cạnh thư mục data, không lặp trong mỗi dòng. System prompt được gửi với vai system, không nhét vào vai user. Tại lúc chạy, vai user được code dựng từ nguồn và câu hỏi; đáp án mẫu chỉ gửi với vai assistant lúc train. Base và Fine-tuned dùng cùng input khi sinh.

```bash
python -m artifacts.trunglam.rq2.data.clean_schema /path/to/pinned-package
python -m artifacts.trunglam.rq2.data.clean_schema /path/to/pinned-package --private-out /path/to/new-clean-package
python -m artifacts.trunglam.rq2.runner.sft --data-dir /path/to/new-clean-package --out-dir /path/to/new-run
```

Lệnh đầu chỉ kiểm, không ghi. Lệnh thứ hai xuất vào thư mục mới, không ghi đè. Không commit gói private. Bộ gốc 232 + 145 train, 47 validation và thứ tự nguồn không đổi. Mọi user message tái tạo phải khớp nguyên văn, cùng checksum system prompt. Sửa schema là sửa nơi lưu dữ liệu, không phải can thiệp giúp model tốt hơn. Bản đánh giá judge H01–H50 là độc lập.
