# RQ2 — Chất lượng câu trả lời khi có ngữ cảnh vàng

**Câu hỏi nghiên cứu.** Cùng câu hỏi, cùng đoạn nguồn đúng và cùng prompt production, model nhỏ đã fine-tune (LoRA) có trả lời tốt hơn model gốc không? Để tách lợi ích thật khỏi việc chỉ học văn phong, RQ2 đối chứng thêm model gốc có 3 ví dụ mẫu (few-shot). RQ2 không đo truy xuất (phần đó thuộc RQ3) và không chấm citation.

**Trạng thái: xong.** Kết quả cuối lấy trên bộ test đóng băng 81 câu. Mọi lượt chạy, số đo, quyết định và bằng chứng ở [REPORT_NOTES.md](REPORT_NOTES.md). Dữ liệu ở [DATA_METHOD.md](DATA_METHOD.md).

## Kết quả cuối (test, 81 câu)

Điểm 0–2, theo thứ tự đúng / liên quan / đủ / rõ. Fine-tuned dùng adapter seed 44, chọn trước khi xem test.

| | Base | Base + few-shot | Fine-tuned |
|---|---|---|---|
| Qwen3.5-2B | 1,88 / 1,96 / 1,85 / 1,93 | 1,99 / 2,00 / 1,90 / 1,99 | 1,86 / 2,00 / 1,85 / 1,99 |
| Llama-3.2-3B | 1,57 / 1,96 / 1,57 / 1,95 | 1,33 / 1,93 / 1,28 / 2,00 | 1,72 / 1,98 / 1,64 / 1,99 |

1. **Qwen3.5-2B: fine-tune không cải thiện so với Base.** Độ đúng −0,01 (CI 95% −0,16..+0,14). Khi có context gold, Base đã đúng 91% số câu, gần như không còn chỗ để cải thiện. Few-shot cao nhất.
2. **Llama-3.2-3B: Fine-tuned hơn rõ few-shot** (+0,38, p = 0,002). So với Base chỉ cùng chiều (+0,15, p = 0,19). Mức này nhỏ hơn khác biệt nhỏ nhất mà thiết kế phát hiện được (0,28).
3. **Fine-tune chủ yếu đổi văn phong.** Câu trả lời ngắn lại 5–6 lần và chép nguyên văn từ nguồn nhiều hơn: tỉ lệ 4-gram chép là 0,63–0,70, trong khi gold là 0,41. Fine-tuned từ chối đúng 9/9 câu cần từ chối, Base đúng 6/9. Lợi ích về độ đúng nhỏ và phụ thuộc vào model gốc lẫn seed.
4. **Kiểm tra bổ sung:**
   - Trên UIT-ViQuAD 2.0, fine-tune không làm giảm khả năng đọc hiểu chung, nhưng Llama seed 44 từ chối sai nhiều hơn.
   - Kiểm tra có nguồn: ý thêm của Base phần lớn lấy từ tài liệu, không bịa.
   - So sánh cặp: người chấm không thấy Fine-tuned kém tự nhiên hơn Base. Hai cách lệch về hai phía: Base dài dòng, Fine-tuned cụt.

Bảng đầy đủ có CI và sign test ở REPORT_NOTES mục 4.

## Thiết kế

