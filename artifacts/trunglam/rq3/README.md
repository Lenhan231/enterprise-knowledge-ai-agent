# RQ3 — Sinh câu trả lời với ngữ cảnh truy hồi đã đóng băng

**Trạng thái: xong (2026-12-11).** Sáu cấu hình của [RQ2](../rq2/README.md) (Qwen3.5-2B và Llama-3.2-3B, mỗi model chạy Base, few-shot và FT seed 44) trả lời 41 câu validation có đáp án. Ngữ cảnh là top-5 của cấu hình RQ1 đã chọn, **BM25 + dense RRF top-30 + mMiniLM rerank top-5** (`hybrid_bm25_dense_rrf30_mminilm_rerank_top5`), thay cho gold context. Test split được giữ đóng băng.

## Kết quả

Điểm thang 0–2, trung bình trên 41 câu, chấm theo đúng quy trình RQ2. Gemma chấm trước, Ministral và Llama phân xử. Các ca bị gắn cờ cùng 20% ca điểm tối đa (chọn ngẫu nhiên, seed 42) được chuyển cho người. Ba người (An, Huy, Nhân) chấm mù, điểm cuối là trung vị của ba người. Riêng ca từ chối sai (câu có đáp án mà model trả câu từ chối) được cho 0 điểm độ đúng và 0 điểm đầy đủ theo quy tắc, không đưa cho người chấm.

| Cấu hình | Độ đúng | Liên quan | Đầy đủ | Rõ ràng | Từ chối sai /41 |
|---|---|---|---|---|---|
| Qwen Base | 1.71 | 1.90 | 1.49 | 1.95 | 1 |
| Qwen few-shot | 1.63 | 1.95 | 1.54 | 2.00 | 1 |
| Qwen FT s44 | 1.66 | 1.95 | 1.59 | 1.98 | 1 |
| Llama Base | 1.37 | 1.80 | 1.32 | 1.90 | 5 |
| Llama few-shot | 1.00 | 2.00 | 0.98 | 2.00 | 18 |
| Llama FT s44 | 1.51 | 1.95 | 1.41 | 1.98 | 6 |

**So với RQ2 (gold context) trên cùng 41 câu.** Bảng dưới là thay đổi độ đúng; CI 95% tính bằng bootstrap, p là sign test chính xác.

| Cấu hình | Gold context | Top-5 truy hồi | Chênh (CI 95%) | p |
|---|---|---|---|---|
| Qwen Base | 1.71 | 1.71 | +0.00 (−0.27; +0.29) | 1.00 |
| Qwen few-shot | 1.76 | 1.63 | −0.12 (−0.37; +0.12) | .39 |
| Qwen FT s44 | 1.83 | 1.66 | −0.17 (−0.41; +0.05) | .23 |
| Llama Base | 1.49 | 1.37 | −0.12 (−0.34; +0.10) | .23 |
| Llama few-shot | 1.29 | 1.00 | **−0.29 (−0.56; −0.02)** | **.039** |
| Llama FT s44 | 1.34 | 1.51 | +0.17 (−0.12; +0.46) | .34 |

Cột gold context của FT là điểm seed 44 trên validation. Seed 44 được chấm thêm ở đợt 5 để so cùng seed với RQ3, vì các đợt RQ2 trước chấm seed 42. Nếu so lệch seed (gold seed 42, RQ3 seed 44), Llama FT trông như giảm −0.32 (p .021). Thực ra đó là khác biệt giữa hai seed: trên gold context, Llama FT seed 44 từ chối sai 12/41 câu, còn seed 42 chỉ 2.

**Độ đúng theo mức truy hồi trúng đoạn gold.** Top-5 chứa đủ đoạn gold ở 30 câu, chứa một phần ở 5 câu và không chứa đoạn nào ở 6 câu.

| Cấu hình | Đủ (30) | Một phần (5) | Không (6) |
|---|---|---|---|
| Qwen Base / few-shot / FT | 1.97 / 1.87 / 1.87 | 1.40 / 1.40 / 1.60 | 0.67 / 0.67 / 0.67 |
| Llama Base / few-shot / FT | 1.67 / 1.23 / 1.67 | 0.80 / 0.40 / 2.00 | 0.33 / 0.33 / 0.33 |

**Kết luận.**
- Dùng top-5 của RRF30 + rerank thay cho gold context không làm điểm giảm có ý nghĩa, trừ Llama few-shot (−0.29, p .039). Llama few-shot vốn đã có xu hướng từ chối quá mức.
- Phần điểm mất tập trung ở những câu truy hồi trượt. Khi top-5 có đủ đoạn gold, Qwen giữ độ đúng 1.87–1.97.
- Trong RQ3, Llama FT hơn Llama few-shot rõ: +0.51 độ đúng, p .001.
- Giữa ba cấu hình Qwen không có khác biệt có ý nghĩa.

## Giới hạn

