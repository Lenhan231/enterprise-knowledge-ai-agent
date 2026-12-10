# RQ2 — Nhật ký kết quả và quyết định (dùng để viết báo cáo)

File này ghi những gì **đã chạy và đã đo được**, kèm bằng chứng. Mọi con số đều lấy từ đầu ra thật. Phần chưa có kết quả được ghi là chưa có. Cập nhật lần cuối: 2026-12-10.

**Kết quả cuối ở mục 4.** Tóm tắt và cách chạy ở [README.md](README.md).

| Mục | Nội dung |
|---|---|
| 1 | Các lượt chạy: commit, kernel Kaggle, trạng thái |
| 2 | Lô thử judge theo tầng (24 ca) |
| 3 | Kết quả trên validation 46 câu: Qwen và Llama, ba seed, few-shot, phân tích lỗi |
| 4 | **Kết quả cuối trên bộ test 81 câu**, chạm trần, khác biệt nhỏ nhất phát hiện được, phong cách trả lời |
| 5 | Kiểm tra bổ sung: judge so với người, kiểm tra có nguồn, so sánh cặp, UIT-ViQuAD 2.0 |
| 6 | Tokenizer và context window |
| 7 | Quyết định và lý do |
| 8 | Việc còn lại và hướng mở rộng |

## 1. Các lượt chạy

| Lượt | Model | Seed | Commit code | Kernel Kaggle (`letrongnhan`) | Trạng thái |
|---|---|---|---|---|---|
| Base trả lời validation (dùng cho lô thử judge) | Qwen3.5-4B | — | `a8ab9fe1` | `rq2-base-answers-on-validation` | Xong |
| Base trả lời validation | Qwen3.5-2B | — | `6348b418` | `rq2-qwen2b-base-vs-sft` (bước Base) | Xong |
| LoRA + Fine-tuned trả lời validation | Qwen3.5-2B | 42 | `2f7767ae` | `rq2-sft-qwen2b-seed42` (tác giả chạy tương tác) | Xong |
| Judge lô thử, 24 ca | 3 judge | — | `65165877`→`6324a2ca` | `rq2-judge-pilot` | Xong |
| Judge Base 2B + Fine-tuned 2B, 92 ca | 3 judge | — | `1afce8d1` | `rq2-judge-qwen2b-seed42` (tác giả chạy tương tác) | Xong; 3 người đã chấm 23 ca |
| LoRA + Fine-tuned | Llama-3.2-3B (bản sao `unsloth`) | 42 | `295ced55` | `rq2-sft-llama3b-seed42` (tác giả chạy tương tác) | Xong |
| LoRA + Fine-tuned | Qwen3.5-2B | 43 | `295ced55` | `rq2-sft-qwen2b-seed43` (tác giả chạy tương tác; adapter không lưu) | Xong |
| LoRA + Fine-tuned | Qwen3.5-2B | 44 | `295ced55` | `rq2-sft-qwen2b-seed44` (chạy nền; adapter lưu ở output kernel) | Xong |
| Base + few-shot | Qwen3.5-2B | — | `4697597f` | `rq2-fewshot-qwen2b` | Xong |
| Base + few-shot | Llama-3.2-3B | — | `17946add` | `rq2-fewshot-llama3b` (bản 2; bản 1 hết bộ nhớ GPU) | Xong |
| Base trả lời validation | Llama-3.2-3B | — | `4697597f` | `rq2-base-llama3b` | Xong |
| Judge few-shot Qwen + Base, Fine-tuned, few-shot Llama, 184 ca | 3 judge | — | `1afce8d1` | `rq2-judge-dot2` (tác giả chạy tương tác) | Xong; 3 người đã chấm 33 ca |
| Kiểm tra công khai UIT-ViQuAD 2.0 | Qwen3.5-2B Base và Fine-tuned seed 44 | — | `21a87c7e` | `rq2-viquad-qwen2b` | Xong |
| LoRA + Fine-tuned | Llama-3.2-3B | 43 | `295ced55` | `rq2-sft-llama3b-seed43` (chạy nền) | Xong |
| LoRA + Fine-tuned | Llama-3.2-3B | 44 | `295ced55` | `rq2-sft-llama3b-seed44` (chạy nền; adapter dùng cho ViQuAD và test) | Xong |
| Kiểm tra công khai UIT-ViQuAD 2.0 | Llama-3.2-3B Base và Fine-tuned seed 44 | — | `21a87c7e` | `rq2-viquad-llama3b` | Xong |
| Trả lời bộ test đóng băng (81 câu) | Qwen3.5-2B và Llama-3.2-3B: Base, few-shot, Fine-tuned seed 44 | 44 | `03ff1970` | `rq2-test-{qwen2b,llama3b}-{base,fewshot,ft44}` (6 kernel chạy nền) | Xong |
| Judge test, 2 × 243 ca | 3 judge | — | `1afce8d1` | `rq2-judge-test-qwen`, `rq2-judge-test-llama` (chạy nền) | Xong; 3 người đã chấm 97 ca (đợt 3) |

Code train của seed 43 và 44 trùng với seed 42 (commit `295ced55` chỉ thêm log). Chỉ seed khác nhau. Phiên chạy tương tác trên Kaggle không giữ file đầu ra; file được tải tay ngay sau khi chạy. Kiểm tra ViQuAD dùng adapter seed 44 vì chỉ lượt chạy nền giữ lại adapter. Few-shot Llama bản 1 hết bộ nhớ trên một GPU T4 khi đọc prompt dài khoảng 5.000 token. Commit `17946add` chỉ đổi cách nạp model ở chế độ few-shot sang chia lớp ra cả hai GPU, không đổi prompt hay cách sinh.

## 2. Lô thử chấm theo tầng (24 ca, câu trả lời của Base 4B)

**Mục đích:** chọn giữa "Gemma chấm một mình" và "chấm theo tầng" trước khi chấm đầu ra thật.

**Nhãn người.** Ba người chấm độc lập, không biết model nào trả lời và không thấy điểm máy.

| Tiêu chí | Cả ba cùng điểm | Fleiss kappa |
|---|---|---|
| Độ đúng | 20/24 | 0,19 |
| Liên quan | 19/24 | 0,46 |
| Đủ ý | 21/24 | 0,21 |
| Rõ ràng | 18/24 | 0,31 |

