# RQ1: dữ liệu được tạo và kiểm tra như thế nào?

RQ1 đo khả năng tìm **đủ bằng chứng trong top 5 đoạn**, không đo câu trả lời do LLM sinh ra. Bộ v7 là benchmark chẩn đoán trên một corpus cố định, không phải tập test độc lập hoặc dữ liệu đại diện cho mọi doanh nghiệp.

| Bước | Đã ghi nhận | Giới hạn khi trình bày |
| --- | --- | --- |
| Thu thập và lọc | Thu thập trang HTML và liên kết nội bộ của website Trung Lâm. Không OCR PDF liên kết, không nhập media hay biểu mẫu. Lọc theo phạm vi nội dung doanh nghiệp, rà trùng dựa trên URL, văn bản chuẩn hóa và ghi chú duyệt. | Không phải bản sao đầy đủ của website. Ngày crawl chưa được xác minh từ metadata lưu lại. |
| Chia đoạn | 119 trang giữ lại → 619 chunk theo biên câu, tối đa 600 ký tự, không chồng lấn. | Nếu một thông tin nằm qua hai đoạn thì nhãn có thể cần cả hai. Không trộn qrels của một cách chia đoạn khác. |
| Câu hỏi và nhãn | v7 hợp nhất 346 câu v5 và 53 câu multi-chunk v6r5, tổng 399 câu và 589 cặp câu hỏi–đoạn liên quan. Một câu có thể có nhiều bộ bằng chứng thay thế; tìm đủ mọi đoạn trong ít nhất một bộ thì tính đạt. | Tài liệu public chưa đủ để xác nhận ai đã duyệt từng câu, cách giải quyết bất đồng hoặc quy trình kiểm rò rỉ theo nội dung của toàn bộ 399 câu. Không khẳng định các bước đó đã được kiểm độc lập. |
| Kiểm đúng dữ liệu | Notebook ghim dataset v7 và SHA-256 của manifest. Runner kiểm checksum từng file, số lượng, ID và quan hệ giữa corpus, câu hỏi, qrels, bộ bằng chứng trước khi chấm. | Checksum xác nhận đúng snapshot, không xác nhận câu hỏi hay nhãn đúng về nghĩa. |

Ví dụ giả lập: hỏi **bảo hành bao lâu và bắt đầu tính từ khi nào**. Nếu S1 nêu “12 tháng” còn S2 nêu “từ ngày bàn giao”, top 5 phải chứa **cả S1 lẫn S2** để đạt `full_evidence@5`. Nếu S3 tự chứa đủ cả hai ý và được gán làm bộ bằng chứng thay thế, chỉ cần có S3 cũng đạt.

## Cách tái lập

1. Xin quyền truy cập đúng gói dataset v7 riêng tư từ người quản lý đồ án. Repo public không phát hành văn bản gốc, câu hỏi thật, nhãn hay dự đoán.
2. Làm theo [hướng dẫn tái lập](../docs/CODE_GUIDE.md#tai-lap) và [notebook đã ghim mã nguồn](notebook/trunglam-rq1-expanded-eval-20261205.ipynb). Preflight phải khớp manifest, 399 câu, 619 chunk và 589 qrels trước khi chạy.
3. Giữ `run_manifest.json` và `metrics.json` cùng mã lượt chạy và phiên bản Kaggle. Đối chiếu trên đúng snapshot và cấu hình trước khi thay số trong [bảng kết quả](README.md#kết-quả-đã-kiểm-kaggle-cpu-v25-fp32).

Nguồn: [Data Card](../shared/dataset-package/DATA_CARD.md), [mô tả gói dữ liệu](../shared/dataset-package/README.md) và [giao thức RQ1](README.md).
