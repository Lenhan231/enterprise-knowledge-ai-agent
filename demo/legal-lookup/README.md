# Demo Streamlit: trợ lý tra cứu điều luật

Prototype của hệ thống trong đồ án: nhập câu hỏi pháp lý tiếng Việt, trả về các điều luật liên quan nhất trong kho Zalo Legal (61.425 điều, 3.271 văn bản), kèm trích dẫn (văn bản, điều) và điểm.

Cấu hình giống cấu hình đã chọn trong `artifacts/zalo-legal` (đóng băng, demo không sửa gì ở đó):

1. `AITeamVN/Vietnamese_Embedding` (model công khai của AITeamVN, dùng nguyên bản, không phải embedding RQ2 của nhóm) đọc hết từng điều theo cửa sổ 510 token, bước 256 (MaxP), lấy top 30.
   Có thể chọn embedding thứ hai: **embedding RQ2 của Huy**, `EroEroz/zalo-legal-e5small-distill` seed 42 (e5-small 118M, fine-tune trên train Zalo + chưng cất từ AITeamVN, tiền tố `query: `/`passage: `, cửa sổ MaxP theo tokenizer của nó như thí nghiệm G). Dense riêng trên test Zalo: nDCG@10 0,786, so với 0,854 của AITeamVN MaxP. Mỗi embedding có index riêng trong `.cache/` (lần đầu chọn RQ2 phải mã hoá kho thêm một lần, nhanh hơn nhiều vì model nhỏ).
2. Xếp lại top 30 bằng một trong hai reranker (MaxP):
   - `AITeamVN/Vietnamese_Reranker` (model công khai, 568M), nDCG@10 0,887 trên 788 câu test Zalo;
   - reranker RQ3 do nhóm chưng cất từ `AITeamVN/Vietnamese_Reranker`, bản cắt từ vựng (25M, seed 42), nhanh hơn khoảng 3 lần;
   - hoặc không xếp lại (0,854).

Kích thước (trọng số FP16): embedding AITeamVN 568M tham số ~1.083 MB, embedding RQ2 118M ~224 MB, reranker AITeamVN 568M ~1,1 GB, reranker RQ3 25,1M ~48 MB (~96 MB FP32); lấy từ README của RQ2, RQ3. App hiện bảng này ở thanh bên, cạnh từng cấu hình và trong bảng chấm nhanh.

Model và revision lấy từ `artifacts/zalo-legal/rq1/config.py`; code cửa sổ chép từ `rq4/scripts/rq4_fix.py` và `rq3/rerank.py` (xem `core.py`).

## Chạy trên máy

Cần Python 3.10–3.12 (torch chưa có bản cho 3.14), khoảng 6 GB đĩa, nên có GPU NVIDIA. Tiến trình chiếm khoảng 6 GB RAM khi nạp reranker 568M: tắt bớt ứng dụng hoặc tăng pagefile nếu máy báo "paging file is too small". Từ thư mục gốc của repo:

```bash
py -3.12 -m venv .venv-demo                # macOS/Linux: python3.12 -m venv .venv-demo
.venv-demo\Scripts\activate          # Windows; macOS/Linux: source .venv-demo/bin/activate
pip install torch --index-url https://download.pytorch.org/whl/cu124   # bỏ dòng này nếu không có GPU
pip install -r demo/legal-lookup/requirements.txt
streamlit run demo/legal-lookup/app.py
```

Đã thử trên RTX 3060 Laptop (6 GB): lần đầu mã hoá mất khoảng 23 phút, file index 171 MB; sau đó mỗi câu mất khoảng 0,9 s truy hồi + 1,3 s xếp lại với aiteamrr, hoặc 0,25 s với RQ3.

Lần chạy đầu tải kho Zalo từ Hugging Face và model, rồi mã hoá toàn bộ kho một lần (GPU khoảng 15–30 phút, CPU có thể vài giờ). Kết quả lưu ở `demo/legal-lookup/.cache/`, các lần sau mở ngay. Reranker RQ3 tải từ output công khai của kernel Kaggle `ltrngnhn/zalo-rq3-test` khi chọn lần đầu.

Tab **So sánh cấu hình** chạy cùng một câu hỏi qua nhiều cấu hình (embedding AITeamVN / RQ2 Huy × reranker AITeamVN / RQ3 / không rerank), mỗi cấu hình một cột, kèm độ trễ. Bên dưới có nút chấm nhanh các cấu hình đã chọn trên một mẫu 10–100 câu test Zalo (nDCG@10, FE@5 = số câu có đủ mọi điều đúng trong top 5, Hit@1, ms/câu). Đây là số minh hoạ trên máy; số chính thức của báo cáo vẫn là số trên đủ 788 câu trong `artifacts/zalo-legal`. Chọn cả 6 cấu hình thì app nạp cùng lúc 4 model, cần thêm RAM.

Nút "Lấy một câu hỏi mẫu" chọn ngẫu nhiên một câu trong tập test Zalo; khi đó điều luật khớp nhãn được đánh dấu ✅.

Kiểm tra nhanh phần tách cửa sổ: `cd demo/legal-lookup && python -m pytest -q test_core.py`.