- Kappa thấp dù đồng thuận cao vì gần như mọi ô đều là 2. Đây là hiện tượng kappa bị kéo xuống khi các nhãn phân bố lệch hẳn về một giá trị, cần báo cả hai con số.
- Nhãn cuối lấy theo đa số. Ô duy nhất không có đa số là **P13 độ đúng** (ba điểm 1/0/2). Tác giả luận văn quyết **0**, và đổi luôn "đủ ý" của P13 thành 0 cho nhất quán. Lý do: model từ chối một câu hỏi trả lời được. Model có nêu đúng con số nhưng gán chúng cho một công trình khác (nhà kho), nên kết luận cuối là "không có thông tin".
- Một người chấm ban đầu cho P13 độ đúng 2 vì đọc lướt câu trả lời dài. Đây là ví dụ cho thấy cần nhiều người chấm, và cần luật "0 so với 2 ở độ đúng thì phải chuyển cho người chấm".
- Một bản chấm bằng ChatGPT chỉ được giữ để đối chiếu, **không** tính là nhãn người.

**Judge** (phiên bản ghim):
- Gemma SEA-LION v3 9B IT `c519e6d7`
- Ministral 3 8B Instruct 2512 BF16 `fb3313d2`
- Llama SEA-LION v3 8B IT `8c47429f`

Cả 3 × 24 đầu ra đều là JSON hợp lệ.

| | Gemma một mình | Chấm theo tầng |
|---|---|---|
| Lỗi nặng bị lọt (người 0, máy 2) | 1 (P13) | 0 |
| Số lần gọi judge | 24 | 34 |
| Ca chuyển người | 0 | 5 (21%) |
| Khớp người: độ đúng / liên quan / đủ ý / rõ ràng | 21 / 22 / 18 / 22 | 21 / 22 / 19 / 22 |

- Ở P13 Gemma cho độ đúng 2, Ministral cho 0, nên ca này được chuyển người chấm.
- P21 (người cho 1, cả ba judge cho 2) là lỗi nhẹ bị lọt.
- **Quyết định:** dùng chấm theo tầng cho lượt chính, rà ngẫu nhiên 20% số ca Gemma cho 2/2/2/2 (seed 42).
- **Giới hạn:** chỉ có 24 ca và 1 lỗi nặng, nên lô thử chỉ đủ để chọn quy trình, không đo được độ chính xác của judge. Lần chọn judge trước không ghi phiên bản của hai model SEA-LION, nên phiên bản ghim ở đây có thể khác lần đó.

## 3. Kết quả trên validation (46 câu)

### 3.1. Qwen3.5-2B: Base so với Fine-tuned seed 42, các số đo không cần judge (46 câu validation)

| | Base | Fine-tuned |
|---|---|---|
| Độ dài trung bình (ký tự, đã bỏ `[S#]`) | 468 | 86 |
| Câu có chuỗi từ chối chuẩn | 5 | 6 |
| Từ chối sai câu trả lời được | 2 (`tl-audit-q033`, `tl3k-q137`) | 2 (`tlr1_q04`, `tl3k-q137`) |
| Câu không trả lời được nhưng model vẫn trả lời (5 câu cần từ chối) | 2 (`tl3k-v2-boundary-091`, `-092`)¹ | 1 (`tl3k-v2-boundary-092`)¹ |
| Có `[S#]` trên các câu không từ chối | 40/41 | 40/40 |
| Trích ít nhất một đoạn nguồn chuẩn (câu trả lời được, không từ chối) | 36/39 | 37/39 |
| Câu từ chối có kèm `[S#]` | 4/5 | 0/6 |
| Câu chạm trần 288 token đầu ra | 2 (`tlr1_q04`, `tl-mev-030`) | 0 (dài nhất 86 token) |

¹ Đếm bằng cách tìm chuỗi từ chối chuẩn. Model có thể đã từ chối bằng câu chữ khác (lô thử có một ca như vậy), nên số này cần kiểm lại bằng judge hoặc người chấm.

- Fine-tuned ngắn hơn Base khoảng 5 lần. Đây là lý do có đối chứng few-shot ở bước 3 của README.
- Tỉ lệ có trích dẫn tính chung cả câu từ chối thì Fine-tuned thấp hơn (40/46 so với 44/46). Nhưng cả 6 câu không có `[S#]` đều là câu từ chối, và đáp án chuẩn của cả 5 câu cần từ chối cũng không có `[S#]`. Vì vậy báo cáo tách riêng: tỉ lệ có trích dẫn trên các câu có trả lời, và tỉ lệ trích đúng đoạn nguồn chuẩn.
- Base có một trích dẫn sai định dạng (`[1]` thay vì `[S1]`, câu `tl1000-q021`), và production sẽ chặn câu này.
- Cờ `refused` trong đầu ra chỉ bằng true khi câu trả lời **trùng y hệt** câu từ chối, nên đếm thiếu các câu Base từ chối rồi giải thích thêm. Các số ở bảng trên dùng cách tìm chuỗi từ chối trong câu trả lời.
- Điểm bốn tiêu chí ở mục 3.4.

### 3.2. Ổn định qua ba seed (Fine-tuned Qwen3.5-2B)

| | Seed 42 | Seed 43 | Seed 44 |
|---|---|---|---|
| Loss trung bình epoch 1 / 2 / 3 | chưa ghi (lượt chạy trước khi có log) | 0,693 / 0,469 / 0,385 | 0,666 / 0,470 / 0,378 |
| Thời gian train | — | 28,1 phút | 27,6 phút |
| Độ dài trung bình (ký tự) | 86 | 80 | 80 |
| Từ chối sai câu trả lời được | 2 | 1 (`tlr1_q04`) | 0 |
| Câu cần từ chối nhưng vẫn trả lời | 1 | 1 | 1 |
| Có `[S#]` trên các câu không từ chối | 40/40 | 41/41 | 42/42 |
| Trích đúng đoạn nguồn chuẩn | 37 | 37 | 37 |

Cả ba seed đều trả lời câu `tl3k-v2-boundary-092` thay vì từ chối. Câu trả lời của seed 42 và seed 43 trùng nguyên văn 19/46 câu: câu chữ khác nhau, hành vi giữ nguyên.

### 3.3. Đối chứng Base + few-shot (Qwen3.5-2B, 46 câu)

| | Base | Base + few-shot | Fine-tuned seed 42 |
|---|---|---|---|
| Độ dài trung bình (ký tự) | 468 | 228 | 86 |
| Từ chối sai câu trả lời được | 2 | 3 (`tl3k-q088`, `tl3k-q137`, `tls_q062`) | 2 |
| Câu cần từ chối nhưng vẫn trả lời | 2 | 0 | 1 |
| Có `[S#]` trên các câu không từ chối | 40/41 | 38/38 | 40/40 |
| Trích đúng đoạn nguồn chuẩn | 36 | 38 | 37 |

Ba ví dụ few-shot đã giúp Base ngắn đi một nửa và từ chối đúng cả 5 câu cần từ chối, nhưng lại từ chối nhầm nhiều câu trả lời được hơn. Fine-tuned vẫn ngắn hơn few-shot khoảng 2,7 lần. Điểm judge máy ở mục 3.6.

### 3.4. Điểm bốn tiêu chí: Qwen3.5-2B Base so với Fine-tuned seed 42 (46 câu, điểm cuối)

