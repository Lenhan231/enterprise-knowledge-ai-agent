# Kiểm định 3 judge RQ2 trên 50 ca

Mục đích là xem Phi-4, Mistral và Hermes chấm khớp với người đến đâu trước khi dùng để chấm câu trả lời Qwen. Bộ 50 ca mô phỏng này **không phải** tập validation của RQ2.

## 1. Dữ liệu và thang điểm

- [50 ca H01–H50](holdout50.jsonl). Mỗi judge chỉ thấy câu hỏi, đáp án chuẩn và câu cần chấm. Không xem phiếu người, nguồn tài liệu hay tên model sinh câu trả lời.
- [Rubric 0/1/2](rubric.md): độ đúng so với đáp án, liên quan, đủ ý, rõ ràng. Không đánh giá citation, faithfulness hay tỷ lệ bịa.
- [Ba phiếu gốc và phiếu gộp](human_labels/). Với mỗi tiêu chí của mỗi ca, theo đa số; nếu cả ba chọn khác nhau thì lấy 1. Mức khớp trung bình giữa các cặp người chấm là khoảng 73–76%, dưới mốc đề xuất 80%. Phiếu gộp là mốc so sánh, không phải chân lý tuyệt đối.

## 2. Chạy và đọc kết quả

- [Notebook Kaggle](rq2-judge-eval50.ipynb) gọi [runner đã ghim](judge_eval50.py), lưu từng ca rồi mới đọc nhãn người ở bước tổng hợp. Bộ [12 ca calibration](calibration12.jsonl) để thử định dạng riêng, không gộp vào 50 ca.
- Báo số đầu ra hợp lệ và số ca khớp trên 50 cho từng tiêu chí, riêng từng model và bộ ba gộp. Đầu ra sai định dạng vẫn nằm trong mẫu số. Điểm gộp của judge khi so nhãn 0/1/2 là trung vị ba điểm hợp lệ; nếu thiếu một điểm thì không tạo nhãn gộp cho ca đó.
- Điểm nội dung khi so Base/Fine-tuned là phép khác: trung bình ba điểm judge chia 2. Không áp dụng trước khi hiểu những lệch đáng kể trên bộ kiểm định.
- Không sửa theo ca 50 rồi dùng lại chính bộ đó để tuyên bố kiểm định độc lập. Bộ mô phỏng cũng không chứng minh mức khớp tương tự trên dữ liệu Trung Lâm thật.

[`judge.py`](judge.py) giữ giao diện CLI cũ để kiểm tra score bằng CSV hoặc XLSX khi cần.

Các notebook đã ghim commit để tái lập từng lượt. Link tải trong notebook có thể trỏ đến đường dẫn cũ tại commit lịch sử; bản đang duy trì nằm trong thư mục này.
