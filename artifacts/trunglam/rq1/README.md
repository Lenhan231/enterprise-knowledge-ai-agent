# RQ1 — So sánh phương pháp truy hồi

Bảy phương pháp truy hồi chạy trên cùng một kho 619 đoạn và 399 câu hỏi đã biết. Chỉ số chính `full_evidence@5`: top 5 chứa đủ mọi đoạn của ít nhất một bộ bằng chứng. Đây là đánh giá chẩn đoán, không có tập dev/test riêng cho RQ1: mọi số đo trên cùng 399 câu. "Tập test 72 câu" nhắc trong tài liệu là tập giữ lại của RQ2/RQ3; cả 72 câu đều thuộc bộ v5 và nằm trong 399 câu này (xem [Giới hạn](DATA_METHOD.md#giới-hạn)).

- Dữ liệu: [dataset Kaggle](https://www.kaggle.com/datasets/ltrngnhn/trunglam-rq1-eval-20261205) v8. Cách tạo, kiểm nhãn và giới hạn: [DATA_METHOD.md](DATA_METHOD.md).
- Chạy lại: [notebook Kaggle](https://www.kaggle.com/code/ltrngnhn/trunglam-rq1-expanded-eval-20261205) hoặc [hướng dẫn](../docs/CODE_GUIDE.md#tai-lap).

## Kết luận

- **BM25 + dense RRF top-30 + rerank** đứng đầu: 343/399, nên được chọn cho RQ3.
- Chênh lệch với ba phương pháp kế tiếp **không có ý nghĩa thống kê** (McNemar, hiệu chỉnh Holm): TF-IDF + rerank p = 1,000, TF-IDF p = 0,643, BM25 p = 0,435.
- Trên 53 câu multi-chunk, TF-IDF đạt 28 câu còn phương pháp được chọn đạt 19; chênh lệch này cũng không có ý nghĩa (p = 0,375).
- Cần càng nhiều đoạn thì điểm càng giảm mạnh.
- **Kiểm chéo trên bộ public Zalo Legal:** phương pháp này cũng đứng nhất, và ở đó hơn BM25 có ý nghĩa thống kê. Thứ hạng các phương pháp còn lại không giữ nguyên. [Chi tiết](#kiểm-chéo-trên-bộ-public-zalo-legal)

## Kết quả (Kaggle CPU, FP32)

Lượt chạy `trunglam-rq1-20261209T051707Z-5f2e031e` (notebook Kaggle phiên bản 28), dataset v8.

| Phương pháp | full_evidence@5 | CI 95% | Recall@5 | MRR@5 | nDCG@5 | Hit@1 | Hit@5 |
|---|---:|---:|---:|---:|---:|---:|---:|
| BM25 + dense RRF top-30 + rerank | 343/399 (85,96%) | 82,71%–89,22% | 0,9002 | 0,8122 | 0,8109 | 0,7243 | 0,9549 |
| TF-IDF top-20 + rerank | 342/399 (85,71%) | 82,21%–88,97% | 0,8895 | 0,8169 | 0,8095 | 0,7368 | 0,9424 |
| TF-IDF | 332/399 (83,21%) | 79,20%–86,72% | 0,8634 | 0,7504 | 0,7572 | 0,6466 | 0,9148 |
| BM25 | 330/399 (82,71%) | 78,95%–86,22% | 0,8649 | 0,7844 | 0,7818 | 0,7043 | 0,9248 |
| BM25 + TF-IDF + dense RRF | 309/399 (77,44%) | 73,43%–81,45% | 0,8020 | 0,6660 | 0,6721 | 0,5414 | 0,8747 |
| BM25 + dense RRF | 272/399 (68,17%) | 63,66%–72,68% | 0,7169 | 0,5990 | 0,6000 | 0,4837 | 0,7995 |
| Dense | 171/399 (42,86%) | 38,35%–47,37% | 0,4615 | 0,3871 | 0,3810 | 0,3008 | 0,5338 |

### Theo số đoạn cần tìm đủ

| Phương pháp | 1 đoạn | 2 đoạn | 3 đoạn | 5+ đoạn |
|---|---:|---:|---:|---:|
| BM25 + dense RRF top-30 + rerank | 295/307 | 45/76 | 3/13 | 0/3 |
| TF-IDF top-20 + rerank | 293/307 | 47/76 | 2/13 | 0/3 |
| TF-IDF | 282/307 | 46/76 | 4/13 | 0/3 |
| BM25 | 284/307 | 43/76 | 3/13 | 0/3 |
| BM25 + TF-IDF + dense RRF | 268/307 | 39/76 | 2/13 | 0/3 |
| BM25 + dense RRF | 241/307 | 29/76 | 2/13 | 0/3 |
| Dense | 158/307 | 12/76 | 1/13 | 0/3 |

### Theo nguồn câu hỏi

| Phương pháp | v5 | multichunk_v6r5 |
|---|---:|---:|
| BM25 + dense RRF top-30 + rerank | 324/346 | 19/53 |
| TF-IDF top-20 + rerank | 324/346 | 18/53 |
| TF-IDF | 304/346 | 28/53 |
| BM25 | 305/346 | 25/53 |
| BM25 + TF-IDF + dense RRF | 290/346 | 19/53 |
| BM25 + dense RRF | 258/346 | 14/53 |
| Dense | 163/346 | 8/53 |

### Vì sao rerank trượt

Tính trên các câu cấu hình rerank thiếu bằng chứng trong khi BM25 hoặc TF-IDF đủ.

| Phương pháp | Pool thiếu | Rerank đẩy tụt | Đoạn ngắn | Khác |
|---|---:|---:|---:|---:|
| TF-IDF top-20 + rerank | 0 | 17 | 0 | 4 |
| BM25 + dense RRF top-30 + rerank | 4 | 7 | 0 | 12 |

## Kiểm chéo trên bộ public Zalo Legal

Lý do chọn bộ này, ba dự đoán ghi trước và giới hạn khi so: [DATA_METHOD.md](DATA_METHOD.md#vì-sao-đo-thêm-trên-bộ-public-zalo-legal). Cùng bảy phương pháp, cùng tham số, cùng code chấm; 61.425 điều luật, 788 câu hỏi (tập test), notebook Kaggle `rq1-zalo-public-eval`.

**Lượt chạy chính thức:** `trunglam-rq1-20261209T071214Z-a963afca` (notebook Kaggle `rq1-zalo-public-eval` phiên bản 2, commit code `b9b073d0`, CPU FP32). Lượt chạy đầu (commit `5e142c86`, cấu trúc code cũ) cho kết quả giống hệt ở mọi chỉ số.

| Phương pháp | full_evidence@5 | CI 95% | Recall@5 | MRR@5 | nDCG@5 | Giây mỗi câu |
|---|---:|---:|---:|---:|---:|---:|
| BM25 + dense RRF top-30 + rerank | 631/788 (80,08%) | 77,16%–82,61% | 0,8008 | 0,6306 | 0,6731 | 17,0 |
| BM25 | 596/788 (75,63%) | 72,59%–78,43% | 0,7570 | 0,5673 | 0,6147 | 0,6 |
| TF-IDF top-20 + rerank | 574/788 (72,84%) | 69,67%–76,02% | 0,7297 | 0,6041 | 0,6352 | 3,1 |
| TF-IDF | 442/788 (56,09%) | 52,66%–59,52% | 0,5622 | 0,4124 | 0,4494 | 0,6 |
| BM25 + TF-IDF + dense RRF | 418/788 (53,05%) | 49,49%–56,48% | 0,5317 | 0,3345 | 0,3831 | 13,1 |
| BM25 + dense RRF | 284/788 (36,04%) | 32,74%–39,34% | 0,3610 | 0,2438 | 0,2724 | 12,5 |
| Dense | 153/788 (19,42%) | 16,75%–21,95% | 0,1948 | 0,1453 | 0,1574 | 11,8 |

- **Phương pháp được chọn ở Trung Lâm cũng đứng nhất ở Zalo.** Ở Zalo nó hơn BM25 có ý nghĩa thống kê (McNemar–Holm p = 0,007), hơn TF-IDF + rerank (p < 0,001), khác với Trung Lâm nơi chỉ hơn 1 câu.
- **Thứ hạng ở giữa không giữ nguyên.** TF-IDF tụt từ hạng 3 (Trung Lâm) xuống hạng 4, cách xa BM25; TF-IDF + rerank đứng sau BM25.
- **Trộn thêm dense bằng RRF làm kém đi** so với BM25 đứng riêng, ở cả hai bộ, **khi dùng encoder MiniLM**. Với encoder lớn hơn điều này không còn đúng ở Trung Lâm (xem [encoder lớn hơn](#thay-encoder-lớn-hơn-thăm-dò)).
- **Vì sao TF-IDF + rerank trượt:** chủ yếu do ứng viên đầu vào thiếu đáp án (92 câu; chỉ 75,76% câu có đáp án trong 20 ứng viên), không phải rerank xếp sai.
- **Chậm:** phương pháp tốt nhất tốn khoảng 17 giây mỗi câu trên CPU, BM25 dưới 1 giây.

### Đặt cạnh các model embedding đã công bố

[GreenNode](https://huggingface.co/GreenNode/GreenNode-Embedding-Large-VN-Mixed-V1) tự công bố nDCG@5 trên cùng bản dữ liệu: M3-Embedding 73,70; multilingual-e5-large 64,17; vietnamese-bi-encoder 59,10; multilingual-e5-small 58,32. Họ so các model embedding với nhau, còn RQ1 so các cách truy hồi, nên chỉ dòng **Dense** của đề tài tương ứng với bảng đó. Hai bên không chạy cùng môi trường và trang của họ không nêu cách đo, nên chỉ dùng làm mốc tham khảo.

Dòng Dense của đề tài (nDCG@5 0,1574) thấp hơn hẳn các model đó. Vì vậy kết luận "BM25 hơn dense" của RQ1 chỉ đúng với model embedding nhỏ đã chọn (`paraphrase-multilingual-MiniLM-L12-v2`), không phải với dense nói chung. Các model chuyên luật fine-tune trên chính bộ Zalo không so được.

## So với dataset v7

v8 chỉ viết lại 8 câu hỏi theo ghi chú rà của người; đoạn văn và nhãn giữ nguyên. Trên 391 câu không sửa, không câu nào đổi đạt/trượt ở bất kỳ phương pháp nào. Trên 8 câu đã sửa, có 8 lượt (câu × phương pháp) chuyển từ trượt sang đạt và 2 lượt ngược lại. Phương pháp được chọn không đổi. Vì câu được sửa sau khi đã biết kết quả v7, mức tăng điểm không được trình bày như cải tiến của phương pháp.

Điểm của các phương pháp dùng model neural có thể xê dịch nhỏ giữa các lượt CPU, nên khi trích dẫn dùng đúng một lượt. Top 5 đã đóng băng cho RQ3 giữ nguyên, không lấy lại từ lượt này.

## Bản đồ code

```
rq1/
├── config.py        mọi tham số và danh sách bảy phương pháp
├── run.py           điểm vào: nạp dữ liệu → chạy 7 phương pháp → chấm → ghi kết quả
├── methods/         bảy phương pháp truy hồi (engine)
│   ├── lexical.py     1 BM25, 2 TF-IDF
│   ├── dense.py       3 dense (MiniLM)
│   ├── fusion.py      4-5 trộn bằng RRF
│   └── rerank.py      6-7 xếp lại bằng cross-encoder
├── evaluation/      chấm điểm
│   ├── metrics.py     metric từng câu, bootstrap, McNemar–Holm, chọn phương pháp
│   ├── diagnose.py    vì sao rerank trượt
│   └── report.py      ghi metrics.json, predictions.jsonl…
├── tools/           phần phụ trợ
│   ├── data.py        đọc bốn file dữ liệu và kiểm chúng khớp nhau
│   ├── zalo.py        chuyển bộ Zalo sang đúng bốn file đó
│   ├── runtime.py     chọn thiết bị, đặt seed
│   └── output.py      ghi file, in tiến độ
├── extra/           phần thêm ngoài phần đóng băng (độ vững, encoder lớn hơn), xem bên dưới
├── results/         metrics.json và predictions.jsonl của các lượt chạy chính thức
└── notebook/        notebook Kaggle
```

Muốn xem một phương pháp chạy thế nào thì mở đúng file trong `methods/`. Muốn đổi một con số thì chỉ mở `config.py`. `run.py` chỉ gọi từng bước, không chứa thuật toán.

## Chạy lại trên máy

Cần tài khoản Kaggle (tải dataset cần đăng nhập) và Internet (tải model theo revision ghim). Chạy từ **gốc repo**, khoảng 15 phút trên CPU; lock kéo bản PyTorch có CUDA (vài GB) kể cả khi chỉ có CPU.

```bash
kaggle datasets download ltrngnhn/trunglam-rq1-eval-20261205 -p data-rq1 --unzip
uv sync --project artifacts/trunglam/rq1 --locked --python 3.11
uv run --project artifacts/trunglam/rq1 --locked --python 3.11 python artifacts/trunglam/rq1/run.py \
  --dataset-root data-rq1 --device cpu --output-root artifacts/trunglam/rq1/runs
```

Bộ Zalo: chuyển dữ liệu public sang đúng bốn file rồi chạy cùng lệnh (khoảng vài giờ trên CPU, 61.425 điều luật; đã kiểm bốn file ra khớp SHA-256 của lượt chính thức):

```bash
uv run --project artifacts/trunglam/rq1 --locked --python 3.11 python artifacts/trunglam/rq1/tools/zalo.py data-zalo
uv run --project artifacts/trunglam/rq1 --locked --python 3.11 python artifacts/trunglam/rq1/run.py \
  --dataset-root data-zalo --device cpu --output-root artifacts/trunglam/rq1/runs
```

`--check-only` chỉ kiểm dữ liệu. Dữ liệu hoặc kernel Kaggle đang để riêng tư (ví dụ notebook `rq1-extra-embeddings`, bản sao đã có trong `notebook/`) sẽ được cấp theo yêu cầu cho hội đồng. Phương pháp BM25/TF-IDF dùng thêm `src/core/retrieval/lexical.py` của repo, nên không copy riêng thư mục `rq1/`. Bản kiểm độc lập trên máy sạch (2026-12-10) chạy lại cho đúng từng chữ số mọi bảng của README này. Số GPU chưa kiểm, số công bố là CPU FP32. Kết quả chính thức của các lượt chạy nằm ở [`results/`](results/) (`metrics.json`, `run_config.json`, `predictions.jsonl`). Lưu ý môi trường: các lượt Trung Lâm và Zalo trên Kaggle chạy trong image Kaggle (torch 2.11 CPU), còn `uv.lock` ghim torch 2.14; bản kiểm độc lập trên `uv.lock` cho kết quả Trung Lâm trùng từng chữ số, Zalo chưa ai chạy lại ngoài Kaggle. Tham số `--output-root` mặc định là `/kaggle/working/runs`; ngoài Kaggle luôn truyền `--output-root` như trên.

## Các tham số chính

Tất cả nằm trong [`config.py`](config.py). Không có tập dev riêng để chọn các tham số này, và việc chọn phương pháp cho RQ3 diễn ra như sau:

- Sáu phương pháp đầu có kết quả ngày 05/12. **Phương pháp thứ 7 (BM25 + dense RRF top-30 + rerank) được thêm ngày 06/12, sau khi đã thấy kết quả sáu phương pháp đó**, vì nó khớp sơ đồ hệ thống của đề tài. Commit thêm nó (`a44a8ac4`) tự gọi là "pre-registered"; cách gọi đó không đúng và tài liệu không dùng lại.
- Con số 20 và 30 ứng viên không chọn trên tập dev nào.
- Nó hơn phương pháp hạng hai 1 câu (343 so với 342, p = 1,0), nên đọc là **ngang nhóm đầu**, được chọn vì khớp kiến trúc, không phải vì thắng có ý nghĩa. Bộ Zalo (đo sau, với dự đoán ghi trước) cho nó đứng nhất rõ hơn.
- Phương pháp được chọn trên cả 399 câu, trong đó có các câu RQ3 dùng làm validation.

| Phương pháp | Tham số |
|---|---|
| Chung | Trả top 5, seed 42, chạy CPU FP32 |
| BM25 | k1 = 1,2; b = 0,75 |
| TF-IDF | Cụm 1–2 từ, sublinear tf, chuẩn L2, chỉ fit trên kho văn bản |
| Dense | `paraphrase-multilingual-MiniLM-L12-v2` (revision cố định), đầu vào tối đa 512 token, batch 8 |
| Trộn RRF | Điểm mỗi danh sách = 1 / (60 + hạng), các danh sách trọng số bằng nhau |
| Rerank | `mmarco-mMiniLMv2-L12-H384-v1` (revision cố định); phương pháp 6 xếp lại 20 ứng viên đầu của TF-IDF, phương pháp 7 xếp lại 30 ứng viên đầu của phương pháp 4 |
| Chấm điểm | Bootstrap 2.000 lần theo câu, CI 95% |

Mỗi lượt chạy ghi lại toàn bộ tham số này vào `run_config.json` cùng SHA-256 của `config.py`.

## Phân tích bổ sung ngoài phần đóng băng

Mục này **không đổi** kết quả đã đóng băng. Nó trả lời hai câu hỏi hội đồng có thể hỏi. Code ở [`extra/`](extra/), chạy từ file `results/trunglam-v8/predictions.jsonl`.

### Bỏ các câu đáng ngờ thì thứ hạng có đổi không

Ba nhóm câu đáng ngờ: 22 câu từng bị một bộ rà tự động từ chối (2026-12-04, nay có thể đã sửa), 13 câu có ít nhất một trong ba người chấm đánh dấu sửa hoặc bỏ, và 16 câu có đoạn đáp án trùng y hệt một đoạn khác không được gán nhãn.

| Kịch bản | Số câu | BM25 + dense + rerank (được chọn) | TF-IDF + rerank | TF-IDF | BM25 | Thứ tự 3 đầu | p so với BM25 (chưa hiệu chỉnh) |
|---|---:|---:|---:|---:|---:|---|---:|
| Kết quả đóng băng (399 câu) | 399 | 343 (86,0%) | 342 | 332 | 330 | được chọn > TF-IDF+rerank > TF-IDF | 0,07 |
| Coi đoạn trùng y hệt là đúng (399 câu) | 399 | 343 (86,0%) | 342 | 333 | 330 | được chọn > TF-IDF+rerank > TF-IDF | 0,07 |
| Bỏ 22 câu từng bị bộ rà tự động từ chối | 377 | 322 (85,4%) | 321 | 312 | 310 | được chọn > TF-IDF+rerank > TF-IDF | 0,10 |
| Bỏ 13 câu có ít nhất 1 người chấm đánh dấu sửa/bỏ | 386 | 330 (85,5%) | 329 | 320 | 318 | được chọn > TF-IDF+rerank > TF-IDF | 0,10 |
| Bỏ 16 câu có đoạn đáp án trùng y hệt đoạn khác | 383 | 328 (85,6%) | 327 | 320 | 317 | được chọn > TF-IDF+rerank > TF-IDF | 0,13 |
| Bỏ tất cả các nhóm trên | 348 | 294 (84,5%) | 293 | 288 | 285 | được chọn > TF-IDF+rerank > TF-IDF | 0,21 |

- **Thứ hạng không đổi ở cả sáu kịch bản.** Phương pháp được chọn vẫn hạng 1, TF-IDF + rerank hạng 2, TF-IDF hạng 3. Bốn phương pháp còn lại cũng giữ thứ tự.
- **Khoảng cách giữa các phương pháp đầu vẫn không có ý nghĩa thống kê** (p chưa hiệu chỉnh từ 0,07 đến 0,21, cột cuối; README ở trên báo giá trị đã hiệu chỉnh Holm). Bỏ câu nghi ngờ không làm hình ảnh tốt lên hay xấu đi.
- **Kết luận dùng được cho hội đồng:** các câu nhãn đáng ngờ đã biết không giải thích được thứ hạng. Điểm của phương pháp được chọn dao động 84,5% đến 86,0%, và không có kịch bản nào làm nó mất hạng 1. Đếm đoạn trùng y hệt là đúng chỉ thêm 1 câu cho TF-IDF và 1 câu cho BM25 + TF-IDF + dense.
- Cách này vẫn dùng chính 399 câu, nên không thay thế được một tập kiểm do người khác soạn. Bộ Zalo mới đóng vai trò đó.

### Thay encoder lớn hơn (thăm dò)

Câu hỏi: nếu thay MiniLM bằng encoder lớn hơn thì kết luận đổi không? Chạy ngày 2026-12-10, notebook Kaggle `rq1-extra-embeddings` (commit code `582caac2`, lúc đó các file nằm ở `artifacts/trunglam/rq1-extra/` và nay đã chuyển vào `rq1/extra/`, nội dung không đổi; CPU FP32, cùng 399 câu v8, cùng reranker, cùng cách chấm). Đây là **phần thăm dò ngoài bảy phương pháp đóng băng**; bảng đóng băng vẫn dùng MiniLM. Chưa chạy trên Zalo vì 61.425 điều luật quá nặng cho CPU. Kết quả: [`results/embeddings/`](results/embeddings/).

| Encoder | Dense | BM25 + dense RRF | BM25 + dense RRF top-30 + rerank |
|---|---:|---:|---:|
| MiniLM (đóng băng) | 171 (42,86%) | 272 (68,17%) | 343 (85,96%) |
| multilingual-e5-base | 302 (75,69%) | 334 (83,71%) | 339 (84,96%) |
| bge-m3 | 308 (77,19%) | 341 (85,46%) | 340 (85,21%) |

(Đủ bằng chứng trên 399 câu. CI 95% khoảng ±4 điểm phần trăm; chi tiết trong `metrics.json`.)

- **Dense yếu là do MiniLM.** Cùng cách chấm, dense riêng lẻ tăng từ 171 lên 302 và 308 câu (p < 0,001 so với MiniLM).
- **Trộn dense bằng RRF không còn làm kém đi:** BM25 + bge-m3 đạt 341, cao hơn BM25 đứng riêng (330) về số câu và ngang phương pháp được chọn (343). Hơn BM25 25 câu và kém 14 câu (McNemar chưa hiệu chỉnh p = 0,11), nên đọc là ngang, không phải hơn có ý nghĩa.
- **Rerank không còn thêm giá trị rõ khi encoder tốt:** với bge-m3, trước và sau rerank là 341 và 340. Với MiniLM rerank cứu từ 272 lên 343 vì nó bù cho encoder yếu.
- **Đầu bảng vẫn quanh 340–343 (85–86%).** Phương pháp đầy đủ với encoder lớn hơn không hơn MiniLM có ý nghĩa (4 câu hơn, 7 câu kém với bge-m3, p = 0,55). Có vẻ có một trần quanh 85–86% do nhãn và câu hỏi, không phải do encoder.
- **Cách nói trong báo cáo:** phương pháp được chọn không phải duy nhất tốt; hệ thống ít phụ thuộc vào encoder khi đã có rerank, và kết luận "dense kém hơn BM25" chỉ đúng với encoder nhỏ. Cái giá: encoder lớn chậm hơn (bge-m3 khoảng 1,6 giây/câu chỉ riêng dense, so với MiniLM khoảng 0,16 giây/câu trong lượt đóng băng).

## Đóng băng RQ1 (2026-12-09)

Từ ngày này **không đổi dữ liệu, tham số hay code truy hồi của RQ1**. Muốn đổi phải tạo phiên bản mới và ghi lý do, không ghi đè.

| Thành phần | Giá trị |
|---|---|
| Dữ liệu Trung Lâm | Dataset Kaggle `ltrngnhn/trunglam-rq1-eval-20261205` phiên bản 8 |
| SHA-256 `corpus.jsonl` | `4cd701051ea2c51d41aee9b5f4387ce7f98660f7c1e552ea0b9c3fde9f8aafa4` |
| SHA-256 `queries.jsonl` | `f675a63af03837fc2ce2ee9dcc1cf4a385c775ecdf9da7c6ccaa0f4b34709287` |
| SHA-256 `qrels.tsv` | `3e104494fd5b652714b86fe643807114684520530434c9e91aa890af0052a849` |
| SHA-256 `evidence_bundles.jsonl` | `46de6999d482374b993c013f667335e821308aedf36d7f889c0235e59ba32525` |
| Lượt chạy Trung Lâm | `trunglam-rq1-20261209T051707Z-5f2e031e`, notebook Kaggle phiên bản 28, commit code `d2dd1789` |
| Dữ liệu Zalo | Hugging Face `GreenNode/zalo-ai-legal-text-retrieval-vn`, revision `12d76d4d04b94ceada970fcfbe7fec20bfa97389`; SHA-256 sau chuyển đổi: corpus `2f5b1898c06d…`, queries `55c70a05ad00…`, qrels `9d41bcfe3475…`, bộ bằng chứng `6d961b169af0…` |
| Lượt chạy Zalo | `trunglam-rq1-20261209T071214Z-a963afca`, notebook phiên bản 2, commit code `b9b073d0` |
| Phương pháp chọn cho RQ3 | `hybrid_bm25_dense_rrf30_mminilm_rerank_top5`, top 5 đã đóng băng lấy từ lượt v20/v21 (dataset trước v8), không tính lại |

Kết quả Trung Lâm giống hệt qua ba lượt chạy trên cùng dữ liệu v8 (phiên bản 26, 27 và 28, tổng 2.793 dòng top 5 không lệch dòng nào). Zalo giống hệt qua hai lượt chạy.