**Cách tính điểm cuối.**
- 23 ca được chuyển cho người chấm (Base 12, Fine-tuned 11). Trong đó 9 ca bị cờ và 14 ca là rà ngẫu nhiên 20%. Ba người chấm mù cả 23 ca, điểm cuối mỗi tiêu chí là điểm đa số (trung vị của ba điểm).
- Các ca còn lại lấy điểm judge theo tầng.
- Sau cùng áp luật từ chối sai (mục 7): câu trả lời được mà model từ chối thì độ đúng = 0, đủ ý = 0.

| | Độ đúng | Liên quan | Đủ ý | Rõ ràng |
|---|---|---|---|---|
| Base | 1,74 | 1,93 | 1,70 | 1,89 |
| Fine-tuned | 1,76 | 1,89 | 1,74 | 1,96 |
| Chênh lệch (CI 95%, bootstrap 2.000 lần) | +0,02 (−0,22..0,26) | −0,04 (−0,20..0,09) | +0,04 (−0,20..0,28) | +0,07 (−0,04..0,20) |
| Thắng / thua, sign test p | 6/5, 1,0 | 3/3, 1,0 | 6/4, 0,75 | 4/2, 0,69 |

- **Không có khác biệt có ý nghĩa** ở tiêu chí nào: mọi khoảng tin cậy đều chứa 0.
- **Bản bỏ 2 câu Base chạm trần 288 token** (`tlr1_q04`, `tl-mev-030`, còn 44 câu) cho kết luận không đổi. Độ đúng +0,05 (−0,21..0,27), đủ ý +0,07 (−0,16..0,30).
- Ở nhóm 5 câu cần từ chối, Fine-tuned chỉ thua đúng một câu là `tl3k-v2-boundary-092`. Mọi model và mọi seed đều trả lời câu này. Đã đối chiếu đoạn nguồn: không đoạn nào nêu mác thép của xà gồ, nên đáp án chuẩn "không đủ thông tin" là đúng, và các model đều sai.
- **Người chấm:** cả ba cùng điểm ở 19 / 15 / 15 / 13 trên 23 ca (độ đúng / liên quan / đủ ý / rõ ràng).
- **Kiểm judge ở các ca được 2/2/2/2:** trong 14 ca rà ngẫu nhiên, người chấm đồng ý với judge 13 / 14 / 13 / 14 ca. Ca duy nhất lệch là `tl1000-q021` của Base, người cho độ đúng 1 và đủ ý 1.
- **Kết luận cho Qwen3.5-2B:** fine-tune không làm câu trả lời đúng hơn hay đủ ý hơn khi đã có sẵn ngữ cảnh chuẩn. Thay đổi thấy được là câu trả lời ngắn hơn khoảng 5 lần (mục 3.1).

### 3.5. Phân tích lỗi định tính của Fine-tuned (46 câu validation)

Bot RAG tự đọc từng câu trả lời của Fine-tuned Qwen seed 42 và Fine-tuned Llama seed 42, so với đáp án chuẩn. Đây là phân tích định tính để giải thích con số, **không** phải nhãn người chấm và không đưa vào điểm. Tác giả luận văn khi chấm mù cũng nhận ra câu trả lời của Fine-tuned "cụt và ngơ".

**Ba kiểu vấn đề (Qwen; Llama tương tự):**

| Kiểu | Ví dụ |
|---|---|
| Trả lời cộc lốc, không thành câu, không có chủ ngữ | `tl-mev-003`: "Phó Giám Đốc. Bản ghi nhớ hợp tác về kế hoạch dài hạn."; `tl3k-q087`: "Điện và nước." |
| Chép nguyên văn nguồn, chép cả lỗi chính tả của trang web | `tls_q062`: "Thì công móng…"; `tl3k-q136`: "khoảng cách giữ các cột"; `tl-mev-025`: "chi tiết cầu tạo" |
| Sai hoặc thiếu ý (khoảng 10/46 câu) | Từ chối sai: `tlr1_q04`, `tl3k-q137`. Sai bản vẽ: `tl3k-v2-q162`. Trả lời rỗng: `tls_q129` "Bài viết nêu chi tiết cửa thoát hiểm…". Lạc đề: `tls_q069`, `tls_q063`. Bỏ qua chữ "ngoài" trong câu hỏi: `tls_q068`. Thiếu một nửa: `tlr1_q05`, `tls_q130` |

Llama có câu còn cụt hơn, ví dụ `tls_q070` chỉ ghi "22-11-2016." và thiếu ngày cấp ISO.

**Vì sao điểm bốn tiêu chí không phản ánh điều này:**
- **Model học đúng văn phong của dữ liệu.** Đáp án chuẩn ở train dài trung bình 91 ký tự (49/231 câu dưới 40 ký tự). Fine-tuned Qwen dài trung bình 86 ký tự.
- **Judge so với đáp án chuẩn, mà đáp án chuẩn cũng ngắn.** Câu cộc lốc nhưng đúng ý vẫn được 2.
- **Thang 0/1/2 (đúng, liên quan, đủ ý, rõ ràng) không có tiêu chí cho độ tự nhiên hay giọng văn.** Câu ngắn còn dễ được điểm "rõ ràng" cao.
- **Phiếu chấm đợt 1 của tác giả** (23 ca chuyển người, Base 12 / Fine-tuned 11): rõ ràng Base 1,42, Fine-tuned 1,91; đủ ý Base 1,50, Fine-tuned 1,36. Câu ngắn dễ đọc hơn nhưng thiếu ý hơn.

**Đo văn phong bằng chỉ số tự động** (`evaluation/style_metrics.py`).
- Chỉ tính các câu có trả lời, bỏ câu từ chối và bỏ `[S#]`.
- "Chép nguyên văn" là tỉ lệ cụm 4 từ liền nhau của câu trả lời có mặt y nguyên trong đoạn nguồn chuẩn.

| | Số câu | Số từ trung bình | Tỉ lệ chép nguyên văn (cụm 4 từ) | Câu ≤ 6 từ |
|---|---|---|---|---|
| Đáp án chuẩn | 41 | 20,1 | 0,40 | 3 |
| Qwen Base | 41 | 98,8 | 0,35 | 0 |
| Qwen few-shot | 38 | 44,1 | 0,35 | 0 |
| **Qwen Fine-tuned** | 40 | 19,1 | **0,71** | 4 |
| Llama Base | 35 | 94,3 | 0,32 | 0 |
| Llama few-shot | 28 | 27,5 | 0,52 | 1 |
| **Llama Fine-tuned** | 40 | 17,9 | **0,61** | **8** |

