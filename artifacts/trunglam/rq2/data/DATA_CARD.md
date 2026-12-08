# Thẻ dữ liệu RQ2

> Thẻ này mô tả gói cũ có nhãn trích dẫn. [RQ2 hiện tại](../README.md) chỉ benchmark chất lượng câu trả lời, không dùng nhãn hoặc điểm citation. Giữ phần dưới để tái lập dữ liệu cũ.

## 1. Mục đích

Gói dữ liệu riêng phục vụ SFT và đánh giá câu trả lời theo ngữ cảnh vàng của RQ2.

## 2. Nguồn và duyệt nhãn

Các tệp được ghim bằng SHA-256 và manifest schema v4. Trạng thái duyệt nhãn: chưa có chứng cứ trong gói này.

## 3. Chia tập và số lượng

- Train: 377 mẫu = 232 bản gốc + 145 biến thể lỗi gõ.
- Validation: 47 mẫu = 42 có bằng chứng + 5 không có bằng chứng.
- Test: 72, đóng băng (Run01), không lưu trong repo, chỉ đọc ở bước cuối; theo ghi chú dự án, không đối chiếu với manifest của lượt đang chạy, không có file test trong gói này.

Sáu số train/validation được đối chiếu với manifest của lượt đang chạy.

## 4. Tăng cường lỗi gõ

Biến thể lỗi gõ chỉ thuộc train, không thuộc validation hoặc test.

## 5. Kiểm soát rò rỉ

`load_rows` kiểm tra checksum, manifest, số lượng và loại mẫu; ID mẫu không trùng trong từng tệp; ID corpus không trùng và corpus có đúng số chunk được ghim; vai trò split/variant, cờ answerable và hash system prompt; mỗi mẫu có ít nhất 5 nguồn cấp, không trùng, đều thuộc corpus; marker đích nằm trong nguồn cấp; gold không rỗng, thuộc nguồn cấp và khớp tập nguồn dẫn với mẫu trả lời được; câu từ chối và không có marker với mẫu không trả lời được; đánh số nguồn người dùng liên tiếp; và không có gold train trong nguồn validation hoặc gold validation trong nguồn train. Gói này không chạy kiểm tra gần trùng.

## 6. Định dạng ví dụ huấn luyện

Mỗi ví dụ gồm thông điệp hệ thống, thông điệp người dùng chứa câu hỏi và ngữ cảnh đánh số nguồn, và câu trả lời đích. Chat template ghép hai thông điệp đầu thành tiền tố, thêm câu trả lời assistant làm hậu tố; chỉ hậu tố chịu loss.

## 7. Pins và checksum

- `MODEL_REPO`: `Qwen/Qwen3.5-4B`
- `MODEL_REVISION`: `851bf6e806efd8d0a36b00ddf55e13ccb7b8cd0a`
- Manifest SHA-256: `52ee20faba79e6b83e68883a30d0ae89400650eccf2069162ca50b3dea145791`
- Corpus SHA-256: `4cd701051ea2c51d41aee9b5f4387ce7f98660f7c1e552ea0b9c3fde9f8aafa4`
- `train.jsonl`: `277a16726dc1f6679291a636979da20bbb51482dc7d42ccc75c62b8cab5f963f`
- `train-typo-candidates.jsonl`: `ab980d67022c424fc6df3e4eae777c250cae7258790090659f7f2a3d0189c1a7`
- `validation.jsonl`: `774f8f519b9ae83a56eac40b34d84260629a3df83d45dcdbce6c86c0bbc4d543`
- `SOURCE_BASE_COMMIT`: `1865dac21fb57775531a59c3a36c9e58ac19d6a5`
- `PRODUCT_PROMPT_SHA256`: `a46a8c2c0417a7eaeb678aea192b48902a95000119e47bda0fb159da843af37d`

## 8. Tái lập

1. Gắn dữ liệu riêng theo [ATTACH.md](ATTACH.md).
2. Chạy SFT bằng `artifacts.trunglam.rq2.runner.sft` với đường dẫn dữ liệu và đầu ra.
3. Chạy `artifacts.trunglam.rq2.runner.generate` cho Base và Fine-tuned trên validation.
4. Chạy `artifacts.trunglam.rq2.eval.scores` trực tiếp với gold đã gắn theo [SCHEMA.md](SCHEMA.md).

## 9. Đọc đầu ra

Predictions JSONL lưu ID, model, câu trả lời, ID nguồn được dẫn và cờ từ chối. Bảng score lưu `citation_accuracy`, `refusal_rate_insufficient` và `false_refusal_rate_answerable`. Citation yêu cầu có nguồn dẫn, mọi marker hợp lệ và mọi ID dẫn đều là gold; không chấm nội dung hoặc độ đầy đủ của bằng chứng. Hai tỷ lệ từ chối lần lượt đo trên nhóm không trả lời được và nhóm trả lời được; nhóm rỗng cho `None`. Chấm nội dung lấy từ tệp judge riêng; chương trình chỉ tổng hợp, không gọi judge.

## 10. Trạng thái

Chưa có kết quả Base hoặc Fine-tuned trong gói này.