| Thành phần | Chọn | Ghi chú |
|---|---|---|
| Model | Qwen3.5-2B; Llama-3.2-3B-Instruct (bản sao `unsloth`, revision `006f5dcd…`) | Hai họ model khác nhau. Bản sao Llama chưa xác minh được là trùng trọng số gốc của Meta. |
| Cấu hình | Base, Base + 3 ví dụ few-shot, Fine-tuned (LoRA) | Cùng prompt production, greedy, đầu ra tối đa 288 token. Ví dụ few-shot lấy từ train theo seed 42. |
| Huấn luyện | LoRA, cùng siêu tham số cho cả hai model, không dò siêu tham số ([config.py](config.py)) | Seed 42, 43, 44 trên validation. Test chỉ dùng seed 44. |
| Dữ liệu | Train 231, validation 46 (công khai trên [Kaggle](https://www.kaggle.com/datasets/ltrngnhn/trunglam-rq2-data-20261209)). Test 81 câu: 72 trả lời được và 9 cần từ chối (riêng tư). | Test đóng băng và đã kiểm trùng lặp với train. Xem [DATA_METHOD.md](DATA_METHOD.md). |
| Chấm | 4 tiêu chí 0/1/2 so với đáp án chuẩn ([rubric](evaluation/judge_validation/rubric.md)) | Judge và người chỉ thấy câu hỏi, đáp án chuẩn và câu trả lời đã cắt `[S#]`. Không ai thấy tên model. |

**Quy trình chấm theo tầng** ([JUDGE_SELECTION](evaluation/judge_validation/JUDGE_SELECTION.md), [tiered.py](evaluation/tiered.py), [final_scores.py](evaluation/final_scores.py)):

1. Gemma SEA-LION v3 9B chấm mọi câu.
2. Câu nào Gemma không cho 2/2/2/2 thì gọi thêm Ministral 3 8B và Llama SEA-LION v3 8B, rồi lấy đa số theo từng tiêu chí.
3. Chuyển cho người hai loại câu: (a) có tiêu chí không đạt đa số 2/3, hoặc độ đúng có cả phiếu 0 lẫn phiếu 2; (b) 20% số câu Gemma cho điểm tối đa, chọn ngẫu nhiên theo seed 42.
4. Ba người chấm mù: Nhân, An, Huy. Với câu chuyển người, điểm cả 4 tiêu chí lấy theo trung vị của 3 người.
5. **Luật từ chối sai, áp bằng code:** câu trả lời được mà model trả lời bằng câu từ chối chuẩn thì độ đúng = 0 và đủ ý = 0. Lý do: cả ba judge đều cho các câu này gần 2/2/2/2.

**Độ tin cậy của judge** (REPORT_NOTES mục 5.1):
- Khi Gemma cho điểm tối đa, người đồng ý về độ đúng ở 109/111 câu.
- Khi các judge lệch nhau, đa số ba judge chỉ khớp người ở 12/42 câu. Vì vậy các câu đó luôn do người chấm.

**Thống kê** ([stats.py](evaluation/stats.py)): so sánh theo cặp trên cùng câu hỏi, dùng bootstrap CI 95% (2.000 lần lấy mẫu, seed 42) và sign test chính xác. Báo cả kết quả không có ý nghĩa, có ghi hiệu chỉnh Holm.

## Giới hạn

- **Điểm đo mức khớp với đáp án chuẩn, không đo mức bám nguồn.** Ý thêm đúng nguồn không được cộng điểm, ý bịa không bị phát hiện. Phần này được bù bằng kiểm tra có nguồn trên 10 câu (mục 5.2).
- **Dữ liệu nhỏ và có hiện tượng chạm trần.** Trên test, khác biệt nhỏ nhất phát hiện được là 0,20–0,29 điểm độ đúng. Một kết quả không có ý nghĩa chỉ có nghĩa là "không có khác biệt lớn hơn mức đó".
- **Test chỉ chạy một seed.** Llama dao động mạnh giữa các seed: số câu từ chối sai trên 41 câu validation lần lượt là 2, 0 và 12. Seed 44 là seed yếu nhất.
- **Người chấm là nhóm làm đề tài, trong đó có tác giả.** Đồng thuận về độ "tự nhiên" thấp (κ = 0,17). Bản phiếu đầu của An ở đợt 2 và đợt 3 có AI hỗ trợ nên bị loại; kết quả dùng bản An chấm lại.
- **Fine-tuned chép nguyên văn nguồn, kể cả lỗi chính tả,** và đôi khi trả lời cụt, không thành câu.
- **Người ngoài không kiểm lại được con số cuối chỉ từ repo.** Repo và dataset công khai cho phép chạy lại toàn bộ pipeline trên train và validation. Các file sau là riêng tư, được cấp theo yêu cầu cho hội đồng:
  - gói test `rq2-test-v1-20261211`;
  - câu trả lời của 6 cấu hình trên validation và test;
  - adapter LoRA;
  - đầu ra 3 judge (`judge-pilot-{gemma,ministral,llama}.jsonl` và `judge_cases.json` mỗi đợt);
  - phiếu chấm của 3 người, key giải mã ca mù;
  - phiếu so sánh cặp và kiểm tra có nguồn.

  Các kernel Kaggle cũng để riêng tư. Có đủ các file trên thì `python -m evaluation.final_scores` cho lại đúng điểm cuối (đã kiểm: khớp 486/486 ca trên test).

## Chạy

Chạy từ thư mục `rq2`, trên máy có GPU. Dữ liệu và đầu ra do người chạy cấp. Repo không lưu adapter, câu trả lời hay nhãn người.

```sh
python run.py --model-key qwen3.5-2b train --data-dir DIR --out-dir ADAPTER --seed 44
python run.py --model-key qwen3.5-2b generate --model base --data-dir DIR --out base.jsonl      # hoặc --model fewshot
python run.py --model-key qwen3.5-2b generate --model finetuned --adapter-dir ADAPTER --data-dir DIR --out ft.jsonl
# bộ test đóng băng thay cho validation
python run.py --model-key qwen3.5-2b generate --model finetuned --adapter-dir ADAPTER --data-dir DIR \
    --test-dir TEST_DIR --test-manifest-sha256 51d15be1cf5e54ac7c16e326db038740314cbc9755f81d5d416189433ceb5c74 --out ft.jsonl
# điểm cuối: định tuyến 3 judge, ghép phiếu người, luật từ chối sai, so sánh theo cặp
python -m evaluation.final_scores --judges JUDGE_OUT --cases judge_cases.json --metadata test.metadata.jsonl \
    --sheets Nhan.tsv An.tsv Huy.tsv --key key.tsv --compare BASE_PREFIX FT_PREFIX --out final.json
python -m evaluation.style_metrics --data TEST_DIR/test.jsonl --run "base=base.jsonl" --run "ft=ft.jsonl"
python -m evaluation.viquad_score --pred P.jsonl --rows viquad-rows.jsonl [--compare BASE.jsonl FT.jsonl]
python -m unittest discover -s tests -t .
```

`--model-key` (`qwen3.5-2b` mặc định, `qwen3.5-4b`, `llama-3.2-3b`) đứng trước lệnh con. `--seed` chỉ dùng cho `train`.

### Notebook Kaggle

Mỗi notebook lấy code từ GitHub tại một commit cố định (`COMMIT`) và kiểm SHA-256 của dữ liệu. **Commit ghim trong notebook trên repo không phải lúc nào cũng là commit của lượt chạy thật.** Muốn chạy lại đúng một lượt, đặt `COMMIT` theo bảng các lượt chạy (REPORT_NOTES mục 1):

- Các lượt chấm thật (đợt 1, đợt 2 và bộ test) dùng `rq2-judge-pilot.ipynb` với `COMMIT = 1afce8d1…` và `CASES_FILE = "judge_cases.json"`. Bản trên repo vẫn ghim `6324a2ca` và `pilot_cases.json` của lô thử 24 ca.
- Bản trên repo của `rq2-sft.ipynb` và `rq2-generate-base.ipynb` ghim `17946add`. Các lượt thật dùng:
  - SFT Qwen seed 42: `2f7767ae`.
  - SFT seed 43/44 và Llama seed 42: `295ced55`.
  - Base Qwen 2B: `6348b418`.
  - Few-shot Qwen và Base Llama: `4697597f`.
  - Few-shot Llama: `17946add`.
- Lượt trên bộ test dùng đúng commit ghim trong `rq2-test.ipynb` (`03ff1970`).

| Notebook | Dùng cho |
|---|---|
| [rq2-sft.ipynb](notebook/rq2-sft.ipynb) | Train LoRA rồi cho Fine-tuned trả lời validation |
| [rq2-generate-base.ipynb](notebook/rq2-generate-base.ipynb) | Base hoặc few-shot trả lời validation |
| [rq2-test.ipynb](notebook/rq2-test.ipynb) | Lượt cuối trên bộ test đóng băng: Base, few-shot hoặc Fine-tuned (tìm adapter qua `run_info.json`) |
| [rq2-judge-pilot.ipynb](notebook/rq2-judge-pilot.ipynb) | Chạy 3 judge trên một tệp câu cần chấm (`CASES_FILE`, `PILOT_SHA256`) |
| [rq2-public-viquad.ipynb](notebook/rq2-public-viquad.ipynb) | Kiểm tra trên UIT-ViQuAD 2.0 |
| [rq2-base-generate.ipynb](notebook/rq2-base-generate.ipynb) | Lượt cũ: Base Qwen3.5-4B trả lời validation cho lô thử judge. Giữ lại để tái lập mục 2 của REPORT_NOTES |

## Kiểm tra trên benchmark công khai (UIT-ViQuAD 2.0)

**Mục đích:** xem fine-tune trên dữ liệu Trung Lâm có làm đổi khả năng hỏi đáp theo ngữ cảnh tiếng Việt nói chung và hành vi từ chối hay không. Kết quả ở REPORT_NOTES mục 5.4.

**Mẫu:** 260 câu có đáp án và 40 câu không có đáp án, lấy theo seed 20261209 từ tập validation của [UIT-ViQuAD 2.0](https://huggingface.co/datasets/tuanquocbd/UIT-ViQuAD2.0). Revision ghim trong `config.py`, mã câu ở [viquad-ids.txt](evaluation/viquad/viquad-ids.txt). Mỗi đoạn văn thành một chunk theo định dạng production.

**Chỉ số** ([viquad_score.py](evaluation/viquad_score.py)): EM, F1 theo token, token recall, tỉ lệ từ chối sai và từ chối đúng. Không dùng judge.

**Dữ liệu không được phân phối lại.** Repo chỉ giữ mã câu và điểm. Dữ liệu tải lại từ Hugging Face lúc chạy. Nhóm tác giả UIT công bố bộ dữ liệu miễn phí cho nghiên cứu (VLSP 2021 ViMRC, arXiv 2203.11400).

**Không so trực tiếp được** với baseline trích đoạn (mBERT EM 53,55 / F1 63,03), vì ở đây model sinh câu trả lời tự do.

## Đọc code

| Đường dẫn | Vai trò |
|---|---|
| [config.py](config.py) | Toàn bộ tham số, prompt production, câu từ chối chuẩn và checksum dữ liệu. |
| [run.py](run.py) | Điểm vào: `train`, `generate`, `score`. |
| [tools/data.py](tools/data.py), [tools/viquad.py](tools/viquad.py) | Dựng và nạp gói dữ liệu (có kiểm checksum); dựng mẫu ViQuAD. |
| [methods/](methods/) | `sft.py` (huấn luyện), `generate.py` (sinh, kể cả few-shot và bộ test), `common.py` (prompt, model, citation). |
| [evaluation/tiered.py](evaluation/tiered.py) | Định tuyến 3 judge và chọn câu chuyển người. |
| [evaluation/final_scores.py](evaluation/final_scores.py) | Ghép phiếu người theo trung vị, áp luật từ chối sai, tính điểm cuối và so sánh theo cặp. |
| [evaluation/stats.py](evaluation/stats.py) | Bootstrap CI và sign test theo cặp. |
| [evaluation/style_metrics.py](evaluation/style_metrics.py) | Số từ, tỉ lệ chép nguyên văn, số câu ≤ 6 từ. |
| [evaluation/scores.py](evaluation/scores.py) | Điều kiện citation của production. |
| [evaluation/judge_validation/](evaluation/judge_validation/README.md) | Chọn judge trên 50 câu có 8 người gán nhãn. Đây là bước kiểm judge, không phải điểm RQ2. |
| [tests/](tests/) | Unit test chạy trên dữ liệu giả, không cần GPU. |
