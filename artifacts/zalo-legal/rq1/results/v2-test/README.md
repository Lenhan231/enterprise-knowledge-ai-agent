# RQ1 bản 2 trên test (788 câu, chỉ để có bảng số, không dùng để chọn baseline)

Kaggle kernel `anquocc/commit-6e30506`, notebook ghim `6e30506`.

- `metrics.json`: 51 cấu hình. **Trường `selection` ở đây là kết quả luật chọn khi áp lên test (`hyb_aiteam+aiteamrr`), chỉ để tham khảo.** Baseline chính thức cho RQ2–RQ4 là `aiteam`, chọn trên 240 câu dev (`../v2-dev-selection/metrics.json`, xem `../../README.md`).
- `run_config.json`: môi trường, model, băm dữ liệu.
- `collapsed_duplicates.json`: chấm lại sau khi gộp điều luật trùng chữ (`eval/score.py --collapse-duplicates` trên top 30; bỏ recall@100).
- `failures-aiteam.md`: 50 câu `aiteam` trượt (seed 42), dùng cho phần đọc tay (câu con 1c). Mỗi điều bị cắt ở 700 ký tự; bản toàn văn ở `human-read/`.
- [`human-read/`](human-read/README.md): phiếu đọc tay 50 câu của hai người và cách tính độ đồng ý.
- [`cluster-ci.md`](cluster-ci.md): khoảng tin cậy khi lấy mẫu theo cụm câu dùng chung điều luật (17/12).
- [`nd100-sensitivity.md`](nd100-sensitivity.md): chấm lại khi bỏ 206 câu thuộc Nghị định 100/2019 (16/12).