- Fine-tuned dài ngang đáp án chuẩn, nhưng chép nguyên văn nguồn gần gấp đôi (0,71 và 0,61 so với 0,40). Điều này giải thích vì sao nó chép cả lỗi chính tả của trang web: model học "độ ngắn" của đáp án, nhưng thay vì diễn đạt lại thì nó cắt nguyên cụm từ nguồn.
- Llama Fine-tuned có 8/40 câu cộc lốc, chỉ 6 từ trở xuống.
- Đây là số đo bổ sung cho thang bốn tiêu chí. Nó không thay cho việc người đọc đánh giá độ tự nhiên.

**Quyết định về thang chấm (2026-12-10):** giữ thang bốn tiêu chí cho đến hết RQ2.
- Lúc đó đợt 1 đã có đủ phiếu của 3 người và đợt 2 đã có phiếu của tác giả. Đổi thang giữa chừng thì phải chấm lại toàn bộ.
- Văn phong được báo cáo bằng chỉ số tự động ở trên và bằng bảng phân tích lỗi.
- Nếu còn thời gian: làm bài so sánh theo cặp. 3 người chấm mù khoảng 20 cặp câu trả lời Base và Fine-tuned, chọn câu mình thích hơn nếu là người dùng.

**Quyết định:** không fine-tune lại (2026-12-10).
- Sửa dựa trên những gì đã thấy ở validation rồi đo lại trên chính validation là tự khớp vào validation.
- Nguyên nhân gốc là văn phong của đáp án trong dữ liệu train, không phải siêu tham số. Muốn sửa phải viết lại 231 đáp án train và chạy lại toàn bộ.
- Báo cáo nêu đây là phát hiện và là giới hạn:
  - Fine-tune bắt chước cả ưu lẫn nhược điểm của dữ liệu: gọn, nhưng cộc lốc và chép lỗi nguồn.
  - Thang chấm hiện tại không đo được độ tự nhiên của câu trả lời.
- Hướng làm tiếp đề xuất: viết lại đáp án train thành câu đầy đủ theo quy tắc rõ ràng, train bản v2, chỉ so trên test.

### 3.6. Llama-3.2-3B: Base, few-shot và Fine-tuned seed 42 (46 câu)

Loss trung bình epoch 1 / 2 / 3 là 0,700 / 0,455 / 0,320. Train mất 44,7 phút.

| | Base | Base + few-shot | Fine-tuned seed 42 |
|---|---|---|---|
| Độ dài trung bình (ký tự) | 500 | 110 | 81 |
| Từ chối sai câu trả lời được (41 câu) | 7 | **14** | 2 (`tl3k-q137`, `tl3k-v2-q162`) |
| Câu cần từ chối nhưng vẫn trả lời | 1 (`-092`) | 1 (`-092`) | 1 (`-092`) |
| Có `[S#]` trên các câu không từ chối | 30/35 | 27/28 | 40/40 |
| Trích đúng đoạn nguồn chuẩn | 26 | 22 | 36 |
| Câu từ chối có kèm `[S#]` | 8/11 | 0/18 | 0/6 |

Điểm judge **máy** (độ đúng / đủ ý) đã áp luật từ chối sai, chưa thay điểm người cho các ca chuyển người. Ca chuyển người không được tính.

| | Base | Base + few-shot | Fine-tuned |
|---|---|---|---|
| Qwen3.5-2B | 1,84 / 1,77 | 1,78 / 1,80 | 1,80 / 1,78 |
| Llama-3.2-3B | 1,61 / 1,59 | 1,36 / 1,33 | 1,84 / 1,74 |

- **Với Llama, fine-tune hơn rõ cả Base lẫn few-shot:** ít từ chối sai, trích dẫn đầy đủ, trích đúng nguồn nhiều nhất. Với Qwen, ba cách gần ngang nhau.
- **Few-shot làm Llama từ chối quá mức** (14/41 câu trả lời được). Có lẽ model bắt chước ví dụ từ chối nằm trong ba ví dụ mẫu. Qwen dùng cùng ba ví dụ chỉ từ chối sai 3 câu.
- Kết luận cuối cùng của RQ2 lấy từ bộ test, xem mục 4. Trên test, Llama Fine-tuned không còn hơn Base một cách có ý nghĩa.

**Điểm cuối sau khi người chấm đợt 2 (33 ca `S01`–`S33`, 3 người).** Ca chuyển người lấy trung vị của 3 người cho cả 4 tiêu chí, rồi áp luật từ chối sai. Bản phiếu đầu tiên An nộp có dùng AI hỗ trợ nên bị loại. Kết quả dùng bản An tự chấm lại; điểm 33 ca của An giữa hai bản giống hệt nhau. Ba người cùng điểm: đúng 27/33, liên quan 27/33, đủ 28/33, rõ 30/33. File: `final-scores.json` của đợt 2 (bản nháp riêng, không đăng).

| Độ đúng / liên quan / đủ / rõ (46 câu) | Base | Base + few-shot | Fine-tuned |
|---|---|---|---|
| Qwen3.5-2B | 1,74 / 1,93 / 1,70 / 1,89 | 1,78 / 2,00 / 1,80 / 2,00 | 1,76 / 1,89 / 1,74 / 1,96 |
| Llama-3.2-3B | 1,50 / 1,93 / 1,46 / 1,93 | 1,33 / 2,00 / 1,30 / 2,00 | 1,80 / 1,93 / 1,72 / 2,00 |

| So sánh theo cặp (46 câu) | Tiêu chí | Chênh lệch (CI 95%) | Thắng / thua | Sign test p |
|---|---|---|---|---|
| Llama Fine-tuned − Base | độ đúng | +0,30 (+0,09..+0,54) | 10 / 2 | 0,039 |
| | đủ ý | +0,26 (+0,04..+0,50) | 12 / 4 | 0,077 |
| | rõ ràng | +0,07 (0,00..+0,15) | 3 / 0 | 0,25 |
| Llama Fine-tuned − few-shot | độ đúng | +0,48 (+0,24..+0,74) | 12 / 1 | 0,003 |
| | đủ ý | +0,41 (+0,20..+0,65) | 13 / 2 | 0,007 |
| Qwen few-shot − Base | độ đúng | +0,04 (−0,11..+0,22) | 4 / 3 | 1,0 |
| | đủ ý | +0,11 (−0,07..+0,28) | 6 / 2 | 0,29 |
| | rõ ràng | +0,11 (+0,02..+0,22) | 4 / 0 | 0,13 |
| Qwen Fine-tuned − few-shot | độ đúng | −0,02 (−0,24..+0,20) | 5 / 5 | 1,0 |
| | đủ ý | −0,07 (−0,26..+0,13) | 3 / 5 | 0,73 |

