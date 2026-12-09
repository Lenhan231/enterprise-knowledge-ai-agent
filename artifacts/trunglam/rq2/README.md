# RQ2 — Chất lượng câu trả lời khi có ngữ cảnh vàng

**Câu hỏi nghiên cứu:** cùng câu hỏi, đoạn nguồn đúng và prompt, bản fine-tuned có trả lời tốt hơn model gốc không? RQ2 không đo retrieval và không chấm điểm citation.

**Trạng thái:** đã chạy lô thử judge, Base và Fine-tuned Qwen3.5-2B seed 42; chưa có điểm bốn tiêu chí. Mọi lượt chạy, số đo và quyết định ghi trong [REPORT_NOTES.md](REPORT_NOTES.md); dữ liệu xem [DATA_METHOD.md](DATA_METHOD.md).

- **Dữ liệu:** 231 mẫu train, 46 mẫu validation, công khai trên [Kaggle](https://www.kaggle.com/datasets/ltrngnhn/trunglam-rq2-data-20261209). Cách tạo, chống rò rỉ, duyệt và giới hạn: [DATA_METHOD.md](DATA_METHOD.md).
- **Model:** Qwen3.5-2B (chạy nhanh hơn), LoRA trên train; Qwen3.5-4B được ghim sẵn trong [config.py](config.py) cho lượt chạy đầy đủ. Model thứ hai là Llama-3.2-3B-Instruct (`--model-key llama-3.2-3b`, cùng siêu tham số). Trọng số lấy từ bản sao không khóa `unsloth/Llama-3.2-3B-Instruct` (revision `006f5dcd…`) thay cho bản gốc của Meta; chưa xác minh được trùng trọng số gốc vì Meta ẩn hash file, nên kết quả Llama phải ghi rõ là bản sao này. Llama-3.2-3B cùng họ với judge phụ Llama SEA-LION, judge này chỉ xem lại các ca bị gắn cờ. Mọi tham số nằm trong [config.py](config.py). Lô thử judge dùng câu trả lời của Base 4B, không trộn với lượt 2B.
- **Đầu vào model:** câu hỏi và ngữ cảnh vàng, một user message theo prompt production. **Đầu ra:** câu trả lời có `[S#]`. `[S#]` được cắt trước khi chấm. Đáp án mẫu dùng khi train và khi chấm, không đưa cho model lúc sinh.
- **Bốn tiêu chí:** độ đúng so với đáp án chuẩn, liên quan, đủ ý, rõ ràng; mỗi tiêu chí 0/1/2 theo [rubric](evaluation/judge_validation/rubric.md). Judge chỉ thấy câu hỏi, đáp án chuẩn và câu cần chấm, không thấy đoạn nguồn.
- **Không chấm:** có trích dẫn hay không, trích đúng nguồn hay không, mức bám nguồn.

## Giới hạn của điểm RQ2

Judge và người chấm không thấy đoạn nguồn, nên điểm chỉ đo **mức khớp với đáp án chuẩn**, không đo mức bám nguồn hay độ đầy đủ thật.
- Ý thêm ngoài đáp án chuẩn không bị trừ điểm và cũng không được thưởng, kể cả khi đúng nguồn. Ý bịa thật cũng không bị phát hiện bằng điểm này.
- Fine-tuned học đúng văn phong ngắn của đáp án chuẩn. Base thường trả lời dài và thêm ý, nên Fine-tuned có thể có điểm cao hơn chỉ vì viết giống đáp án chuẩn. Vì vậy mọi kết luận "Fine-tuned tốt hơn" chỉ được hiểu là "khớp đáp án chuẩn hơn với cùng ngữ cảnh".
- Để lộ hiệu ứng văn phong, báo kèm độ dài câu trả lời (`python run.py score` in `mean_answer_chars`) và làm kiểm tra phụ ở bước 7.

## Quy trình

1. **Khóa dữ liệu và prompt.** Train 231 mẫu; validation không dùng để huấn luyện; giữ nguyên đoạn nguồn và thứ tự giữa hai lượt.
2. **Sinh Base và Fine-tuned.** Cùng model gốc, cùng câu hỏi, ngữ cảnh, prompt và cấu hình sinh (greedy). Chỉ bản Fine-tuned có adapter. Lưu theo ID, mỗi model một file.
3. **Đối chứng văn phong: Base + few-shot.** Model gốc chưa huấn luyện, nhận thêm 3 ví dụ làm mẫu từ train (2 có đáp án, 1 từ chối; chọn cố định theo seed 42 trong nửa ngắn nhất theo độ dài prompt), mỗi ví dụ là một cặp lượt chat prompt production và đáp án chuẩn. Fine-tuned học văn phong ngắn của đáp án chuẩn; nếu Base + few-shot cũng ngắn và đạt điểm tương đương thì lợi thế của fine-tuning chỉ là văn phong. Không dùng validation hoặc test; id ví dụ ghi ở `<out>.fewshot.json`.
4. **Kiểm judge trước khi chấm đầu ra thật** theo [JUDGE_SELECTION](evaluation/judge_validation/JUDGE_SELECTION.md). Quy trình theo tầng này chưa chạy trên lô mới; độ khớp trên 50 ca không phải chất lượng của Qwen.
5. **Chấm.** Judge và người nhận câu hỏi, đáp án chuẩn và `judge_answer` đã cắt `[S#]`, ẩn danh, giống nhau cho Base và Fine-tuned. Điểm cuối theo [quy trình theo tầng](evaluation/judge_validation/JUDGE_SELECTION.md#quy-trình-chấm-theo-tầng), không lấy trung bình ba judge. Báo từng tiêu chí, số đầu ra không hợp lệ, số ca chuyển người và chênh lệch Fine-tuned so với Base.
6. **Điều kiện đưa lên production (ngoài điểm RQ2).** Trên validation, đếm tỷ lệ câu trả lời có ít nhất một `[S#]` và không dẫn mã không được cấp, cho Base và Fine-tuned.

7. **Kiểm tra phụ có nguồn (không đổi điểm chính).** Chọn khoảng 10 câu mà model nêu ý ngoài đáp án chuẩn; người chấm xem đoạn nguồn và phân loại ý thừa là đúng nguồn hay bịa. Báo kết quả như mô tả giới hạn ở trên, không trộn vào điểm bốn tiêu chí.

## Chạy

Từ thư mục `rq2`, trên máy có GPU. Dữ liệu và đầu ra do người chạy cấp; không ghi adapter hoặc dự đoán vào repo.

```sh
python run.py --model-key qwen3.5-2b train --data-dir DIR --out-dir DIR --seed 42
python run.py --model-key qwen3.5-2b generate --model base --data-dir DIR --out base.jsonl
python run.py --model-key qwen3.5-2b generate --model fewshot --data-dir DIR --out fewshot.jsonl
python run.py --model-key qwen3.5-2b generate --model finetuned --adapter-dir DIR --data-dir DIR --out finetuned.jsonl
python run.py score --predictions base.jsonl --gold validation.metadata.jsonl
python -m unittest discover -s tests -t .
```

`--model-key` (mặc định `qwen3.5-2b`; `qwen3.5-4b`, `llama-3.2-3b`) đứng trước lệnh con; `--seed` (mặc định 42) chỉ dùng cho `train`. Notebook Kaggle: [rq2-generate-base.ipynb](notebook/rq2-generate-base.ipynb) và [rq2-sft.ipynb](notebook/rq2-sft.ipynb). `score` chỉ tính điều kiện citation của production và tổng hợp điểm judge nhập từ ngoài. Test dùng mẫu giả trong bộ nhớ.

## Kiểm tra trên benchmark công khai (UIT-ViQuAD 2.0)

**Mục đích.** Trả lời một câu hỏi phụ: LoRA fine-tune trên dữ liệu Trung Lâm (riêng tư) có làm đổi khả năng hỏi đáp theo ngữ cảnh tiếng Việt nói chung và hành vi từ chối hay không. Base và fine-tuned dùng cùng prompt production, greedy, cùng `MAX_NEW_TOKENS`. Không dùng judge LLM hay chấm tay.

**Mẫu.** Tập validation của [UIT-ViQuAD 2.0](https://huggingface.co/datasets/tuanquocbd/UIT-ViQuAD2.0) (revision ghim trong `config.py`, 3.814 câu), lấy 260 câu có đáp án và 40 câu không có đáp án bằng seed 20261209 ([tools/viquad.py](tools/viquad.py)). Mỗi đoạn văn thành một chunk theo đúng định dạng production (`Tài liệu`, `Mã tài liệu: không rõ`, `Đoạn`, `Độ tương đồng` cố định, `Nội dung`). Sinh bằng `python run.py generate --model base|finetuned --rows viquad-rows.jsonl --out ...`; chạy trên Kaggle bằng [rq2-public-viquad.ipynb](notebook/rq2-public-viquad.ipynb).

**Chỉ số** ([evaluation/viquad_score.py](evaluation/viquad_score.py)): trên câu có đáp án, EM và F1 theo token (tốt nhất trong các đáp án vàng; chuẩn hoá kiểu SQuAD cho tiếng Việt: NFC, chữ thường, bỏ dấu câu, gộp khoảng trắng, không bỏ mạo từ), token recall (tỉ lệ token vàng có trong câu trả lời, công bằng hơn với câu trả lời dài) và tỉ lệ từ chối nhầm; trên câu không có đáp án, tỉ lệ từ chối đúng; chung: độ dài trung bình và tỉ lệ có trích dẫn. Câu có đáp án mà bị từ chối tính EM = F1 = recall = 0. `--compare` in hiệu cặp, khoảng tin cậy bootstrap và kiểm định dấu.

**Dữ liệu không được phân phối lại.** Repo chỉ giữ danh sách id và điểm; dữ liệu tải lại từ Hugging Face lúc chạy. Thẻ dataset trên HF không ghi giấy phép; nhóm tác giả UIT công bố UIT-ViQuAD miễn phí cho mục đích nghiên cứu, và luận văn này là nghiên cứu học thuật phi thương mại tại FPT University. Trích dẫn: VLSP 2021 - ViMRC Challenge (arXiv 2203.11400).

**Diễn giải.** Số liệu không so trực tiếp được với baseline trích xuất (mBERT EM 53,55 / F1 63,03) vì ở đây mô hình sinh tự do và có trích dẫn. Model fine-tuned có văn phong ngắn nên có lợi cho EM; vì vậy báo thêm token recall và độ dài câu trả lời.

## Đọc code

| Đường dẫn | Vai trò |
|---|---|
| [config.py](config.py) | Toàn bộ tham số, prompt và checksum dữ liệu. |
| [run.py](run.py) | Điểm vào: `train`, `generate`, `score`. |
| [tools/data.py](tools/data.py) | Dựng và nạp gói dữ liệu, kiểm checksum. |
| [methods/](methods/) | `sft.py` (huấn luyện), `generate.py` (sinh), `common.py` (prompt, model, citation). |
| [evaluation/](evaluation/) | `scores.py` và [kiểm định judge](evaluation/judge_validation/README.md): [chọn judge](evaluation/judge_validation/JUDGE_SELECTION.md), [notebook](evaluation/judge_validation/rq2-judge-eval50.ipynb), [50 ca](evaluation/judge_validation/holdout50.jsonl), [phiếu người](evaluation/judge_validation/human_labels/). Đây không phải điểm RQ2. |
| [tests/](tests/) | Unit test. |

Runner 2B cũ và loader dữ liệu schema v4 (có biến thể lỗi gõ) đã bỏ khỏi code hiện tại; chúng còn trong lịch sử Git để tái lập, và không lấy bảng citation hay điểm từ lượt đó làm kết quả RQ2.