- n = 41, và chỉ có 6 câu truy hồi trượt hoàn toàn. CI rộng, nên các chênh dưới khoảng 0.3 điểm không phân biệt được với 0.
- Điểm đo mức khớp với đáp án gold; người chấm và judge không xem nguồn. Cách đo này giống RQ2 (xem mục giới hạn trong [README RQ2](../rq2/README.md)). Nếu model trả lời đúng theo một đoạn truy hồi khác đoạn gold, câu trả lời vẫn có thể bị chấm thấp.
- Chỉ có một seed FT (44). Ở RQ2, seed của Llama cho kết quả rất khác nhau.
- 3 prompt của Llama vượt giới hạn đầu vào 1888 token. Hai kernel Llama Base và FT của RQ3 nâng giới hạn này lên 2048 bằng một cell trong notebook (`MAX_SEQUENCE_TOKENS` = 2336), không sửa code trong repo.
- Dữ liệu đầu ra không có điểm tương đồng của từng đoạn, nên dòng "Độ tương đồng" trong prompt được đặt cố định 12.0000, giống phần kiểm tra ViQuAD.

## Dữ liệu và lượt chạy

**Toàn bộ bằng chứng công khai** ở [dataset Kaggle `letrongnhan/trunglam-rq3-evidence`](https://www.kaggle.com/datasets/letrongnhan/trunglam-rq3-evidence). Dataset gồm:
- top-5 và đầu vào sinh câu trả lời;
- câu trả lời của 6 cấu hình, cùng câu trả lời FT seed 44 trên gold context;
- ca chấm và đầu ra của 3 judge, kết quả chia ca;
- phiếu của 3 người chấm và key mã mù;
- điểm cuối và bảng so sánh.

`MANIFEST.json` trong dataset có SHA-256 của từng file, manifest này có SHA-256 `11648520…`. Điểm cuối tính lại từ dataset bằng `python -m evaluation.final_scores` khớp từng byte.

Các dataset dùng khi chạy (riêng tư, tài khoản `letrongnhan`); nội dung của chúng đã nằm trong dataset bằng chứng ở trên:
- Gói ngữ cảnh: `trunglam-rq3-context-v1`, file `rq3-context.jsonl` có SHA-256 `020823a6…`.
- Đầu vào sinh câu trả lời: `trunglam-rq3-gen-input-v1`, manifest có SHA-256 `17bfb681…`.
- Sáu kernel sinh câu trả lời: `rq3-gen-{qwen2b,llama3b}-{base,fewshot,ft44}`, dùng notebook `rq2-test.ipynb` ở chế độ `--test-dir`, code commit `03ff197`.
- Ca chấm: `trunglam-rq3-judge-{qwen,llama}`, mỗi bộ 123 ca. Judge code commit `1afce8d1`.
- Đợt 4 có 45 phiếu người chấm. Đợt 5 (FT seed 44 trên gold context) có 19 phiếu, ca chấm ở dataset `trunglam-rq2-judge-ft44`.

Cách chạy lại (trong thư mục rq2, `E` là thư mục đã tải dataset bằng chứng):

```bash
python -m evaluation.final_scores --judges $E/judge/rq3-qwen --judges $E/judge/rq3-llama \
  --cases $E/judge/rq3-qwen/judge_cases.json --cases $E/judge/rq3-llama/judge_cases.json \
  --metadata $E/context/rq3-gen-input.metadata.jsonl \
  --sheets $E/human/rq3-An.tsv $E/human/rq3-Huy.tsv $E/human/rq3-Nhan.tsv \
  --key $E/human/rq3-key.tsv --out rq3-final-scores.json
```

## Ghi chú về phiên bản câu hỏi

Top 5 cho RQ3 được ghim vào lượt RQ1 notebook v24, run `trunglam-rq1-kaggle-expanded-20261207T030316Z-d502bf3e` (dataset v7, câu hỏi bản trước v8), file `predictions.jsonl` SHA-256 `f2db3d77467c…` (đầy đủ trong `context/rq3-context.manifest.json` của dataset bằng chứng), corpus SHA-256 `4cd701051ea2c51d41aee9b5f4387ce7f98660f7c1e552ea0b9c3fde9f8aafa4`. Không còn file nào của lượt v20/v21; chủ dự án duyệt ghim v24 ngày 2026-12-10. Chọn v25 sẽ đổi 3/41 dòng, v26–v28 đổi 5/41 dòng. Gói ngữ cảnh gồm 41 dòng validation có đáp án. Dataset v8 (2026-12-09) viết lại 8 câu hỏi và sửa đáp án của 4 câu khác. Trong đó 10 mã nằm trong dữ liệu RQ2: tám mã thuộc train và hai mã thuộc validation (`tl-manual-q061`, `tls_q129`). Với hai mã validation này, top 5 được tính trên **câu hỏi bản cũ** và không được tính lại, còn câu hỏi và đáp án đưa vào model lấy theo RQ2 (đã cập nhật theo v8).
