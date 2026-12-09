# RQ2 — Nhật ký kết quả và quyết định (dùng để viết báo cáo)

File này ghi những gì **đã chạy và đã đo được**, kèm bằng chứng. Mọi con số đều lấy từ đầu ra thật. Phần chưa có kết quả được ghi là chưa có. Cập nhật lần cuối: 2026-12-09.

## 1. Các lượt chạy

| Lượt | Model | Seed | Commit code | Kernel Kaggle (`letrongnhan`) | Trạng thái |
|---|---|---|---|---|---|
| Base trả lời validation (dùng cho lô thử judge) | Qwen3.5-4B | — | `a8ab9fe1` | `rq2-base-answers-on-validation` | Xong |
| Base trả lời validation | Qwen3.5-2B | — | `6348b418` | `rq2-qwen2b-base-vs-sft` (bước Base) | Xong |
| LoRA + Fine-tuned trả lời validation | Qwen3.5-2B | 42 | `2f7767ae` | `rq2-sft-qwen2b-seed42` (tác giả chạy tương tác) | Xong |
| Judge lô thử, 24 ca | 3 judge | — | `65165877`→`6324a2ca` | `rq2-judge-pilot` | Xong |
| Judge Base 2B + Fine-tuned 2B, 92 ca | 3 judge | — | `1afce8d1` | `rq2-judge-qwen2b-seed42` | Đang chờ |
| LoRA + Fine-tuned | Llama-3.2-3B (bản sao `unsloth`) | 42 | `295ced55` | `rq2-sft-llama3b-seed42` | Đang chờ |
| LoRA + Fine-tuned | Qwen3.5-2B | 43, 44 | `295ced55` | `rq2-sft-qwen2b-seed43`, `-seed44` | Chưa đẩy (Kaggle giới hạn 2 phiên GPU) |
| Base + few-shot | Qwen3.5-2B, Llama-3.2-3B | — | `4697597f` | `rq2-fewshot-*` | Chưa đẩy |
| Base trả lời validation | Llama-3.2-3B | — | `4697597f` | `rq2-base-llama3b` | Chưa đẩy |
| Kiểm tra công khai UIT-ViQuAD 2.0 | Qwen3.5-2B Base và seed 43 | — | `21a87c7e` | `rq2-public-viquad` | Chưa chạy |

Code train của seed 43 và 44 trùng với seed 42 (commit `295ced55` chỉ thêm log). Chỉ seed khác nhau.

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

## 3. Qwen3.5-2B: Base so với Fine-tuned seed 42, các số đo không cần judge (46 câu validation)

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
- **Chưa có:** điểm bốn tiêu chí. Lượt judge 92 ca đang chờ.

## 4. Tokenizer và context window (đo bằng tokenizer thật của từng model)

- **Đầu vào không bị cắt ở đâu cả.** Code gọi chat template với `truncation=False`. Train dừng và báo lỗi nếu một chuỗi vượt 2.176 token, còn khi sinh câu trả lời thì giới hạn đầu vào là 2.176 − 288 = 1.888 token.
- Chuỗi train dài nhất, chưa tính token của chat template: Qwen 2.040 token, Llama 2.093 token. Đầu vào validation dài nhất khoảng 1.765 token với cả hai tokenizer. Few-shot ước khoảng 5.000 token, dưới giới hạn riêng 8.192.
- **Đầu ra có giới hạn 288 token**, gấp khoảng 2 lần đáp án chuẩn dài nhất (138–146 token). Base 2B có 2/46 câu bị cắt ở trần này. Báo cáo cần nêu điều này và tính thêm một bản bỏ 2 câu đó ra.
- Hai tokenizer chia tiếng Việt thành số token chênh nhau dưới 5%, nên cùng trần 288 token cho Qwen và Llama độ dài viết gần như nhau.
- Khi train, code kiểm từng mẫu: phần prompt (đã qua chat template) phải khớp đúng từng token với đầu chuỗi đầy đủ, nếu không thì báo lỗi. Nhờ vậy loss chỉ tính trên phần câu trả lời.
- Template của Llama 3.2 tự chèn ngày chạy vào prompt. Ngày được ghim ở `LLAMA_DATE_STRING` để chạy lại ngày khác vẫn ra cùng đầu vào.

## 5. Quyết định và lý do

- **Model thứ hai là Llama-3.2-3B-Instruct.** Lý do: khác họ với Qwen, và chỉ trùng họ với judge phụ. Gemma bị loại vì trùng họ với judge chính. Bản gốc của Meta bị khóa, nên dùng bản sao `unsloth` (`006f5dcd`). Bản sao này chưa xác minh được trùng trọng số gốc.
- **Không dò siêu tham số** (rank, learning rate, số epoch). Validation chỉ có 46 câu, chọn cấu hình tốt nhất trên đó sẽ là tự khớp vào validation. Cả hai model dùng cùng một bộ siêu tham số.
- **Ba seed (42, 43, 44)** để đo độ dao động khi train trên 231 mẫu.
- **Đối chứng Base + few-shot** để tách lợi ích thật của fine-tune khỏi việc chỉ học văn phong ngắn. Ba ví dụ lấy từ train với seed 42: `tl-mev-018`, `tl-manual-q071`, `tl3k-v2-boundary-060` (ví dụ cuối là câu từ chối nguyên văn).
- **Kiểm tra công khai trên UIT-ViQuAD 2.0** (300 câu: 260 trả lời được, 40 không, seed 20261209). Chấm bằng EM/F1, token recall và tỉ lệ từ chối, không dùng judge. Câu hỏi đặt ra: fine-tune có làm giảm khả năng đọc hiểu tiếng Việt chung không, và có thay đổi cách từ chối không. Không đăng lại dữ liệu, repo chỉ giữ mã câu. Nhóm tác giả UIT công bố bộ dữ liệu miễn phí cho nghiên cứu. Số liệu không so trực tiếp được với các model trích đoạn (mBERT EM 53,55 / F1 63,03).

## 6. Việc còn lại

- Điểm judge cho Base và Fine-tuned 2B seed 42, sau đó người chấm các ca bị chuyển, rồi so sánh có khoảng tin cậy bootstrap và sign test.
- Seed 43 và 44, Llama (Base, Fine-tuned, few-shot), few-shot Qwen, ViQuAD.
- Kiểm tra có nguồn trên khoảng 10 câu (bước 7 của README).
- Chạy cuối trên 72 câu test đóng băng, có kiểm trùng lặp với train. Chỉ chạy khi tác giả cho phép.
- Chạy lại trên tài khoản `ltrngnhn` để kiểm tái lập.
