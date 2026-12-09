# Vì sao chọn ba judge RQ2?

**Chọn Gemma SEA-LION v3 9B làm judge chính. Dùng Ministral 3 8B và Llama SEA-LION v3 8B để kiểm chéo**, không để hai model phụ tự động lật điểm. Dữ liệu dùng để chọn là H01–H50 và nhãn gộp của tám người, không phải một bài kiểm tra độc lập cho bộ ba.

| Vai trò | Lý do chọn | Điểm phải dè chừng |
|---|---|---|
| **Gemma SEA-LION v3 9B IT: điểm chính** | JSON 50/50; khớp nhiều nhất (162/200). Bắt 13/18 ca bị người chấm cho độ đúng 0, chỉ gắn nhầm 1/32. | Bỏ sót 5/18 ca độ đúng 0; không dùng một mình để phát hiện mọi lỗi. |
| **Ministral 3 8B Instruct: rà lỗi nghiêm trọng** | JSON 50/50; 147/200 ô khớp; đánh dấu đủ 18/18 ca độ đúng 0 theo phiếu gộp, hơn 13/18 của Mistral 7B. | Gắn nhầm 0 cho 10/32 ca (Mistral 7B: 7/32); dùng để đưa ca vào danh sách xem lại, không làm quyền phủ quyết. |
| **Llama SEA-LION v3 8B IT: rà độ liên quan** | JSON 50/50; liên quan khớp 45/50, so với Ministral 34/50 và Mistral 7B 36/50. Nhãn độ đúng 0 chỉ báo nhầm 1/32. | Chỉ bắt 7/18 ca độ đúng 0, nên không làm judge chính hay thay người rà lỗi. |

## Cách dùng và giới hạn

1. Đưa cùng câu hỏi, đáp án tham chiếu và câu cần chấm cho mỗi judge. Ẩn danh tính hệ thống sinh câu trả lời khi so Base/Fine-tuned.
2. Báo riêng bốn điểm của judge chính. Dùng khác biệt ở **độ đúng** và **liên quan** để chọn ca cần người xem lại, đồng thời giữ điểm từng judge để đối chiếu. Không tự động lấy trung vị. Với bộ ba cũ Gemma + Mistral 7B + Llama, trung vị chỉ khớp 149/200, dưới Gemma đơn 162/200. Chưa đo trung vị của bộ ba mới.
3. Qwen2.5-7B không vào vòng chọn để tránh dùng cùng họ với hệ sinh câu trả lời. Đây là quyết định thiết kế, không phải bằng chứng thực nghiệm về thiên lệch. Sailor2 cũng có gốc Qwen và chỉ có 30/50 JSON hợp lệ. Hai model họ Mistral chỉ giữ một vai trò kiểm chéo; Mistral 7B ở bảng đối chứng. Viettel không vượt qua pilot JSON.
4. Kết quả đo mức đồng thuận với **đáp án và phiếu người trên 50 ca này**. Không dùng để kết luận đúng sự thật ngoài đáp án, bám tài liệu nguồn, citation hay mức tăng sau fine-tune. Khi cần khẳng định bộ judge tổng quát, phải kiểm trên bộ mới không dùng để chọn judge.

[Nhật ký thử model](README.md#đã-thử-những-model-nào) · [CSV đối chứng](results/).