- **Llama: fine-tune hơn rõ cả Base lẫn few-shot về độ đúng và đủ ý.** Phần lớn mức tăng đến từ việc bớt từ chối sai.
- **Qwen: ba cách không khác nhau** (Fine-tuned − Base ở mục 3.4 cũng không có ý nghĩa).
- **Khi đọc p cần thận trọng:** có 4 so sánh chính trên độ đúng. Hiệu chỉnh Holm thì Llama Fine-tuned − few-shot vẫn có ý nghĩa (0,003 × 4 = 0,012), còn Llama Fine-tuned − Base (0,039) không còn ở mức 5%, dù CI 95% không chứa 0. Báo cáo nên nêu cả hai cách đọc. Kết luận chính lấy từ bộ test (mục 4).

### 3.7. Llama-3.2-3B: ba seed (validation 46 câu, số đo không cần judge)

| | Seed 42 | Seed 43 | Seed 44 |
|---|---|---|---|
| Loss epoch cuối | 0,320 | 0,339 | 0,331 |
| Từ chối sai (41 câu trả lời được) | 2 | 0 | **12** |
| Câu cần từ chối nhưng vẫn trả lời | 1 | 2 | 1 |
| Có `[S#]` trên các câu không từ chối | 40/40 | 43/43 | 30/30 |
| Trích đúng đoạn nguồn chuẩn | 36 | 39 | 28 |

- **Llama dao động mạnh giữa các seed**, khác với Qwen (mục 3.2, ba seed gần như giống nhau). Loss gần như nhau nhưng seed 44 từ chối sai 12/41 câu. Loss train không báo trước được hành vi từ chối.
- Seed 44 được chọn cho test **trước khi xem test**, vì với Qwen chỉ seed 44 còn giữ adapter (seed 42 và 43 chạy tương tác), và hai model dùng cùng một seed. Seed 44 lại là seed yếu nhất của Llama trên validation, nên kết quả Llama trên test nghiêng về phía bất lợi cho fine-tune.

## 4. Kết quả cuối trên bộ test đóng băng (81 câu: 72 trả lời được + 9 cần từ chối)

Gói test `rq2-test-v1-20261211` (riêng tư, manifest `51d15be1…`): 72 câu test Run01 cộng 9 câu cần từ chối. Bỏ 3 câu loại "hỏi lại cho rõ" vì RQ2 không có nhãn cho hành vi này. Giữ nguyên văn bản cũ, không áp các chỉnh sửa của RQ1. Kiểm trùng lặp với train: trigram Jaccard lớn nhất 0,443. Prompt dài nhất 1.685 token (giới hạn 1.888). Fine-tuned dùng adapter seed 44 của cả hai model.

**Số đo không cần judge:**

| | Độ dài (ký tự) | Từ chối sai /72 | Từ chối đúng /9 | Có `[S#]` | Trích đúng nguồn |
|---|---|---|---|---|---|
| Qwen Base | 457 | 1 | 6 | 72/74 | 65 |
| Qwen few-shot | 166 | 0 | 5 | 76/76 | 72 |
| Qwen Fine-tuned | 79 | 1 | 9 | 70/71 | 69 |
| Llama Base | 373 | 9 | 6 | 55/66 | 44 |
| Llama few-shot | 121 | 15 | 9 | 57/57 | 50 |
| Llama Fine-tuned | 68 | 6 | 9 | 65/66 | 62 |

**Điểm judge máy** (độ đúng / liên quan / đủ / rõ, 81 câu). Điểm này đã áp luật từ chối sai. Tiêu chí nào judge chuyển cho người thì tạm lấy điểm Gemma. Chỉ để so với điểm cuối bên dưới.

| | Base | Base + few-shot | Fine-tuned seed 44 |
|---|---|---|---|
| Qwen3.5-2B | 1,90 / 1,98 / 1,78 / 2,00 | 1,99 / 2,00 / 1,90 / 2,00 | 1,89 / 1,99 / 1,86 / 2,00 |
| Llama-3.2-3B | 1,62 / 1,99 / 1,59 / 1,99 | 1,38 / 1,91 / 1,32 / 2,00 | 1,73 / 1,99 / 1,65 / 2,00 |

- Fine-tuned của cả hai model từ chối đúng cả 9/9 câu cần từ chối. Base từ chối đúng 6/9.
- **Đợt 3 cho người chấm:** chuyển 105 ca, gồm 72 ca mẫu kiểm tra ngẫu nhiên 20% và 33 ca judge lệch nhau. Trong đó 8 ca từ chối sai đã được luật chấm, nên phiếu người còn 97 ca (`T01`–`T97`).
- **Ví dụ lỗi do cách cắt chunk** (ca `tl3k-q176`): địa chỉ "TP. THỦ ĐỨC, TPHCM" bị cắt ngang giữa hai chunk liền nhau (`…-c01` kết thúc bằng "TP.", `…-c02` bắt đầu bằng "THỦ ĐỨC"). Cả hai chunk đều có trong context, nhưng model chỉ trả lời "TP.". Gợi ý cho RQ3: dùng chunk có chồng lấn.
- Người chấm ghi nhận gold của `tls_q122` trả lời chưa thẳng câu hỏi. Không sửa, vì test đã đóng băng.

**Điểm cuối trên test, sau khi 3 người chấm đợt 3** (97 ca `T01`–`T97`). Cách tính giống đợt 2: ca chuyển người lấy trung vị của 3 người cho cả 4 tiêu chí, ca từ chối sai do luật chấm. Ba người cùng điểm: đúng 80/97, liên quan 87/97, đủ 81/97, rõ 74/97. Bản đầu tiên An nộp có AI hỗ trợ nên bị loại. Kết quả dùng bản An tự chấm lại, khác bản cũ ở 3 ca.

| Độ đúng / liên quan / đủ / rõ (81 câu) | Base | Base + few-shot | Fine-tuned seed 44 |
|---|---|---|---|
| Qwen3.5-2B | 1,88 / 1,96 / 1,85 / 1,93 | 1,99 / 2,00 / 1,90 / 1,99 | 1,86 / 2,00 / 1,85 / 1,99 |
| Llama-3.2-3B | 1,57 / 1,96 / 1,57 / 1,95 | 1,33 / 1,93 / 1,28 / 2,00 | 1,72 / 1,98 / 1,64 / 1,99 |

