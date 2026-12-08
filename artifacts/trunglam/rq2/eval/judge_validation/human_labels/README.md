# Phiếu chấm người cho RQ2

- **Bản đang dùng:** [Phiếu gộp 6 người, 50 ca](rq2-nhan-gop-6-nguoi-50-ca.csv).
- **Phiếu gốc:** [Nhân](phieu-rq2-nhan.csv), [An](phieu-rq2-an.csv), [Huy](phieu-rq2-huy.csv), [Lan](phieu-rq2-lan.csv), [Anh Thư](phieu-rq2-anh-thu.csv), [Dũng](phieu-rq2-dung.csv).
- **Thang điểm:** 0/1/2 theo [rubric](../rubric.md), cho bốn tiêu chí trên mỗi ca H01–H50.

## Cách gộp và khác biệt với bản cũ

Bản cũ gộp **3 người** (Nhân, An, Huy). Bản mới thêm **Lan, Anh Thư và Dũng**. Giữ nguyên 50 ca và thang 0/1/2. Mỗi ô chấm gộp riêng theo ID và tiêu chí: lấy mức có nhiều phiếu nhất; nếu hòa ở mức cao nhất thì chốt **1**. Có ba ô hòa: H32 (liên quan, 3–3), H38 (rõ ràng, 3–3) và H42 (độ đúng, 2–2–2).

So với bản cũ, **19/200 ô ở 16/50 ca đổi điểm**: độ đúng 7, liên quan 7, đủ ý 2 và rõ ràng 3. Phiếu gộp là mốc đối chiếu, không phải chân lý tuyệt đối.

Lượt Kaggle đã chạy vẫn dùng [phiếu gộp ba người ở commit đã ghim](https://github.com/Lenhan231/enterprise-knowledge-ai-agent/blob/714305fa3aa6ea8f53338c22859c5346083c5000/artifacts/trunglam/rq2/eval/judge_validation/human_labels/rq2-nhan-gop-50-ca.csv). Chưa đối chiếu lại điểm judge với phiếu sáu người.
