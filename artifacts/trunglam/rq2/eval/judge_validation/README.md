# Kiểm định 3 judge RQ2 trên 50 ca

Đây là bộ kiểm tra judge, **không phải** tập validation của Qwen. Phi-4, Mistral và Hermes đã chạy đủ 50 ca mỗi model, nhưng **chưa dùng bộ ba này để chấm Base/Fine-tuned**: bộ ba chỉ phát hiện 3/20 ca sai theo phiếu gộp.

## Mở đúng file

| File | Dùng để làm gì |
|---|---|
| [`rq2-judge-eval50.ipynb`](rq2-judge-eval50.ipynb) | Notebook Kaggle duy nhất: mỗi model một cell, cuối cùng có cell tổng hợp. |
| [`judge_eval50.py`](judge_eval50.py) | Code notebook gọi: sinh điểm, lưu từng ca, rồi đối chiếu với phiếu người. |
| [`holdout50.jsonl`](holdout50.jsonl) | 50 ca mô phỏng H01–H50: câu hỏi, đáp án chuẩn và câu cần chấm. |
| [`judge_prompt.md`](judge_prompt.md) | Prompt mới có ví dụ JSON, đã thử trên 7 ca Hermes lỗi định dạng. |
| [`rubric.md`](rubric.md) | Thang 0/1/2 cho độ đúng so với đáp án, liên quan, đủ ý và rõ ràng. Không chấm citation. |
| [`human_labels/`](human_labels/) | Ba phiếu dùng để tạo [phiếu gộp](human_labels/rq2-nhan-gop-50-ca.csv) (đa số, nếu cả ba khác nhau thì lấy 1). [Phiếu Lan](human_labels/phieu-rq2-lan.csv) lưu riêng, chưa đưa vào phiếu gộp. |
| [`judge.py`](judge.py) | So điểm đã có từ CSV/XLSX với phiếu người, không cần chạy lại model. |

Judge không xem phiếu người, đoạn nguồn hay danh tính model sinh câu trả lời. Đầu ra sai định dạng vẫn nằm trong mẫu số 50. Khi đủ ba điểm hợp lệ, điểm bộ ba để đối chiếu nhãn 0/1/2 là trung vị. Mức khớp của các cặp người chấm khoảng 73–76%, nên phiếu gộp là mốc đối chiếu, không phải chân lý tuyệt đối.

Lượt kiểm 50 ca giữ prompt cũ đã ghim theo commit và checksum trong notebook. Với prompt mới, Hermes có 7/7 đầu ra hợp lệ khi thử lại đúng 7 ca lỗi; chưa thử prompt mới trên cả 50 ca. Không gộp điểm giữa hai lượt. Notebook ghim runner và prompt; runner giữ nguyên phiên bản dữ liệu của lượt đã chạy. Nếu chỉnh judge dựa trên 50 ca này, không dùng lại chính bộ đó để tuyên bố kiểm định độc lập.