| So sánh theo cặp (81 câu) | Tiêu chí | Chênh lệch (CI 95%) | Thắng / thua | Sign test p |
|---|---|---|---|---|
| Qwen Fine-tuned − Base | độ đúng | −0,01 (−0,16..+0,14) | 7 / 8 | 1,0 |
| | đủ ý | 0,00 (−0,15..+0,15) | 9 / 9 | 1,0 |
| | rõ ràng | +0,06 (0,00..+0,12) | 6 / 1 | 0,13 |
| Qwen Fine-tuned − few-shot | độ đúng | −0,12 (−0,23..−0,04) | 1 / 8 | 0,039 |
| | đủ ý | −0,05 (−0,17..+0,06) | 6 / 8 | 0,79 |
| Qwen few-shot − Base | độ đúng | +0,11 (+0,02..+0,21) | 7 / 1 | 0,070 |
| Llama Fine-tuned − Base | độ đúng | +0,15 (−0,05..+0,35) | 14 / 7 | 0,19 |
| | đủ ý | +0,07 (−0,10..+0,26) | 14 / 12 | 0,85 |
| Llama Fine-tuned − few-shot | độ đúng | +0,38 (+0,19..+0,58) | 20 / 4 | 0,002 |
| | đủ ý | +0,36 (+0,17..+0,57) | 21 / 7 | 0,013 |
| Llama few-shot − Base | độ đúng | −0,23 (−0,48..+0,01) | 10 / 19 | 0,14 |
| | đủ ý | −0,28 (−0,51..−0,06) | 10 / 22 | 0,050 |

**Kết luận RQ2 (từ bộ test):**

1. **Qwen3.5-2B: fine-tune không cải thiện so với Base** (độ đúng −0,01). Few-shot cao nhất cả trên validation lẫn test. Few-shot hơn Fine-tuned về độ đúng có p = 0,039, nhưng sau hiệu chỉnh Holm cho 6 so sánh thì không còn ý nghĩa.
2. **Llama-3.2-3B: Fine-tuned hơn rõ few-shot** (+0,38, p = 0,002, vẫn có ý nghĩa sau Holm). **So với Base thì chỉ cùng chiều** (+0,15), không có ý nghĩa trên test, dù trên validation có (p = 0,039).
3. Seed 44 dùng cho test là seed yếu nhất của Llama trên validation (từ chối sai 12/41, mục 3.7). Seed được chọn trước khi xem test và không chọn lại sau đó. Đây là giới hạn cần nêu, không phải lý do để chạy thêm seed trên test.
4. **Thông điệp chung:** fine-tune chủ yếu đổi văn phong. Câu trả lời ngắn lại và chép nguyên văn nhiều hơn (bảng dưới). Lợi ích về độ đúng nhỏ và phụ thuộc vào model gốc lẫn seed. Few-shot là đối chứng mạnh, nhưng không ổn định: nó giúp Qwen nhưng làm Llama từ chối sai nhiều.

**Phong cách trả lời trên test** (bỏ câu từ chối, `evaluation/style_metrics.py`):

| | Số từ TB | Tỉ lệ 4-gram chép từ nguồn | Câu ≤ 6 từ |
|---|---|---|---|
| Gold (72 câu) | 18 | 0,41 | 10 |
| Qwen Base / few-shot / Fine-tuned | 97 / 34 / 17 | 0,37 / 0,39 / 0,63 | 0 / 0 / 15 |
| Llama Base / few-shot / Fine-tuned | 72 / 31 / 14 | 0,39 / 0,58 / 0,70 | 0 / 2 / 23 |

Kết quả giống validation (mục 3.5): Fine-tuned dài gần bằng gold nhưng chép nguyên văn nhiều hơn gold rõ rệt, và có nhiều câu cụt.

**Hiện tượng chạm trần và khác biệt nhỏ nhất phát hiện được.**

| | Base đúng = 2 | Base 2/2/2/2 |
|---|---|---|
| Qwen, test | 74/81 (91%) | 66/81 |
| Llama, test | 60/81 (74%) | 56/81 |
| Qwen, validation | 38/46 | 35/46 |
| Llama, validation | 33/46 | 30/46 |

Có context gold thì Qwen Base đã đúng 91% số câu test, nên Fine-tuned gần như không còn chỗ để cải thiện độ đúng. Llama còn nhiều chỗ hơn, và đúng là Llama có chênh lệch lớn hơn.

Khác biệt nhỏ nhất phát hiện được với power 80% và α = 0,05 hai phía, tính bằng 2,8 × SD(chênh lệch theo cặp) / √n trên điểm độ đúng (thang 0–2):

| So sánh | n | SD | Khác biệt nhỏ nhất | Cần bao nhiêu câu để phát hiện 0,10 |
|---|---|---|---|---|
| Qwen Fine-tuned − Base, test | 81 | 0,64 | 0,20 | ~320 |
| Qwen Fine-tuned − few-shot, test | 81 | 0,46 | 0,14 | ~165 |
| Llama Fine-tuned − Base, test | 81 | 0,90 | 0,28 | ~630 |
| Llama Fine-tuned − few-shot, test | 81 | 0,93 | 0,29 | ~680 |
| Qwen Fine-tuned − Base, validation | 46 | 0,80 | 0,33 | ~505 |

- Cách đọc đúng cho các kết quả không có ý nghĩa: "không có khác biệt lớn hơn khoảng 0,2–0,3 điểm độ đúng", chứ không phải "không có khác biệt".
- Llama Fine-tuned − Base trên test (+0,15) nhỏ hơn mức phát hiện được (0,28). Thiết kế này không đủ mạnh để khẳng định hay bác bỏ khác biệt đó.

## 5. Kiểm tra bổ sung

### 5.1. Judge khớp với người đến đâu (gộp 3 đợt chấm)

Điểm người lấy trung vị của 3 người. Số liệu đếm theo ca.

| | Số ca | Người cho 2/2/2/2 | Độ đúng: Gemma | Ministral | Llama | Đa số 3 judge |
|---|---|---|---|---|---|---|
| Kiểm tra ngẫu nhiên (Gemma cho 2/2/2/2) | 111 | 102 | 109 | 102 | 109 | 109 |
| Judge lệch nhau | 42 | 4 | 14 | 24 | 12 | 12 |

- **Judge đáng tin khi Gemma cho điểm tối đa.** Người đồng ý về độ đúng ở 109/111 ca. Cách chỉ gửi 20% số ca này cho người kiểm là hợp lý.
- **Khi các judge lệch nhau thì không judge nào đáng tin.** Ngay cả đa số 3 judge cũng chỉ khớp người ở 12/42 ca. Chuyển các ca này cho người là cần thiết, không lấy đa số.
- **Từ chối sai:** cả 3 judge chấm sai cả 14 ca (6 ở đợt 2, 8 ở đợt 3), cho gần 2/2/2/2. Vì vậy cần luật từ chối sai (mục 7).

### 5.2. Kiểm tra có nguồn (bước 7 của README, 10 câu test)

Cách chọn: rút theo seed các câu trả lời dài ≥ 3 lần gold, không phải câu từ chối. Chỉ giữ câu có ý ngoài gold. Kết quả gồm 7 câu Qwen (6 Base, 1 few-shot) và 3 câu Llama Base. Fine-tuned gần như không nêu ý ngoài gold, nên không có câu nào. Bot đề xuất nhãn kèm bằng chứng từ đoạn nguồn. Tác giả đối chiếu đoạn nguồn và đồng ý 10/10. Đây là một người kiểm, không phải hai người chấm độc lập.

