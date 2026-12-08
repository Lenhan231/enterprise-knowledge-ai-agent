# Kiểm định bộ ba judge RQ2 · 50 ca nâng độ khó

Notebook pilot và [bộ 50 ca chuẩn](../../../artifacts/trunglam/rq2/judge-pilot/holdout50.jsonl) nằm trong [RQ2 Trung Lâm](../../../artifacts/trunglam/rq2/README.md). Chạy các lệnh bên dưới từ thư mục hiện tại (`rq2/eval/judge_validation`).
- An, Huy, Nhân chấm riêng cùng 50 ca tiếng Việt mô phỏng, không xem điểm nhau hay judge. Mỗi ca chỉ có câu hỏi, đáp án chuẩn và câu LLM sinh. Không có nguồn, không đo faithfulness hay tỷ lệ bịa.
- Bốn tiêu chí cùng thang 0/1/2. Xem bảng từng trạng thái và ví dụ trong [rubric.md](rubric.md). Không thêm cột bắt buộc ngoài bốn điểm. Tab chấm có ô ghi chú tùy chọn.
- Phiên bản H01–H50 thay cho J01–J50. Không gộp điểm hai bản. Bộ mới gồm điều kiện kết hợp, ngoại lệ, nhầm mốc/đơn vị, đúng kết luận nhưng sai lý do, thiếu ý tinh vi, diễn đạt tương đương và trường hợp không đủ thông tin. Giữ cả câu đúng lẫn câu sai để không thưởng judge cứ chấm thấp.
- 12 ca calibration dùng riêng để thử formatter và sửa prompt. Khóa model, revision và prompt trước khi chạy 50 ca. Không sửa theo 50 ca rồi dùng lại như kiểm định độc lập.
- Đề xuất khóa ngưỡng trước khi xem điểm: mỗi tiêu chí cần ≥80% khớp tuyệt đối giữa ba cặp người; nhãn chuẩn là trung vị 3 người cho từng tiêu chí. Rà ca có người chấm 0, người chấm 2; nếu đổi hướng dẫn, khóa lại rồi chấm độc lập. Mỗi judge và ensemble cần đủ 50 đầu ra và khớp ít nhất 40/50 cho từng tiêu chí. Với độ đúng, phải phát hiện ≥90% ca điểm 0 và không báo 0 sai ở ≥80% ca điểm khác 0 (ít nhất 5 ca mỗi nhóm; nếu thiếu chưa kết luận). Điểm 0 không đồng nghĩa bịa.
- Kiểm định ensemble dùng trạng thái trung vị, do điểm chuẩn là 0/1/2. Khi báo điểm liên tục của RQ2, lấy trung bình cộng điểm ba judge rồi chia 2. Hai phép tính dùng cho hai mục đích khác nhau.
- Qua ngưỡng thì kiểm một nhóm nhỏ câu Qwen thật đã che tên trước, rồi mới chấm toàn bộ Base và Fine-tuned. Không đụng phần citation/refusal. Không công bố điểm người chấm. Bộ 50 ca mô phỏng không đảm bảo tổng quát hóa sang Trung Lâm.

```
python judge.py prompts calibration12.jsonl calibration-prompts.jsonl
python judge.py run calibration12.jsonl ORG/MODEL judge1-cal.jsonl --revision COMMIT
python judge.py run ../../../artifacts/trunglam/rq2/judge-pilot/holdout50.jsonl ORG/MODEL judge1.jsonl --revision COMMIT
python judge.py compare nguoi1.csv nguoi2.csv nguoi3.csv judge1.jsonl judge2.jsonl judge3.jsonl
```
Lặp lệnh run với hai model khác họ hỗ trợ system role, mỗi model một file. JSON lỗi không bị bỏ khỏi mẫu số. Phiếu tương thích runner dùng tab `Anh chấm 50 ca` với cột A là ID, B–D là ba ô thông tin, và E–H là bốn điểm theo thứ tự rubric. Chưa chạy judge thật.

Phiếu từ web: dùng **Xuất CSV** cho mỗi người. Lệnh `compare` nhận trực tiếp CSV UTF-8 hoặc XLSX, có thể trộn hai loại. CSV cần ID và 4 cột điểm có tên như rubric, không cần đổi thứ tự cột. Chương trình kiểm đủ đúng 50 ID và không có điểm trống; không nhập lại thủ công.
