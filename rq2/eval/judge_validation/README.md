# Kiểm định bộ ba judge RQ2
- Mở phiếu Excel, xem tab **Thang điểm**, rồi điền các cột vàng trong **Anh chấm 50 ca** (1–10 cho từng tiêu chí, Có/Không cho lỗi sự thật quan trọng). Không xem kết quả judge trước khi chấm.
- 50 ca là tiếng Việt **mô phỏng** (đoạn nguồn giả lập và câu ứng viên do LLM soạn), không phải điểm chuẩn có sẵn, không phải output Qwen và không nằm trong 47 câu RQ2. Có cả diễn đạt khác, sai số/tên, thêm ý, thiếu ý, từ chối và lạc đề. Một lỗi có thể tác động nhiều tiêu chí nhưng không hạ điểm tất cả tự động.
- 12 ca calibration dùng riêng để kiểm format và sửa prompt. Chốt tên model, revision và prompt trước khi chấm 50 ca. Không sửa theo 50 ca rồi thi lại cùng 50 ca. Không cung cấp nhãn người, tên model sinh hoặc kết quả judge khác cho judge.
- Ngưỡng đề xuất, cần khóa trước khi xem điểm: mỗi judge và ensemble đủ 50/50 đầu ra hợp lệ; mỗi tiêu chí có ít nhất 40/50 ca lệch nhãn chuẩn tối đa 1 điểm; bắt ≥90% lỗi sự thật quan trọng và không báo nhầm ≥80% ca không có lỗi (mỗi nhóm phải có ≥10 ca thì mới dùng gate). Báo từng judge, ensemble, mẫu số, MAE và khoảng Wilson mô tả; không gọi đây là chứng minh tổng quát (50 ca chọn theo tình huống, ba người chấm nhưng không phải mẫu ngẫu nhiên).
- Nếu đạt, chạy thử tiếp trên một nhóm nhỏ cặp Qwen thật ẩn nhãn và đối chiếu với người. Chỉ sau khi nhóm thật ổn mới áp dụng cho phần còn lại của 47 cặp đã lưu; không cần train lại. Điểm citation/refusal vẫn riêng. Ensemble: trung bình cộng 3 judge theo từng tiêu chí, đổi 1–10 về 0–1 bằng (trung bình − 1)/9.

Ba người dùng ba bản phiếu riêng. Nhãn chuẩn: trung vị điểm của 3 người mỗi tiêu chí, đa số cho cờ Có/Không. Báo mức khớp từng cặp người trong ±1 điểm (3 cặp × 50 ca); mỗi tiêu chí cần ≥80%. Xem và ghi nhận các ca lệch trên 2 điểm hoặc bất đồng về lỗi nghiêm trọng trước khi dùng kết quả. Không đăng công khai điểm của người chấm.

## Chạy
`python judge.py prompts calibration12.jsonl calibration-prompts.jsonl` xuất prompt cho runner ngoài. Với Transformers và model hỗ trợ system role, chạy từng model:
```
python judge.py run calibration12.jsonl ORG/MODEL judge1-cal.jsonl --revision COMMIT
python judge.py run holdout50.jsonl ORG/MODEL judge1.jsonl --revision COMMIT
python judge.py compare nguoi1.xlsx nguoi2.xlsx nguoi3.xlsx judge1.jsonl judge2.jsonl judge3.jsonl
```
Lặp lệnh với hai model khác họ, mỗi model một file. Chạy local/Kaggle với model phù hợp; chưa mặc định ngốn quota hoặc gửi dữ liệu Trung Lâm cho dịch vụ bên ngoài. Nếu model không hỗ trợ system role, chỉnh adapter của model trong giai đoạn calibration rồi khóa lại. JSON lỗi được lưu riêng và tính không đạt gate, không xóa ca. File điểm có trường id, model, revision, score (4 điểm, cờ critical_error, và reasons riêng cho mỗi tiêu chí).