| Loại | Số câu |
|---|---|
| Ý thêm đều đúng nguồn (2 câu lạc ý hoặc lan man) | 4 |
| Nội dung đúng nhưng trích nhầm `[S#]` | 2 |
| Thêm câu tự phủ nhận sai ("tài liệu không nêu rõ… chưa đủ") | 2 |
| Suy diễn sai hoặc sai quan hệ giữa các bên | 2 |
| Bịa hẳn một thông tin không có trong nguồn | 0 |

- Ý thêm của Base phần lớn lấy từ tài liệu, không phải bịa.
- Rủi ro thật nằm ở 3 chỗ: trích nhầm nguồn, câu "không đủ thông tin" mâu thuẫn với chính câu trả lời, và diễn giải sai quan hệ giữa các bên. Ví dụ: bên giao thầu bị viết thành bên nhận việc.
- Thang 4 tiêu chí so với gold không bắt được các lỗi này (README, phần giới hạn).

### 5.3. Kiểm tra phụ theo sở thích người chấm: Base hay Fine-tuned tự nhiên hơn (20 cặp test)

Không có đáp án chuẩn cho độ tự nhiên, nên dùng so sánh theo cặp: người chấm xem hai câu trả lời cho cùng câu hỏi và chọn câu tự nhiên hơn, hoặc chọn hòa. Kiểm tra này không tính vào điểm 4 tiêu chí.

- **Chọn cặp:** 10 cặp Qwen và 10 cặp Llama, Base với Fine-tuned seed 44, trên bộ test, rút theo seed 42. Chỉ lấy câu mà cả hai câu trả lời đều có điểm cuối độ đúng = 2, để người chấm chỉ so cách viết. Đã ẩn tên model và bỏ `[S#]`. Base nằm ở vị trí A đúng 10/20 cặp.
- **Định nghĩa đưa cho người chấm:** "Tự nhiên" là giống một đồng nghiệp hiểu việc trả lời: đúng trọng tâm, câu văn trọn vẹn, đọc xong dùng được ngay. Trả lời cụt như ghi chú hoặc dài dòng, lặp ý, kèm lời rào đón thừa đều kém tự nhiên. Không phải chọn câu ngắn hơn hay dài hơn.
- **Phân tích, định trước khi có kết quả:** mỗi cặp lấy đa số của 3 người (Nhân, An, Huy), sau đó dùng sign test và bỏ các cặp hòa.

| | Fine-tuned thắng | Base thắng | Hòa / không có đa số | Sign test p |
|---|---|---|---|---|
| Qwen (10 cặp) | 8 | 1 | 1 | 0,039 |
| Llama (10 cặp) | 3 | 4 | 3 | 1,0 |
| Tổng (20 cặp) | 11 | 5 | 4 | 0,21 |

- **Đồng thuận giữa người chấm thấp:** Fleiss κ = 0,17, cả 3 người chọn giống nhau ở 6/20 cặp. Từng người chọn Fine-tuned / Base / hòa như sau: Nhân 13 / 4 / 3, Huy 11 / 6 / 3, An 8 / 8 / 4. "Tự nhiên" là tiêu chí khá chủ quan, nên kết quả chỉ mang tính khám phá. Riêng Qwen 8/1 là tín hiệu, nhưng p = 0,039 trên 10 cặp là mong manh.
- **Ghi chú của người chấm cho thấy lý do:**
  - Base thua vì giải thích thừa, nhắc lại nguồn trích dẫn ở cuối, lặp ý, quá dài.
  - Fine-tuned thua khi viết cụt, không thành câu.
  - Hai người cùng nhận xét ở một cặp: "một câu quá dài, một câu quá ngắn… cần một mức ở giữa".
- **Kết luận:** Fine-tuned không kém tự nhiên hơn Base. Hai cách lệch về hai phía: Base dài dòng, Fine-tuned cụt và chép nguyên văn (mục 3.5, 4). Văn phong mong muốn nằm ở giữa. Điều này ủng hộ hướng viết lại gold theo văn phong vừa phải (phần mở rộng ở mục 8.1).
- **Giới hạn:** chỉ 20 cặp, nên chỉ phát hiện được khác biệt lớn. Người chấm là nhóm làm đề tài, không phải nhân viên Trung Lâm. Một người chấm là tác giả.

### 5.4. Kiểm tra công khai UIT-ViQuAD 2.0 (300 câu: 260 trả lời được, 40 không; mã câu ở `evaluation/viquad/viquad-ids.txt`)

| | Base | Fine-tuned seed 44 | Chênh lệch (CI 95%) | Thắng / thua | Sign test p |
|---|---|---|---|---|---|
| EM | 0,000 | 0,408 | +0,408 (0,350..0,465) | 106 / 0 | < 0,001 |
| F1 token | 0,191 | 0,738 | +0,546 (0,504..0,588) | 231 / 25 | < 0,001 |
| Token recall | 0,916 | 0,802 | −0,114 (−0,154..−0,076) | 16 / 88 | < 0,001 |
| Từ chối sai (câu trả lời được) | 2,7% | 3,1% | +0,004 (−0,023..0,031) | 6 / 5 | 1,0 |
| Từ chối đúng (40 câu không trả lời được) | 30,0% | 25,0% | −0,050 (−0,200..0,100) | 4 / 6 | 0,75 |
| Có trích dẫn | 98,7% | 94,0% | | | |
| Độ dài trung bình (ký tự) | 438 | 53 | −386 | | |

- EM và F1 tăng mạnh chủ yếu vì Fine-tuned trả lời ngắn, sát dạng đoạn trích của đáp án. Base dài 438 ký tự nên EM = 0 dù vẫn chứa đáp án.
- Token recall (tỉ lệ token của đáp án có mặt trong câu trả lời) **giảm** 0,11: khi viết ngắn, Fine-tuned đôi khi bỏ mất một phần đáp án.
- Khả năng từ chối **không đổi**: cả hai model chỉ từ chối đúng 25–30% câu không trả lời được của ViQuAD. Fine-tune trên dữ liệu công ty không làm model biết từ chối tốt hơn ở miền khác.
- Không so trực tiếp được với các model trích đoạn (mBERT EM 53,55 / F1 63,03), vì mình sinh câu trả lời chứ không trích đoạn.

**Llama-3.2-3B trên cùng 300 câu** (mã câu trùng với danh sách đã commit):

