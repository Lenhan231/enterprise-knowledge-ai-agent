# Notebook SFT cho RQ2 và RQ3

> Notebook lịch sử. Giữ để tái lập gói v2; không sử dụng số citation/BLEU/BERTScore từ các notebook này làm kết quả [RQ2 hiện tại](../README.md).

Chạy [Qwen3.5-4B FP16](rq23_sft_qwen.ipynb) hoặc [Gemma-4-E4B-it NF4](rq23_sft_gemma.ipynb) với gói v2 riêng tư. Gói có 194 mẫu train gốc, 155 biến thể lỗi gõ chỉ dành cho train, 42 mẫu validation và corpus 619 chunk. Loader kiểm SHA-256, nguồn gốc biến thể và giao nhau giữa hai split ở cả cấp mẫu, câu nguồn, nhóm sự kiện, thành phần leakage, trang và chunk của mọi bộ bằng chứng.

## Chạy notebook

Gắn gói v2 và corpus đã ghim vào runtime Kaggle có CUDA. Loader tìm file theo checksum trong `/kaggle/input`. Có thể đặt `SFT_INPUT_ROOT` và `SFT_CORPUS_PATH` để trỏ trực tiếp tới thư mục gói và file corpus. Bật `RUN_ON_KAGGLE` trong bản sao notebook dùng để chạy và thực thi các cell theo thứ tự.

- **Probe** là mặc định. Kiểm độ dài của toàn bộ input, train trên hai mẫu dài nhất và sinh hai prompt RQ2 dài nhất trước/sau SFT. `probe-report.json` ghi thời gian thực tế so với mục tiêu 1.200 giây. Probe bỏ qua metric tổng hợp và sinh RQ3.
- **Full** chạy 3 epoch, sinh trước/sau SFT trên toàn bộ 42 prompt RQ2 và tính metric. Bật `TRAIN_WITH_TYPOS` để train trên 349 mẫu. Đặt `RQ3_CONTEXT_PIN` bằng cặp đường dẫn JSONL và SHA-256 khi gói RQ3 đã sẵn sàng.
- Tokenizer kiểm giới hạn trước khi nạp model weights. Train tối đa 2.048 token và prompt đánh giá tối đa 1.888 token, chừa 160 token để sinh.

Mỗi model và chế độ dùng thư mục mới dưới `/kaggle/working/rq23-sft-results/`. Notebook lưu adapter, predictions và metadata trước bước tính BERTScore ở chế độ full. Dữ liệu huấn luyện, đáp án tham chiếu, nhãn, adapter và predictions thật cần được lưu riêng tư.

## Kiểm tra mã nguồn

Qwen là nguồn chung. Từ thư mục này, `python generate_model_notebooks.py --check` xác nhận Gemma chỉ khác tiêu đề và bốn hằng số model. Bản scaffold `rq23_sft_code_only.ipynb` đã được thay bằng hai notebook thực thi theo model. [Hướng dẫn từng cell và các pin](../../docs/CODE_GUIDE.md#notebook-sft)
