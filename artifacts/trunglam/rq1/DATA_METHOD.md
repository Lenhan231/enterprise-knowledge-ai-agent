# RQ1: dữ liệu được tạo và kiểm tra như thế nào?

RQ1 đo khả năng tìm **đủ bằng chứng trong top 5 đoạn**, không đo câu trả lời do LLM sinh ra. Đây là benchmark chẩn đoán trên một kho văn bản cố định, không phải tập test độc lập hay dữ liệu đại diện cho mọi doanh nghiệp.

Dữ liệu nằm ở dataset Kaggle [`ltrngnhn/trunglam-rq1-eval-20261205`](https://www.kaggle.com/datasets/ltrngnhn/trunglam-rq1-eval-20261205) (v8, bốn file). Repo này chỉ chứa code và tài liệu.

## Kho văn bản

1. **Thu thập:** bắt đầu từ `sitemap.xml` của website trunglam.vn và các liên kết HTML cùng máy chủ. Hồ sơ không giữ thời điểm crawl; crawl dừng khi thu hẹp phạm vi sang nội dung doanh nghiệp nên không phải bản lưu đầy đủ của website.
2. **Chọn trang:** trong 5.495 URL ghi nhận, giữ 119 trang.
3. **Trích văn bản:** lấy thân bài từ HTML đã lưu, bỏ phần lặp của giao diện. Không xử lý PDF, ảnh, biểu mẫu, không OCR.
4. **Cắt đoạn:** theo câu, tối đa 600 ký tự, không chồng lấn, được 619 đoạn.

| Nhóm nội dung | company | contact | processes | projects | recruitment | services |
|---|---:|---:|---:|---:|---:|---:|
| Số trang | 15 | 1 | 11 | 61 | 10 | 21 |
| Số đoạn | 89 | 1 | 123 | 199 | 43 | 164 |

Mục tiêu là kho tri thức **về chính doanh nghiệp**, nên chỉ giữ trang có nội dung riêng của Trung Lâm thuộc sáu nhóm trên. Phần lớn website là bài viết chung về ngành thép.

| Lý do loại | Số URL |
|---|---:|
| Bài về vật liệu hoặc tin chung, không có thông tin riêng về công ty | 1.688 |
| Tin thị trường và ngành thép | 1.481 |
| Không còn nội dung sau khi trích xuất | 1.356 |
| Trang danh mục, điều hướng | 556 |
| Lỗi HTTP hoặc chuyển hướng bị loại | 201 |
| Loại ở bước rà nội dung | 67 |
| Trùng nội dung với trang đã giữ | 27 |
| **Tổng loại** | **5.376** |

## Câu hỏi và nhãn

- **Bộ v5 (346 câu).** Từ 447 câu, duyệt giữ 444 và loại 3 (2026-12-05). 350 câu thuộc nhánh truy hồi, 94 câu kiểm khả năng trả lời được tách riêng. Bốn câu truy hồi bị loại khỏi chấm vì bằng chứng chưa rõ hoặc ngoài phạm vi.
- **Bộ multi-chunk v6r5 (53 câu).** Claude (LLM) soạn 103 câu ứng viên từ các đoạn nguồn; qua các vòng rà có model hỗ trợ, số câu còn 90, 71, 67, 54 rồi 53.
- **Nhãn.** Mỗi câu có một hoặc nhiều bộ bằng chứng đủ: các đoạn trong cùng bộ là AND, các bộ thay thế nhau là OR. Qrels là hợp các đoạn trong những bộ đó.

Ví dụ giả lập: hỏi **bảo hành bao lâu và tính từ khi nào**. Nếu S1 nêu “12 tháng” còn S2 nêu “từ ngày bàn giao”, top 5 phải chứa **cả S1 lẫn S2**. Nếu S3 tự chứa đủ cả hai ý và được gán làm bộ thay thế, chỉ cần S3.

## Kiểm lại nhãn (2026-12-08 và 2026-12-09)

Ba người chấm độc lập cùng 60 câu ngoài tập test (20 multi-chunk, 40 v5), mỗi câu chọn giữ, sửa hoặc bỏ. Hai người là bên ngoài đề tài, người còn lại là người thực hiện đề tài.

| Cặp | Đồng ý (giữ / cần sửa) | Cohen's kappa |
|---|---:|---:|
| Người 1 – người thực hiện | 81,7% | 0,175 |
| Người 1 – người 3 | 95,0% | 0,640 |
| Người thực hiện – người 3 | 86,7% | 0,368 |
| **Cả ba (Fleiss)** | **87,8%** | **0,353** |

Kappa 3 lớp (giữ / sửa / bỏ) của cả ba người là 0,305. Mức 0,35 là thấp đến vừa: các người chấm chưa thống nhất câu nào cần sửa. Một phần do đa số câu được giữ nên đồng ý ngẫu nhiên vốn cao, nên không được trình bày tỷ lệ đồng ý như bằng chứng nhãn đã tin cậy.

- **Bốn câu được từ hai người trở lên đánh dấu** đều đã được sửa ở v8. Đây là chỗ các đánh giá độc lập trùng nhau.
- Người thực hiện đề tài đã thấy ghi chú rà trước đó ở 5 trong 60 câu trước khi chấm.
- Mẫu 60 câu chỉ phản ánh phần ngoài tập test và chưa chứng minh chất lượng của cả 399 câu.

Sau kiểm, v8 viết lại 8 câu hỏi cho rõ; đoạn văn, nhãn và tập test giữ nguyên. Các câu mà chỉ một người đánh dấu không sửa thêm.

## Giới hạn

- **Một website, một công ty.** Đây là benchmark chẩn đoán, không đại diện cho các miền dữ liệu khác. Bộ Zalo là phép kiểm chéo duy nhất ngoài Trung Lâm.
- **Không có tập dev và test riêng cho RQ1.** Mọi số đo trên cùng 399 câu; các tham số (số ứng viên 20 và 30, RRF k = 60) không được chọn trên tập dev nào.
- **Phương pháp được chọn cho RQ3 (phương pháp thứ 7) được thêm sau khi đã thấy kết quả sáu phương pháp đầu**, vì khớp sơ đồ hệ thống. Nó hơn hạng hai 1 câu, không có ý nghĩa thống kê, nên đọc là ngang nhóm đầu. Chi tiết ở [README](README.md#các-tham-số-chính).
- **Chỉ ba người chấm nhãn trên 60 câu, kappa Fleiss 0,35 (thấp đến vừa).** Mẫu 60 câu chưa chứng minh chất lượng của cả 399 câu (xem mục kiểm nhãn ở trên).
- **Kết luận về dense chỉ đúng với encoder MiniLM đã dùng.** Bảy phương pháp đóng băng chỉ dùng MiniLM. Phần thăm dò ngoài đóng băng với bge-m3 và multilingual-e5-base cho dense mạnh hơn rõ nhưng đầu bảng vẫn quanh 85%; phần đó chỉ chạy trên Trung Lâm, chưa chạy trên Zalo ([kết quả](README.md#thay-encoder-lớn-hơn-thăm-dò)).
- **Kết quả Zalo do một người chạy hai lần** (giống hệt nhau); chưa có người ngoài chạy lại. Kết quả Trung Lâm đã được một người kiểm độc lập chạy lại trên máy sạch và trùng từng chữ số.

- **Tập test 72 câu của RQ2/RQ3 nằm trong 399 câu RQ1** (cả 72 thuộc bộ v5), nên câu hỏi và nhãn bằng chứng của chúng đã công khai cùng dataset RQ1. Phần giữ riêng chỉ là đáp án tham chiếu và danh sách ID. RQ1 không huấn luyện nên không bị ảnh hưởng, nhưng không được gọi 72 câu này là "chưa ai thấy".
- Tập test 72 câu đã được người phụ trách chấm đủ (2026-12-09): 67 giữ, 4 sửa, 1 bỏ. Các câu sửa và bỏ vẫn nằm trong tập test vì chúng đã được dùng ở các lượt chạy đã đóng băng.
- Hồ sơ không đủ để xác nhận ai đã duyệt từng câu trong cả 399 câu, cách giải quyết bất đồng, hay đã kiểm rò rỉ theo nội dung.
- Phương pháp truy hồi chỉ đọc nội dung đoạn, không đọc tiêu đề trang. Câu nhắc thông tin chỉ có trong tiêu đề sẽ khó hơn.
- Đoạn không có nhãn là chưa đánh giá, không phải chắc chắn không liên quan.
- Thông tin chỉ có trong ảnh hoặc tệp đính kèm không nằm trong kho. Kho còn một số nội dung lặp hoặc gần lặp.
- **Quyền sử dụng dữ liệu:** văn bản công khai trên website không tự cấp quyền phân phối lại. Dataset Kaggle để giấy phép `other` không kèm điều khoản, và Trung Lâm là công ty do mentor của đề tài giới thiệu; hồ sơ không có văn bản cho phép phân phối lại dữ liệu. Kho được crawl từ `trunglam.vn`; hồ sơ không giữ ngày crawl. Kiểm ngày 2026-12-10: site không có `robots.txt` (trả về 404) và thẻ meta `robots` là `index, follow`, nên không có lệnh cấm crawl.
- **Thông tin cá nhân trong kho:** các đoạn có thông tin liên hệ do chính công ty đăng: email ở 17 đoạn (8 địa chỉ, 7 là `@trunglam.vn`, 1 là Gmail), số điện thoại ở ít nhất 18 đoạn, tên kèm chức danh ở khoảng 10 đoạn (ví dụ tin tuyển dụng). Không có mã số thuế hay CCCD. Câu hỏi không chứa email, số điện thoại hay tên người.
- **Câu hỏi trùng chữ với đoạn đáp án:** trung bình 66% từ trong câu hỏi có mặt trong bộ bằng chứng đúng (65% bộ v5, 70% bộ multichunk), so với 19% nếu ghép với một đoạn ngẫu nhiên; 17% câu có từ 80% từ trở lên nằm trong bằng chứng. Điều này có lợi cho BM25 và TF-IDF, nên bộ Zalo (nhãn do người khác làm) mới là phép kiểm chéo cho hạn chế này.
- **Đoạn trùng y hệt:** 33 nhóm, tổng 71 đoạn có cùng nội dung. Ở 16 câu, đoạn đáp án có bản sao y hệt không được gán nhãn, nên truy hồi trúng bản sao vẫn bị tính trượt. Tính thử với đoạn trùng được coi là đúng, kết quả chỉ đổi 1 câu ở hai phương pháp và không đổi thứ hạng (xem [phân tích bổ sung](README.md#phân-tích-bổ-sung-ngoài-phần-đóng-băng)).
- **Ai soạn bộ v5 (346 câu):** do Codex ("Sol 6.2", theo lời người phụ trách đề tài) soạn; hồ sơ trong repo không ghi riêng từng câu. Bộ multichunk (53 câu) do Claude soạn 103 câu rồi rà còn 53.
- **Recall@5 và nDCG@5** coi mọi đoạn của mọi bộ bằng chứng thay thế là liên quan, nên câu có bộ thay thế không thể đạt 1,0; chỉ số chính `full_evidence@5` không bị ảnh hưởng.

## Vì sao đo thêm trên bộ public Zalo Legal

Ghi ngày 2026-12-09, **trước khi có kết quả Zalo**. Việc chọn thêm bộ này diễn ra sau khi đã biết kết quả Trung Lâm.

**Câu hỏi cần trả lời:** thứ hạng bảy phương pháp thấy trên Trung Lâm có giữ nguyên trên dữ liệu không do đề tài tạo ra không? Bộ Trung Lâm chỉ có một công ty, câu hỏi do đề tài soạn (một phần bằng LLM) và độ đồng thuận khi rà nhãn thấp.

**Vì sao là [Zalo Legal](https://huggingface.co/datasets/GreenNode/zalo-ai-legal-text-retrieval-vn):** tiếng Việt, public, nhãn do người gán (theo trang dataset), có sẵn câu hỏi và nhãn truy hồi, đề tài không tham gia soạn. Đây là văn bản luật, khác miền với website doanh nghiệp, và không phải kết quả của một cuộc khảo sát đầy đủ các bộ public.

**Dự đoán rút từ Trung Lâm, có thể sai:**

1. BM25 và TF-IDF đạt cao hơn dense.
2. Hai cấu hình có rerank nằm trong nhóm đầu.
3. Trộn thêm dense bằng RRF (không rerank) không vượt được phương pháp từ vựng tốt nhất.

**Cách dùng kết quả:** cùng code, cùng tham số, cùng metric `full_evidence@5` và McNemar–Holm. Báo cáo bảng riêng, không gộp điểm với Trung Lâm. Không chỉnh tham số theo kết quả Zalo và không đổi phương pháp đã chọn cho RQ3. Dự đoán nào sai thì báo cáo là kết luận Trung Lâm không giữ được trên miền khác.

**Giới hạn khi so:** tiêu đề điều luật được ghép vào nội dung, còn Trung Lâm không đọc tiêu đề. Gần như mỗi câu chỉ có một điều luật đúng nên không kiểm được multi-chunk. Khoảng 1/4 điều luật dài hơn giới hạn đầu vào của model neural, trong khi BM25 và TF-IDF đọc cả bài, nên có lợi cho phương pháp từ vựng; điều này ảnh hưởng đến cách hiểu dự đoán 1.

**Kết quả đối chiếu với dự đoán** (2026-12-09, lượt chạy đầu và lượt chạy lại cho kết quả giống hệt; bảng đầy đủ trong [README](README.md#kiểm-chéo-trên-bộ-public-zalo-legal)):

1. BM25 và TF-IDF cao hơn dense: **đúng** (75,6% và 56,1% so với 19,4%).
2. Hai cấu hình rerank nằm trong nhóm đầu: **đúng một nửa.** Cấu hình hybrid đứng nhất, TF-IDF + rerank đứng thứ ba và thua BM25.
3. Trộn thêm dense bằng RRF không vượt phương pháp từ vựng tốt nhất: **đúng** (36,0% và 53,0% so với 75,6%).

Dòng dense thấp hơn nhiều so với các model embedding đã công bố trên cùng bộ dữ liệu, nên kết luận về dense chỉ áp dụng cho model nhỏ đã chọn.
