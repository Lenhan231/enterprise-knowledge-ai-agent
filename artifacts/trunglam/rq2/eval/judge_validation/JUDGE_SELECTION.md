# Vì sao chọn ba judge RQ2?

**Chọn Gemma SEA-LION v3 9B làm judge chính. Dùng Ministral 3 8B và Llama SEA-LION v3 8B để kiểm chéo**, không để hai model phụ tự động lật điểm. Dữ liệu dùng để chọn là H01–H50 và nhãn gộp của tám người, không phải một bài kiểm tra độc lập cho bộ ba.

| Vai trò | Lý do chọn | Điểm phải dè chừng |
|---|---|---|
| **Gemma SEA-LION v3 9B IT: điểm chính** | JSON 50/50; khớp nhiều nhất (162/200). Bắt 13/18 ca bị người chấm cho độ đúng 0, chỉ gắn nhầm 1/32. | Bỏ sót 5/18 ca độ đúng 0; không dùng một mình để phát hiện mọi lỗi. |
| **Ministral 3 8B Instruct: rà lỗi nghiêm trọng** | JSON 50/50; 147/200 ô khớp; đánh dấu đủ 18/18 ca độ đúng 0 theo phiếu gộp, hơn 13/18 của Mistral 7B. | Gắn nhầm 0 cho 10/32 ca (Mistral 7B: 7/32); dùng để đưa ca vào danh sách xem lại, không làm quyền phủ quyết. |
| **Llama SEA-LION v3 8B IT: rà độ liên quan** | JSON 50/50; liên quan khớp 45/50, so với Ministral 34/50 và Mistral 7B 36/50. Nhãn độ đúng 0 chỉ báo nhầm 1/32. | Chỉ bắt 7/18 ca độ đúng 0, nên không làm judge chính hay thay người rà lỗi. |

## Cách dùng

1. **Cho ba judge xem cùng đầu vào:** câu hỏi, đáp án tham chiếu và câu cần chấm. Khi so Base với Fine-tuned, không cho judge biết câu nào đến từ model nào.
2. **Báo riêng bốn điểm của Gemma:** độ đúng, liên quan, đủ ý và rõ ràng.
3. **Đưa ca bất đồng cho người xem lại:** ưu tiên ca Ministral khác Gemma về **độ đúng**, hoặc Llama khác Gemma về **độ liên quan**. Giữ điểm từng judge để đối chiếu.

> **Không tự động lấy trung vị.** Với bộ ba cũ (Gemma + Mistral 7B + Llama), trung vị khớp **149/200** ô điểm, thấp hơn **162/200** của Gemma chấm riêng. Chưa đo trung vị của bộ ba mới.

## Vì sao không chọn các model còn lại?

| Model | Lý do |
|---|---|
| Qwen2.5-7B | Cùng họ với model sinh câu trả lời. Đây là lựa chọn thiết kế, không phải bằng chứng Qwen chấm thiên lệch. |
| Sailor2 | Có gốc Qwen; chỉ 30/50 đầu ra đúng định dạng JSON. |
| Mistral 7B | Giữ làm đối chứng; vai trò rà lỗi đã do Ministral đảm nhiệm. |
| Viettel | Không qua lượt thử ban đầu: chỉ 1/8 đầu ra có JSON hợp lệ. |

## Giới hạn

- **Đo được:** judge chấm giống phiếu người đến đâu trên 50 ca dùng để chọn judge.
- **Chưa đo:** độ đúng ngoài đáp án tham chiếu, mức bám tài liệu nguồn, chất lượng trích dẫn hay mức cải thiện sau fine-tune.
- **Muốn biết judge có dùng tốt trên ca mới không:** kiểm trên một bộ khác, chưa dùng để chọn judge.

[Nhật ký thử model](README.md#đã-thử-những-model-nào) · [CSV đối chứng](results/).
