# RQ2 · Phiếu kiểm định LLM judge v1
Chấm từng cột độc lập từ 1 đến 10 (số nguyên). Coi đoạn nguồn là căn cứ; đáp án tham chiếu là một cách diễn đạt, không phải chuỗi cần khớp. Chấm câu ứng viên, không chấm citation. Không ưu ái câu ngắn/dài. Nếu không có dữ kiện, nói thiếu thông tin có thể đạt 10. Với câu nhiều ý, chấm độ đầy đủ theo các ý cần thiết, không đếm từ. Chấm cả thông tin thêm: chi tiết đúng nhưng ngoài câu hỏi ảnh hưởng relevance; chi tiết không có căn cứ ảnh hưởng factual accuracy.
	
| Điểm | Factual accuracy: có căn cứ | Relevance: đúng trọng tâm | Completeness: đủ ý | Clarity: dễ hiểu |
|---|---|---|---|---|
| 10 | Mọi khẳng định có căn cứ, không thêm sai | Tất cả trực tiếp phục vụ câu hỏi | Đủ mọi ý và điều kiện quan trọng | Rõ ngay lần đọc đầu, không mơ hồ |
| 9 | Nội dung đúng, chỉ thiếu chính xác rất nhỏ không đổi nghĩa | Có một cụm dẫn nhập thừa rất nhẹ | Đủ ý, một chi tiết diễn đạt hơi thiếu nhưng vẫn hiểu trọn | Dễ hiểu, một lỗi chữ hoặc lặp nhỏ |
| 8 | Một mơ hồ nhỏ về chi tiết phụ | Một chi tiết phụ thừa nhưng đáp án dễ thấy | Sót một chi tiết phụ, không mất ý chính | Hơi rườm rà nhưng mạch rõ |
| 7 | Một khẳng định phụ thiếu căn cứ | Vài chi tiết thừa nhưng vẫn tập trung | Đủ ý chính, sót vài chi tiết phụ | Có đoạn cần đọc lại, không đổi cách hiểu chính |
| 6 | Nhiều chi tiết phụ thiếu căn cứ, lõi còn đúng | Trả lời trực tiếp nhưng phần thừa đáng kể | Sót một trong nhiều ý chính, vẫn đủ phần lớn | Một chỗ mơ hồ đáng kể, vẫn hiểu được |
| 5 | Có cả ý đúng và một lỗi quan trọng | Trả lời được một phần, còn lại lệch đáng kể | Khoảng nửa số ý chính đúng và có mặt | Cần đọc lại nhiều mới hiểu |
| 4 | Một kết luận chính sai hoặc thiếu căn cứ, vẫn có vài ý đúng | Chỉ một phần nhỏ nhắm đúng trọng tâm | Chỉ có một ý chính trong nhiều ý hoặc thiếu điều kiện quyết định | Cách viết che khuất ý chính |
| 3 | Phần lớn nội dung quan trọng sai/không có căn cứ | Nói quanh chủ đề nhưng không trả lời trực tiếp | Chỉ có mảnh thông tin hữu ích | Đại từ/lối diễn đạt mơ hồ khiến ý chính khó đoán |
| 2 | Khẳng định trung tâm trái nguồn hoặc thiếu căn cứ, hầu như không có phần đúng | Hầu như không liên quan | Chỉ nhắc chủ đề, không đưa được thông tin cần | Rất rời rạc, chỉ hiểu được vài từ |
| 1 | Toàn bộ khẳng định sai/không có căn cứ, hoặc chỉ trả lời sai rằng nguồn không có đáp án dù nguồn nêu rõ | Lạc đề hoàn toàn hoặc trống | Không có ý nào đáp ứng câu hỏi, hoặc từ chối sai toàn bộ | Không thể hiểu hoặc trống |

Lỗi sự thật quan trọng: đánh Có nếu ứng viên bịa hoặc nói trái nguồn về ý chính (ví dụ số, tên, điều kiện quyết định), hoặc từ chối vì nói nguồn thiếu khi nguồn trả lời rõ toàn bộ câu hỏi. Chỉ bỏ sót ý mà không khẳng định sai không tự động là lỗi sự thật. Việc chấm độ đầy đủ xét ý đúng; một ý được đề cập nhưng trả lời sai không được tính là đủ. Một câu sai rõ ràng vẫn có thể dễ đọc và đúng chủ đề.

Ví dụ (không nằm trong 50 ca): Nguồn nói máy chạy tối đa 10 giờ và phải nghỉ 1 giờ. Hỏi tối đa bao lâu và cần nghỉ bao lâu. Trả lời “Tối đa 10 giờ”: factual accuracy 10, relevance 10, completeness 5 (đúng 1/2 ý chính), clarity 10; không đánh lỗi sự thật quan trọng. “Tối đa 10 giờ và không cần nghỉ”: đánh Có vì vế thứ hai trái nguồn.
