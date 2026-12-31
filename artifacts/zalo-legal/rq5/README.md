# RQ5: Tài liệu doanh nghiệp qua toàn bộ luồng upload

> **Trạng thái 25/12/2026.** Xong phần 1 (7 cấu hình) và phần 2 (rewrite), gồm cả tốc độ trên VPS. Đo thêm model trả phí của Voyage để tham khảo. Cấu hình chọn cho server là **D**, theo [luật sửa ngày 25/12/2026](#sửa-luật-chọn-cấu-hình-25122026). Chưa làm phần 3 (câu trả lời của LLM). Số đầy đủ: [ket-qua.md](ket-qua.md). Bản tương tác: [dashboard RQ5](https://claude.ai/artifact/EVK7exB2fxaC859AgcpytS).
>
> Trong báo cáo, thư mục này là **RQ3** (xem [bảng đối chiếu](../README.md#đối-chiếu-với-báo-cáo)).

## Kết quả chính

![9 cấu hình trên 100 tài liệu: V2 0.843, V1 0.744, B 0.736, C 0.698, E 0.664, D 0.621, S0 0.599, F 0.526, G 0.453](hinh/tong-quan.svg)

Điểm là nDCG@10 trên 85 câu có đáp án: từ 0 đến 1, đoạn đúng đứng càng cao thì điểm càng cao. Thời gian là median mỗi câu của bước tìm và rerank, chưa gồm LLM, mạng và database (V1, V2 có tính mạng).

- Mỗi file được cắt thành nhiều đoạn (**chunk**). **Embedding** tìm các đoạn gần câu hỏi. **Reranker** đọc lại 30 đoạn đầu và xếp hạng lại (rerank). **Rewrite** là cho LLM viết lại câu hỏi trước khi tìm.
- **B** = `aiteam` + `aiteamrr`. **C** = `aiteam` + reranker nhỏ của nhóm. **D** = embedding nhỏ + reranker nhỏ, đều của nhóm. **E** = embedding nhỏ của nhóm + `aiteamrr`. **F** = chỉ `aiteam`. **G** = chỉ embedding nhỏ của nhóm. **S0** = hai model gốc, chưa fine-tune. **V1**, **V2** = model trả phí của Voyage, đo thêm sau khi đã biết điểm 7 cấu hình kia nên chỉ để tham khảo, xem [ghi chú](#ghi-chú-về-v1-v2-model-trả-phí-của-voyage). `aiteam` và `aiteamrr` là embedding và reranker công khai của AITeamVN.
- **CI 95%** là khoảng tin cậy. Nếu nó chứa 0 thì chưa đủ để kết luận hai bên khác nhau.

| Mã | Không rewrite | Có rewrite | Rewrite thêm, CI 95% | GPU nhà (s) | CPU nhà (s) | CPU VPS (s) |
|---|---|---|---|---|---|---|
| V2 | 0.843 | 0.880 | +0.038 [0.005; 0.074] | – | – | 1.7 (API) |
| V1 | 0.744 | 0.747 | +0.003 [−0.032; 0.038] | – | – | 0.36 (API) |
| B | 0.736 | 0.767 | +0.032 [−0.011; 0.077] | 0.82 | 50.0 | 132.2 |
| C | 0.698 | 0.738 | +0.040 [0.003; 0.080] | 0.23 | 5.2 | 12.2 |
| E | 0.664 | 0.718 | +0.054 [0.005; 0.107] | 0.81 | 51.4 | 172.7 |
| D | 0.621 | 0.698 | +0.077 [0.034; 0.125] | 0.22 | 5.1 | 11.0 |
| S0 | 0.599 | 0.643 | +0.045 [−0.003; 0.100] | 0.22 | 5.2 | 13.3 |
| F | 0.526 | 0.567 | +0.041 [−0.000; 0.085] | 0.02 | 0.15 | 0.43 |
| G | 0.453 | 0.520 | +0.067 [0.024; 0.114] | 0.01 | 0.04 | 0.14 |

![Reranker cộng thêm bao nhiêu điểm trên Zalo và trên tài liệu doanh nghiệp; điểm trước và sau khi bật rewrite](hinh/reranker-rewrite.svg)

- **D so với S0** (so sánh chính, không rewrite): +0.023, CI 95% [−0.051; 0.090]. Dự đoán "D hơn S0" chưa được xác nhận.
- **Luật gốc chọn C:** trong 7 cấu hình chạy trên máy của nhóm, B cao nhất, nhưng CI của B − C chứa 0 ([−0.012; 0.086]) và C nhanh hơn.
- **Luật sửa ngày 25/12/2026 chọn D:** thêm điều kiện về tốc độ upload và tốc độ trả lời trên VPS, vì mã hóa file bằng `aiteam` quá chậm. Luật được sửa sau khi đã biết điểm, xem [Sửa luật chọn cấu hình](#sửa-luật-chọn-cấu-hình-25122026).
- **Rewrite** giúp chủ yếu ở câu teencode, sai chính tả, không dấu. Phần này là thăm dò.
- Các cột thời gian là lượt không rewrite: GPU 100 câu, CPU 10 câu, V1 và V2 gọi API từ VPS 100 câu. B và E dùng cùng reranker và gần bằng nhau trên máy nhà. Trên VPS chúng đo ở hai lúc khác nhau, web chạy cùng lúc, nên đừng kết luận E chậm hơn B. Câu đã viết lại: [questions-rewritten.csv](questions-rewritten.csv).

### Tốc độ trên VPS

![Giây mỗi câu trên VPS: G 0.14, V1 0.36, F 0.43, V2 1.7, D 11.0, C 12.2, S0 13.3, B 132.2, E 172.7](hinh/toc-do.svg)

#### Nhiều người hỏi cùng lúc và RAM (đo 25/12/2026)

Đo trên web đang deploy, gọi thẳng dịch vụ embedding và reranker bằng [`run/vps_load.py`](run/vps_load.py). Script tự gửi 5 yêu cầu cùng lúc, không có người dùng thật. Chỉ tính mã hóa câu hỏi và rerank, **chưa gồm tìm trong database, LLM và mạng**. Mỗi ô ghi lượt 1 / lượt 2, đơn vị giây.

| Cấu hình | Số đoạn rerank | 1 người, median 3 câu | 5 người: câu xong đầu tiên | 5 người: câu xong thứ ba | 5 người: câu xong cuối |
|---|---|---|---|---|---|
| D | 30 | 24.8 / 38.8 | 31.9 / 33.1 | 103.5 / 135.8 | 162.3 / 238.3 |
| D | 20 | 15.0 / 30.4 | 18.3 / 36.6 | 53.6 / 89.3 | 88.6 / 136.8 |
| D | 10 | 7.9 / 14.6 | chưa đo | chưa đo | chưa đo |
| C | 30 | 21.9 / 54.9 | 41.6 / 36.6 | 124.4 / 121.5 | 212.4 / 223.7 |
| C | 20 | 12.2 / 64.2 | 39.4 / 37.8 | 83.7 / 112.5 | 128.5 / 172.6 |
| C | 10 | 22.1 / 26.8 | chưa đo | chưa đo | chưa đo |

- **5 người cùng lúc thì phải xếp hàng.** Ở cả hai lượt, câu xong cuối luôn quá 60 giây, là giới hạn web chờ một câu.
- **Rerank ít đoạn hơn thì nhanh hơn** với D: ở cả hai lượt, 10 đoạn mất chưa tới một nửa thời gian của 30 đoạn. Phép đo này không chấm chất lượng. Điểm giảm bao nhiêu được tính riêng từ thứ hạng đã lưu ([`fewer_candidates.py`](fewer_candidates.py), nDCG@10, 85 câu): so với 30 đoạn, D giảm 0.008 khi còn 20 đoạn (khoảng 95% chứa 0) và 0.072 khi còn 10 đoạn; C giảm 0.023 và 0.054.
- **Đừng so C với D từ bảng này.** Hai lượt cùng script lệch nhau tới 5 lần (C, 20 đoạn: 12.2 và 64.2 giây), và C có ô 10 đoạn chậm hơn 20 đoạn. Lúc đo không có ai hỏi trên web; chưa rõ nguyên nhân.
- **Đừng so với cột "CPU VPS" ở trên** (D 11.0 s, C 12.2 s): cột đó dùng 10 câu hỏi khác và chạy model trực tiếp, không qua dịch vụ của web.
- Chỉ có 3 câu hỏi. Lượt 1 bắt đầu ngay sau khi khởi động lại hai dịch vụ.

| RAM của tiến trình trong lượt 2 | Embedding | Reranker nhỏ |
|---|---|---|
| D | 1.22–1.24 GB | 0.96–1.13 GB |
| C, khi embedding nhỏ vẫn còn trong RAM | 2.72–2.75 GB | 1.01–1.13 GB |

- Số này là PSS của tiến trình, đọc mỗi khoảng 20 giây. **Không dùng các dòng `RAM` mà script in ra cho C:** chúng bỏ sót phần model đọc thẳng từ ổ đĩa, nên cùng một cấu hình mà lần 1.46 GB, lần 2.63 GB.
- Ghi chú trong script nói web đang chạy `aiteam`. Lúc đo, web chạy embedding nhỏ của nhóm.
- Số gốc: [`results/vps/load/`](results/vps/load/). VPS có 6 vCPU, 11.7 GB RAM, không GPU.

### Thời gian mã hóa của model embedding

![So ba model embedding và Voyage: thời gian mã hóa kho, dung lượng vector, thời gian mã hóa một câu hỏi](hinh/embedding.svg)

Mã hóa là đổi chữ thành vector để tìm. Thời gian một câu ghi median / p95, đơn vị ms.

| Model | Cấu hình | Cả kho 3.147 chunk, GPU | Cả kho, CPU VPS | Một câu, GPU nhà | Một câu, CPU nhà | Một câu, CPU VPS | Vector cả kho | Số chiều | VRAM lúc mã hóa kho |
|---|---|---|---|---|---|---|---|---|---|
| e5-small RQ2 (nhóm) | G, D, E | 11.5 s | 1427.2 s (24 phút) | 10.2 / 15.3 | 31.2 / 68.5 | 126.0 / 138.8 | 2.30 MB | 384 | 311 MB |
| multilingual-e5-base gốc | S0 | 20.6 s | 3743.2 s (1 giờ 2 phút) | 11.2 / 19.9 | 83.8 / 110.9 | 292.6 / 412.0 | 4.61 MB | 768 | 705 MB |
| aiteam | F, C, B | 51.3 s | 9794.9 s (2 giờ 43 phút) | 18.3 / 28.4 | 136.9 / 186.4 | 426.5 / 480.6 | 6.15 MB | 1024 | 1287 MB |
| voyage-4-large (API) | V1, V2 | – | 151.3 s, chỉ tính lúc gọi | – | – | 340.8 / 715.8, có mạng | 6.15 MB | 1024 | – |

- Thời gian một câu lấy từ lượt G, S0 và F, không rewrite: GPU 100 câu, CPU 10 câu.
- Cả kho trên CPU VPS: đo 24/12/2026 bằng [`run/encode_corpus.py`](run/encode_corpus.py), 5 luồng, 16 chunk mỗi lượt, một lần cho mỗi model, web vẫn chạy. Vector khớp bản GPU (cosine thấp nhất 0.99979). Số gốc: [`results/vps/encode/`](results/vps/encode/).
- **Chưa đo** mã hóa cả kho trên CPU máy nhà. Các lượt tìm trên CPU dùng lại vector đã mã hóa bằng GPU.

### Ghi chú về V1, V2: model trả phí của Voyage

**V1** = `voyage-4-large`. **V2** = V1 + `rerank-3`. Cùng chunk, cùng câu hỏi, cùng cách lấy 100 chunk gần nhất rồi giữ 30, và cùng cách chấm như 7 cấu hình, gọi API từ VPS ngày 24/12/2026. **Đo thêm sau khi đã biết điểm 7 cấu hình kia, nên chỉ để tham khảo** và không tham gia luật chọn cấu hình.

- **V2 cao nhất trong 9 cấu hình:** hơn B +0.107 [0.049; 0.167] khi không rewrite, +0.113 [0.053; 0.175] khi có rewrite. Hơn D +0.222 [0.149; 0.298] và +0.182 [0.114; 0.257].
- **V1 so với B:** chưa kết luận được bên nào hơn, cả khi có và không có rewrite. V1 gom được nhiều đoạn đúng hơn (recall@30 0.974 so với 0.846).
- **V1 so với D:** hơn +0.123 [0.049; 0.203] khi không rewrite. Khi có rewrite thì +0.049 [−0.028; 0.131], chưa đủ để kết luận.
- **Thời gian mỗi câu từ VPS, gồm đường mạng:** V1 0.36 s. V2 1.7 s, nhưng số này không so được: tài khoản API chưa gắn thẻ thanh toán bị giới hạn tốc độ, nên mỗi câu phải chia bước xếp hạng lại thành hai lệnh.
- **Mã hóa cả kho:** 151 s tính riêng lúc gọi API, không tính lúc chờ giới hạn. Vector 6.15 MB. VRAM và số tham số không đo được, vì model nằm bên Voyage.
- **Token:** cả kho khoảng 1.69 triệu token, làm một lần. `rerank-3` khoảng 16.600 token mỗi câu, tức khoảng 0.83 USD cho 1.000 câu theo giá ngày 24/12/2026.
- Dùng Voyage thì tài liệu và câu hỏi phải gửi cho công ty khác. Bảy cấu hình kia chạy trên máy của nhóm. Bảng đầy đủ: [ket-qua.md](ket-qua.md).

## Câu hỏi

Khi tài liệu doanh nghiệp nhiều định dạng đi qua luồng upload thật của hệ thống (đọc chữ, OCR, cắt chunk), thứ hạng các cấu hình truy hồi ở RQ1–RQ4 có còn giữ không, và hệ thống trả lời đúng, có nguồn, đúng quyền tới mức nào?

## Khác gì RQ4

RQ4 đã thử ngoài miền luật, nhưng trên các bộ công khai có sẵn văn bản sạch. RQ5 bắt đầu từ file gốc, nên tính cả lỗi đọc file, OCR, bảng và cắt chunk. RQ5 cũng thử hai việc RQ1–RQ4 không đo: từ chối khi không có đáp án và chặn theo role.

## Dữ liệu

100 tài liệu công khai (chính sách, manual, hỗ trợ khách hàng, quy trình nội bộ), nằm trong [`files/`](files/), 100 câu hỏi, 3 người gán nhãn. Chỉ để test, không train. Cách làm: [HUONG_DAN.md](HUONG_DAN.md).

## Phần 1: tìm kiếm, 7 cấu hình

Mọi cấu hình dùng cùng 3.147 chunk do luồng upload thật tạo ra (512 token, gối 256; SHA-256 của file chunk: `4810e97f0ad56f5c…`), cùng câu hỏi gốc, cùng máy. Chỉ khác model.

| Mã | Embedding | Reranker | Vai trò |
|---|---|---|---|
| S0 | multilingual-e5-base | mMiniLM gốc | Model công khai mặc định |
| G | e5-small RQ2 | không | Gọn nhất |
| D | e5-small RQ2 | mMiniLM RQ3 | Pipeline nhỏ của nhóm |
| E | e5-small RQ2 | aiteamrr | Embedding nhỏ, reranker mạnh |
| F | aiteam | không | Embedding công khai mạnh |
| C | aiteam | mMiniLM RQ3 | Embedding mạnh, reranker nhỏ |
| B | aiteam | aiteamrr | Tốt nhất ở RQ4, cần GPU |

B đến G giữ mã của bảng độ trễ RQ4. RQ2 và RQ3 dùng seed 42, là bản đã khai báo trên hệ thống.

[`run_retrieval.py`](run_retrieval.py) gọi thẳng `RetrievalService` của `main` (commit `bd9dde3f`): chuẩn hóa số tiền, lấy 100 chunk gần nhất, giữ 30, rồi rerank kiểu MaxP: chunk cộng câu hỏi dài hơn 512 token thì chia thành nhiều cửa sổ và lấy điểm cao nhất. Chỉ bảng vector được thay bằng bản trong bộ nhớ với cùng luật phân quyền. Vì vậy thời gian đo **không gồm** mạng, database và LLM. Phần này không gọi API nào.

**Chất lượng** (85 câu có đáp án):

- **Chính: nDCG@10.** So sánh chính: **D với S0** (fine-tune có giúp trên tài liệu doanh nghiệp không).
- **FE@5:** top 5 có, cho **mỗi** trích đoạn bằng chứng, ít nhất một chunk chứa nó ([`evidence.json`](evidence.json)). Chunk gối nhau nên một trích đoạn có thể nằm ở vài chunk.
- **hit@1:** đoạn đứng đầu có chứa bằng chứng không.
- **recall@30:** số phụ. Tỷ lệ chunk bằng chứng nằm trong top 30.

Hiệu hai cấu hình: tính trên từng câu rồi lấy mẫu lại 10.000 lần (bootstrap theo cặp) để có CI 95%. Các câu hỏi về cùng tài liệu được lấy cùng nhau (gom cụm theo tài liệu). Báo riêng file có chữ và file scan/ảnh.

**Phần cứng:** tổng thời gian mỗi câu (median, p95); mã hóa câu hỏi; tìm; rerank; số cặp rerank mỗi câu; VRAM đỉnh (không gồm chỉ mục); dung lượng chỉ mục; thời gian mã hóa kho; số tham số. Đo trên GPU (100 câu, FP16) và CPU 4 luồng (10 câu, FP32), từng câu một. Đo thêm trên CPU của VPS (10 câu, 5 luồng như production, web vẫn chạy). Máy chạy là RTX 2060, nên không ghép chung bảng với số T4 của RQ4.

## Phần 2: bước rewrite, tắt và bật trên cả 7 cấu hình

**Đổi ngày 23/12/2026, sau khi xem điểm phần 1, trước khi viết lại câu nào:** bản đầu chỉ thử trên một cấu hình đã chốt. Nhóm quyết định đo cả 7.

1. Rewrite dùng nguyên chỉ dẫn mặc định của `main` ở `bd9dde3f`. `main` sau đó (`51c0064a`) thêm vài chữ teencode, trong đó `bn` và `r` có trong đề RQ5, nên **không** dùng bản đó.
2. Mỗi câu được LLM viết lại một lần và lưu lại ([`rewrite.py`](rewrite.py)). Cả 7 cấu hình dùng chung các câu này.
3. So bật với tắt trên từng cấu hình: bốn chỉ số như phần 1, cùng chunk bằng chứng, bootstrap như trên. Báo riêng nhóm teencode/sai chính tả/không dấu và nhóm viết chuẩn. Có 7 phép so, nên một CI lẻ không chứa 0 chưa đủ để kết luận.
4. Báo thời gian LLM thêm vào, và số câu bị tách làm hai (tìm hai lần).
5. **Luật gốc để chọn cấu hình** cho phần 3 (ghi ngày 23/12/2026, trước khi chạy, commit `88505109`): nDCG@10 cao nhất ở phần 1; nếu CI 95% của hiệu với một cấu hình nhanh hơn chứa 0 thì chọn cái nhanh hơn, và ghi rõ là chọn vì tốc độ, không phải "tương đương".

Phần này được thiết kế sau khi xem điểm phần 1 trên cùng bộ câu hỏi, nên chỉ mang tính thăm dò.

### Sửa luật chọn cấu hình (25/12/2026)

**Sửa sau khi đã xem điểm và sau khi chạy C trên web.** Luật gốc (mục 5) chỉ xét điểm và thời gian mỗi câu, nên ra C. Khi dùng thật, upload file với embedding `aiteam` quá chậm. Vì vậy nhóm thêm hai điều kiện, đều đo trên CPU của VPS. Cấu hình không đạt đủ cả hai thì bị loại; các cấu hình còn lại được chọn theo luật gốc:

- **Upload:** ít nhất 90 trên 100 file của bộ này mã hóa xong trong 1 phút. Chưa tính đọc file và OCR.
- **Trả lời:** tìm và rerank không quá 60 giây mỗi câu (median), vì web phải trả lời xong trong 60 giây.

| Embedding | Cấu hình | Giây mỗi chunk | File điển hình, 13 chunk | File dài nhất, 298 chunk | Số file xong trong 1 phút | Đạt upload |
|---|---|---|---|---|---|---|
| e5-small RQ2 (nhóm) | D, E, G | 0.45 | 6 s | 2.3 phút | 97 / 100 | có |
| multilingual-e5-base gốc | S0 | 1.19 | 15 s | 5.9 phút | 82 / 100 | không |
| aiteam | B, C, F | 3.11 | 40 s | 15.5 phút | 60 / 100 | không |

- **Bị loại vì upload:** B, C, F và S0.
- **Bị loại vì trả lời chậm:** E (172.7 s mỗi câu). B cũng không đạt điều kiện này (132.2 s).
- **Còn lại:** D (11.0 s) và G (0.14 s). D hơn G 0.168, CI 95% [0.109; 0.226], không chứa 0, nên **chọn D**.

Cần biết khi đọc kết quả này:

- File điển hình là file có số chunk ở giữa (median) trong 100 file. Thời gian mỗi file là số chunk của file nhân với tốc độ trung bình của lượt mã hóa cả kho ([`results/vps/encode/`](results/vps/encode/)), không đo riêng từng file.
- Hai mốc này đặt sau khi đã biết điểm và thời gian, và mốc upload quyết định kết quả: nếu chỉ đòi file điển hình xong trong 1 phút thì `aiteam` đạt và luật vẫn ra C. Vì vậy chọn D là quyết định vận hành, không phải kết quả kiểm định.
- Chọn D thì mất điểm: D kém C 0.077 [0.018; 0.143] và kém E 0.043 [0.003; 0.083].
- [ket-qua.md](ket-qua.md) ghi cả hai luật. Script [`run/export_md.py`](run/export_md.py) vẫn in câu kết luận cũ, chỉ theo luật gốc, nên chạy lại script thì phải sửa lại câu đó.

## Phần 3: câu trả lời của LLM

Đủ 100 câu, trên cấu hình đã chốt: độ đúng (đúng, một phần, sai), trích dẫn đúng, tỷ lệ từ chối đúng (10 câu), số lần lộ thông tin sai role (5 câu). Ghi lại model LLM, nút rewrite và các cài đặt khác trước khi chạy.

**Upload:** số file đọc thành công trên 100, theo từng định dạng.

## Cách chấm

- Giống Zalo Legal: đáp án có sẵn, máy tự so. Chunk chứa trích đoạn bằng chứng = `1`, mọi chunk khác = `0`. Không chấm tay từng đoạn.
- Trích đoạn nằm trong `questions.csv`, đã được ba người duyệt. Phần nối trích đoạn với chunk ([`evidence.json`](evidence.json)) do script làm, riêng Q070 và Q072 nối tay; đã commit trước khi chạy.
- Một trích đoạn nằm ở vài chunk gối nhau thì mọi chunk đó đều là `1`.
- **Đổi so với thiết kế đầu (23/12/2026, sau khi chạy, trước khi tính điểm):** bản đầu định cho ba người chấm top 10 của 7 cấu hình (2.315 đoạn). Nhóm bỏ vì quá nhiều. [`pool.py`](pool.py) và [`label_page.py`](label_page.py) vẫn giữ để chấm tay một phần nếu cần.

## Hạn chế biết trước

- 100 câu chỉ thấy được chênh lệch lớn. Không kết luận "tương đương" từ việc không thấy khác biệt.
- Chunk khác cũng chứa đáp án nhưng không phải bằng chứng đã chọn vẫn bị tính là 0. Điểm có thể thấp hơn thực tế, và mức thiệt của mỗi cấu hình có thể khác nhau.
- Không đo mức đồng ý giữa người chấm (kappa) về việc từng đoạn có liên quan hay không.
- 5 câu phân quyền chỉ để phát hiện lỗi, không chứng minh an toàn.
- Tài liệu lấy từ cơ quan nhà nước, Odoo và Wikimedia, không phải của doanh nghiệp tư nhân. PPTX, XLSX, CSV và phần lớn bản scan được dựng lại từ trang web.
- S0 dùng e5-base, D dùng e5-small, nên hai bên khác cả cỡ model chứ không chỉ khác fine-tune.
- Câu hỏi do AI viết từ chính tài liệu, người chỉ duyệt lại. Ở nhiều câu, tên cơ quan hoặc năm có trong câu hỏi nhưng không có trong chunk trả lời.
- Q070: phần giấy tờ sở hữu bị OCR đọc mất, nên không chunk nào chứa đủ trích đoạn.
- Tài liệu có sẵn trên mạng, nên model công khai có thể đã thấy khi pretrain.

## Cần chốt trước khi chạy

- [ ] 7 cấu hình, seed 42; so sánh chính D với S0
- [ ] Cách tính FE@5
- [ ] Cách chốt một cấu hình cho phần 2 và 3
- [x] Chấm bằng bằng chứng đã duyệt, không chấm tay (23/12/2026, trước khi tính điểm)
- [x] Dự đoán (23/12/2026, ghi trước khi chạy và trước khi có nhãn): **D hơn S0** ở nDCG@10

Ghi chú 25/12/2026: ba ô đầu chưa từng được đánh dấu. Nội dung của chúng đã có trong bản thiết kế commit trước khi chạy (`88505109`, 23/12/2026). Sau khi biết điểm, nhóm đổi hai chỗ: phần 2 chạy cả 7 cấu hình (23/12), và luật chọn cấu hình có thêm hai điều kiện (25/12).

## Phép thử thêm: BM25, số candidates và số đoạn cho LLM (31/12/2026)

Làm sau khi đã xem điểm phần 1 và 2, trên cùng 85 câu. Chỉ đo cặp D: điểm trên GPU máy nhà, thời gian trên GPU máy nhà và CPU VPS. Không đo câu trả lời của LLM. Ứng dụng chưa tìm theo cách này.

| Candidates, có rewrite | Chỉ embedding: nDCG@10, câu đủ bằng chứng trong 6 đoạn | BM25 + embedding |
|---|---|---|
| 30 | 0.698, 67 | **0.741, 73** |
| 40 | 0.704, 68 | 0.754, 73 |
| 50 | 0.714, 70 | 0.760, 73 |

- **Cách trộn, chốt trước khi xem điểm:** 100 chunk đầu của embedding và 100 chunk đầu của BM25 (k1 1.2, b 0.75), RRF k = 60, hai bên ngang nhau. Rerank như cũ.
- **Vì sao 6 đoạn:** một lần viết lại câu hỏi cộng một lần trả lời phải dưới 7.000 token input, mức mà gói miễn phí của Groq từng từ chối (ghi trong `rag_service.py` của `main`). Ước tính 2.4 ký tự mỗi token: 6 đoạn thì cả 100 câu đều vừa, 7 đoạn thì 24 câu vượt.
- **Điểm, khoảng tin cậy, số token:** [`results/candidates/scores.txt`](results/candidates/scores.txt). Thời gian của hai lượt "embedding 30" trong đó là của ngày 23/12; đo lại ngày 31/12 thì là 254 ms (không rewrite) và 281 ms (có rewrite), nên hãy so 302 ms của hybrid với 281 ms.
- **Trên CPU VPS**, 10 câu có rewrite, 30 candidates, hai lượt chạy liền nhau: chỉ embedding 10.1 s, thêm BM25 9.8 s (median, chưa gồm lệnh gọi rewrite). BM25 thêm khoảng 0.1 s; phần chênh còn lại là dao động của reranker. Script: [`run/vps-candidates.sh`](run/vps-candidates.sh).
- **Chạy lại:** [`run_candidates.py`](run_candidates.py) (cần GPU và model), rồi [`score_candidates.py`](score_candidates.py) (không cần GPU).

## Code và kết quả đã lưu

- [`results/`](results/): thời gian và khóa model của từng lượt (`*.meta.json`), điểm phần 1 (`home/scores.json`), điểm phần 2 (`home-rewrite/rewrite-vs-off.json`). `home` là máy nhà, `vps` là VPS; `voyage` là V1 và V2 gọi API từ VPS; đuôi `-rewrite` là lượt có rewrite.
- [`run/`](run/): script đã dùng. `real.sh`, `rewrite.sh`, `rewrite-cpu.sh` chạy trên máy nhà; `vps-setup.sh`, `vps-cpu.sh`, `vps-voyage.sh` chạy trên VPS; `compare_rewrite.py` so tắt và bật rewrite; `export*.py` tạo `ket-qua.md` (`export_voyage_md.py` viết phần Voyage); `dash/` là dashboard và hình của README (`data.py` gom số, `pictures.py` vẽ `hinh/`); `slides/` là 3 slide RQ5.
- [`run/data/`](run/data/): code tạo bộ dữ liệu. `up.sh`, `gpu.sh`, `cpu.sh` dựng bản chạy riêng của hệ thống; `drive.py` upload 100 file qua API thật (`full.sh` chạy bằng GPU, `ocr_fix.sh` đọc lại file scan bằng CPU, `finish_fix.sh` gộp); `export_chunks.py` xuất và kiểm chunk; `src.py`, `dump.py`, `q.py` tạo câu hỏi bản đầu (`questions.v1.csv`); `revise.py` sửa theo người duyệt; `qc.py`, `make_evidence.py` tạo `evidence.json`; `review/` là trang duyệt.
- Đường dẫn trong các file `.sh` là của máy đã chạy, cần sửa trước khi dùng. Các file `.py` chạy từ thư mục làm việc có `run/real`, `run/real-rewrite`.
- [`chunks-512-256-fixed-ocr.jsonl`](chunks-512-256-fixed-ocr.jsonl): 3.147 chunk mà mọi lượt đã dùng. `results/*/*.jsonl`: thứ hạng từng câu của mỗi lượt.
- Chấm lại phần 1, không cần GPU: `python score.py --questions questions.csv --evidence evidence.json --runs results/home --documents documents.csv --styles question_styles.csv --out scores.json`.
- Tính lại điểm khi reranker đọc 20 hoặc 10 đoạn, không cần GPU: `python fewer_candidates.py` (kết quả: [`results/home/fewer-candidates.json`](results/home/fewer-candidates.json)).
- [`voyage.py`](voyage.py): gọi API của Voyage, đọc key từ biến môi trường `VOYAGE_API_KEY`. Chấm V1, V2 như trên với `--runs results/voyage`.
- **Không** có trong repo: model, key, và file ghi từng lệnh gọi Voyage.
