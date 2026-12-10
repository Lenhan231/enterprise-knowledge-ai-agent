# Vì sao chọn ba judge RQ2?

**Chọn Gemma SEA-LION v3 9B làm judge chính. Dùng Ministral 3 8B và Llama SEA-LION v3 8B để kiểm chéo**, không để hai model phụ tự động lật điểm. Dữ liệu dùng để chọn là H01–H50 và nhãn gộp của tám người, không phải một bài kiểm tra độc lập cho bộ ba.

| Vai trò | Lý do chọn | Điểm phải dè chừng |
|---|---|---|
| **Gemma SEA-LION v3 9B IT: điểm chính** | JSON 50/50; khớp nhiều nhất (162/200). Bắt 13/18 ca bị người chấm cho độ đúng 0, chỉ gắn nhầm 1/32. | Bỏ sót 5/18 ca độ đúng 0; không dùng một mình để phát hiện mọi lỗi. |
| **Ministral 3 8B Instruct: rà lỗi nghiêm trọng** | JSON 50/50; 147/200 ô khớp; đánh dấu đủ 18/18 ca độ đúng 0 theo phiếu gộp, hơn 13/18 của Mistral 7B. | Gắn nhầm 0 cho 10/32 ca (Mistral 7B: 7/32); dùng để đưa ca vào danh sách xem lại, không làm quyền phủ quyết. |
| **Llama SEA-LION v3 8B IT: rà độ liên quan** | JSON 50/50; liên quan khớp 45/50, so với Ministral 34/50 và Mistral 7B 36/50. Nhãn độ đúng 0 chỉ báo nhầm 1/32. | Chỉ bắt 7/18 ca độ đúng 0, nên không làm judge chính hay thay người rà lỗi. |

## Quy trình chấm theo tầng

**Gemma chấm mọi ca. Chỉ gọi thêm Ministral và Llama khi Gemma không cho 2/2 ở cả bốn tiêu chí hoặc trả sai định dạng. Người chấm xem các ca máy chưa xử lý được và một mẫu ngẫu nhiên từ nhóm Gemma cho điểm tối đa.**

### Bước 1: Đọc kết quả từ Gemma

- **Đủ bốn điểm 2 và JSON hợp lệ:** nhận điểm Gemma. Nếu ca được chọn kiểm ngẫu nhiên, chuyển người chấm.
- **Có điểm 0, điểm 1 hoặc JSON lỗi:** gọi Ministral và Llama. Cả hai chấm độc lập cùng bốn tiêu chí, không xem điểm Gemma. Khi kiểm chéo, chú ý độ đúng của Ministral và độ liên quan của Llama; không con nào có quyền tự đổi điểm.

### Bước 2: Quyết định máy chốt hay người chốt

Xét **từng tiêu chí**, không lấy trung bình cả câu. `—` là phiếu lỗi, không phải điểm 0.

| Tiêu chí | Gemma / Ministral / Llama | Xử lý |
|---|---|---|
| Độ liên quan | `2 / 1 / 2` | Máy chốt **2** vì có hai phiếu trùng điểm. |
| Độ đúng | `2 / 0 / 2` | **Chuyển người**, dù hai phiếu chọn 2: chấm 0 và 2 là bất đồng nghiêm trọng ở độ đúng. |
| Bất kỳ | `0 / 1 / 2` | **Chuyển người**, vì không có hai phiếu trùng điểm. |
| Bất kỳ | `— / 1 / 1` | Máy chốt **1** và ghi lại lỗi JSON. Nếu hai phiếu còn lại không trùng, **chuyển người**. |

### Bước 3: Người chỉ chấm phần bị gắn cờ

Người chấm xem câu hỏi, đáp án tham chiếu và câu cần chấm **trước khi thấy điểm máy**. Điểm người thay điểm máy ở tiêu chí bị gắn cờ; với ca kiểm ngẫu nhiên, rà cả bốn tiêu chí. Lưu riêng **điểm từng judge, lý do chuyển người và điểm cuối** để đối chiếu. Khi so Base với Fine-tuned, ẩn tên model đã sinh câu trả lời.

> **Không dùng trung vị mặc định.** Với bộ ba cũ (Gemma + Mistral 7B + Llama), trung vị khớp **149/200** ô điểm, thấp hơn **162/200** của Gemma chấm riêng. Chưa đo trung vị của bộ ba mới.

### Kiểm trước khi mở rộng

Quy trình trên đã chạy trên lô thử 24 ca ([REPORT_NOTES mục 2](../../REPORT_NOTES.md)) và trên ba đợt chấm thật. Độ khớp giữa người và judge gộp cả ba đợt nằm ở REPORT_NOTES mục 5.1. Phần dưới đây là tiêu chí đã dùng ở lô thử: một lô nhỏ chưa dùng để chọn judge, có nhãn người chấm mù. So với Gemma đơn trên **cùng lô**:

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
