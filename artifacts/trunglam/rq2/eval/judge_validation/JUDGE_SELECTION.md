# Vì sao chọn ba judge RQ2?

**Chọn Gemma SEA-LION v3 9B làm judge chính. Dùng Ministral 3 8B và Llama SEA-LION v3 8B để kiểm chéo**, không để hai model phụ tự động lật điểm. Dữ liệu dùng để chọn là H01–H50 và nhãn gộp của tám người, không phải một bài kiểm tra độc lập cho bộ ba.

| Vai trò | Lý do chọn | Điểm phải dè chừng |
|---|---|---|
| **Gemma SEA-LION v3 9B IT: điểm chính** | JSON 50/50; khớp nhiều nhất (162/200). Bắt 13/18 ca bị người chấm cho độ đúng 0, chỉ gắn nhầm 1/32. | Bỏ sót 5/18 ca độ đúng 0; không dùng một mình để phát hiện mọi lỗi. |
| **Ministral 3 8B Instruct: rà lỗi nghiêm trọng** | JSON 50/50; 147/200 ô khớp; đánh dấu đủ 18/18 ca độ đúng 0 theo phiếu gộp, hơn 13/18 của Mistral 7B. | Gắn nhầm 0 cho 10/32 ca (Mistral 7B: 7/32); dùng để đưa ca vào danh sách xem lại, không làm quyền phủ quyết. |
| **Llama SEA-LION v3 8B IT: rà độ liên quan** | JSON 50/50; liên quan khớp 45/50, so với Ministral 34/50 và Mistral 7B 36/50. Nhãn độ đúng 0 chỉ báo nhầm 1/32. | Chỉ bắt 7/18 ca độ đúng 0, nên không làm judge chính hay thay người rà lỗi. |

## Quy trình chấm theo tầng

| Tầng | Khi nào chạy? | Làm gì? |
|---|---|---|
| **1. Gemma** | Mọi ca | Chấm đủ bốn tiêu chí. Nếu cả bốn điểm là 2 và JSON hợp lệ, tạm nhận kết quả; lấy ngẫu nhiên một phần ca ở nhóm này để kiểm tra lỗi lọt. |
| **2. Ministral + Llama** | Gemma có ít nhất một điểm 0–1 hoặc lỗi định dạng | Cả hai chấm độc lập trên cùng đầu vào. Ưu tiên dùng Ministral để rà **độ đúng** và Llama để rà **độ liên quan**. |
| **3. Người chấm** | Điểm độ đúng có cả 0 và 2, có tiêu chí không tìm được hai phiếu hợp lệ trùng điểm sau kiểm chéo, hoặc ca được lấy mẫu ngẫu nhiên | Chấm mù trước: chỉ xem câu hỏi, đáp án tham chiếu và câu cần chấm. Điểm người chấm thay điểm tạm ở tiêu chí được rà; giữ lại điểm từng judge để đối chiếu. |

**Cách gộp ở tầng 2:** gộp theo từng tiêu chí. Hai phiếu hợp lệ trùng nhau thì lấy làm điểm tạm (ví dụ `2–2–1 → 2`). Với độ đúng, `2–2–0` vẫn phải chuyển người xem. Nếu một đầu ra lỗi nhưng hai phiếu hợp lệ trùng nhau ở mọi tiêu chí, có thể tạm nhận và ghi lại lỗi. Khi so Base với Fine-tuned, không cho judge hoặc người chấm biết câu trả lời đến từ model nào.

### Vì sao cách này dễ tự động hóa?

Hệ thống dùng điểm và trạng thái JSON để tự quyết định ca nào gọi thêm model, ca nào chuyển người chấm. Không phải chạy cả ba model cho toàn bộ dữ liệu. Lấy mẫu cả nhóm điểm tối đa để kiểm tra giả định rằng Gemma không bỏ sót quá nhiều lỗi trong nhóm này.

> **Không tự động lấy trung vị.** Với bộ ba cũ (Gemma + Mistral 7B + Llama), trung vị khớp **149/200** ô điểm, thấp hơn **162/200** của Gemma chấm riêng. Chưa đo trung vị của bộ ba mới.

### Kiểm trước khi mở rộng

Quy trình trên là **thiết kế đã chốt, chưa chạy trên lô mới**. Thử trước trên một lô nhỏ chưa dùng để chọn judge, có nhãn người chấm mù. So với Gemma đơn trên **cùng lô**:

- **Tỷ lệ lỗi nghiêm trọng bị lọt:** số ca người chấm cho độ đúng 0 nhưng hệ thống tự chấp nhận với độ đúng 1–2, không chuyển người, chia cho tổng số ca người chấm cho độ đúng 0.
- **Tỷ lệ ca chuyển người:** số ca được gửi người chấm, gồm cả mẫu kiểm ngẫu nhiên, chia cho tổng số ca.
- **Số lượt gọi judge:** ghi thêm để kiểm chi phí thực tế; các ca chấm máy nhiều hơn phải mang lại lợi ích đo được.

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