| | Base | Fine-tuned seed 44 | Chênh lệch (CI 95%) | Thắng / thua | Sign test p |
|---|---|---|---|---|---|
| EM | 0,004 | 0,327 | +0,323 (0,269..0,381) | 85 / 1 | < 0,001 |
| F1 token | 0,277 | 0,660 | +0,383 (0,336..0,427) | 208 / 46 | < 0,001 |
| Token recall | 0,898 | 0,746 | −0,152 (−0,199..−0,102) | 23 / 97 | < 0,001 |
| Từ chối sai (câu trả lời được) | 5,0% | 10,8% | +0,058 (0,019..0,096) | 22 / 7 | 0,008 |
| Từ chối đúng (40 câu không trả lời được) | 30,0% | 40,0% | +0,100 (0,000..0,225) | 5 / 1 | 0,22 |
| Có trích dẫn | 73,7% | 85,3% | | | |
| Độ dài trung bình (ký tự) | 379 | 62 | −317 | | |

- Cùng xu hướng với Qwen: EM/F1 tăng vì câu trả lời ngắn, token recall giảm.
- Khác Qwen: Llama Fine-tuned seed 44 **từ chối sai nhiều hơn có ý nghĩa** ở miền khác (10,8% so với 5,0%). Điều này khớp với việc seed 44 từ chối sai nhiều trên validation (mục 3.7).

## 6. Tokenizer và context window (đo bằng tokenizer thật của từng model)

- **Đầu vào không bị cắt ở đâu cả.** Code gọi chat template với `truncation=False`. Train dừng và báo lỗi nếu một chuỗi vượt 2.176 token, còn khi sinh câu trả lời thì giới hạn đầu vào là 2.176 − 288 = 1.888 token.
- Chuỗi train dài nhất, chưa tính token của chat template: Qwen 2.040 token, Llama 2.093 token. Đầu vào validation dài nhất khoảng 1.765 token với cả hai tokenizer. Few-shot ước khoảng 5.000 token, dưới giới hạn riêng 8.192.
- **Đầu ra có giới hạn 288 token**, gấp khoảng 2 lần đáp án chuẩn dài nhất (138–146 token). Base 2B có 2/46 câu bị cắt ở trần này. Báo cáo cần nêu điều này và tính thêm một bản bỏ 2 câu đó ra.
- Hai tokenizer chia tiếng Việt thành số token chênh nhau dưới 5%, nên cùng trần 288 token cho Qwen và Llama độ dài viết gần như nhau.
- Khi train, code kiểm từng mẫu: phần prompt (đã qua chat template) phải khớp đúng từng token với đầu chuỗi đầy đủ, nếu không thì báo lỗi. Nhờ vậy loss chỉ tính trên phần câu trả lời.
- Template của Llama 3.2 tự chèn ngày chạy vào prompt. Ngày được ghim ở `LLAMA_DATE_STRING` để chạy lại ngày khác vẫn ra cùng đầu vào.

## 7. Quyết định và lý do

- **Model thứ hai là Llama-3.2-3B-Instruct.** Lý do: khác họ với Qwen, và chỉ trùng họ với judge phụ. Gemma bị loại vì trùng họ với judge chính. Bản gốc của Meta bị khóa, nên dùng bản sao `unsloth` (`006f5dcd`). Bản sao này chưa xác minh được trùng trọng số gốc.
- **Không dò siêu tham số** (rank, learning rate, số epoch). Validation chỉ có 46 câu, chọn cấu hình tốt nhất trên đó sẽ là tự khớp vào validation. Cả hai model dùng cùng một bộ siêu tham số.
- **Ba seed (42, 43, 44)** để đo độ dao động khi train trên 231 mẫu.
- **Đối chứng Base + few-shot** để tách lợi ích thật của fine-tune khỏi việc chỉ học văn phong ngắn. Ba ví dụ lấy từ train với seed 42: `tl-mev-018`, `tl-manual-q071`, `tl3k-v2-boundary-060` (ví dụ cuối là câu từ chối nguyên văn).
- **Luật từ chối sai, áp bằng code, không hỏi judge.** Nếu câu trả lời được mà model trả lời bằng chuỗi từ chối chuẩn, thì độ đúng = 0 và đủ ý = 0. Đây là quyết định đã áp cho P13 ở lô thử. Lý do phải tách thành luật: ở đợt judge 2, cả ba judge cho gần như 2/2/2/2 với các câu từ chối sai (13/14 ca few-shot Llama). Chỉ Gemma trừ đủ ý, và hai judge kia lấn át. Không có luật này, few-shot Llama sẽ có điểm cao nhất dù từ chối sai nhiều nhất. Đây là giới hạn của judge cần nêu trong báo cáo. 6 ca từ chối sai bị chuyển người ở đợt 2 được chấm bằng luật nên không đưa vào phiếu người chấm.
- **Không chạy Llama seed 43 trên test.** Seed 44 đã chọn trước khi xem test. Chạy thêm seed khác trên test rồi so sánh sẽ thành chọn seed theo kết quả test. Độ dao động giữa các seed đã đo trên validation (mục 3.7).
- **Không mở RQ mới cho việc train lại theo điểm chấm.** Dữ liệu đã chấm chỉ có validation và test, nên không dùng để train được. Hướng này được ghi ở phần mở rộng (mục 8.1).
- **Kiểm tra công khai trên UIT-ViQuAD 2.0** (300 câu: 260 trả lời được, 40 không, seed 20261209). Chấm bằng EM/F1, token recall và tỉ lệ từ chối, không dùng judge. Câu hỏi đặt ra: fine-tune có làm giảm khả năng đọc hiểu tiếng Việt chung không, và có thay đổi cách từ chối không. Không đăng lại dữ liệu, repo chỉ giữ mã câu. Nhóm tác giả UIT công bố bộ dữ liệu miễn phí cho nghiên cứu. Số liệu không so trực tiếp được với các model trích đoạn (mBERT EM 53,55 / F1 63,03).

## 8. Việc còn lại

- Chạy lại trên tài khoản `ltrngnhn` để kiểm tái lập.

### 8.1. Hướng mở rộng: thêm tiêu chí đánh giá

Đánh giá hiện tại dùng 4 tiêu chí (đúng, liên quan, đủ, rõ). Các chỉ số phong cách ở mục 3.5 (số từ, tỷ lệ chép nguyên văn, số câu ≤ 6 từ) chỉ để mô tả, không tính vào điểm. Muốn thêm một tiêu chí mới (ví dụ độ tự nhiên) thì cần:

1. Định nghĩa thang điểm, cho người chấm một tập câu và đo độ khớp giữa judge và người trên tiêu chí đó. Chỉ dùng judge khi khớp đủ. Lý do: ở đợt 2, cả 3 judge đều cho câu từ chối sai gần 2/2/2/2.
2. Chấm lại Base và Fine-tuned bằng tiêu chí mới.
3. Làm lại dữ liệu train theo hướng mong muốn: viết lại câu trả lời gold, hoặc cho model sinh nhiều câu rồi giữ câu đạt điểm cao. Nếu lọc theo điểm judge, model có thể học theo cả điểm yếu của judge.
4. Fine-tune lại và so sánh trên cùng bộ test đã khóa. Bộ test không được dùng để chọn mẫu train.
