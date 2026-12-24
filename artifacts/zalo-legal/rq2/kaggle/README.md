# Kaggle (T4) cho RQ2

**Dò lưới siêu tham số (grid), 2026-12-12** (AITeamVN, xem [`../README.md`](../README.md) mục "Thay đổi sau khi chạy"): một kernel cho mỗi ô, tức mỗi tổ hợp learning rate, skip-top và seed. Lệnh: `grid.sh <lr> <skip-top> <seed> <thư mục tạm> push` (slug `zalo-rq2-aiteam-lr<lr>-skip<k>-s<seed>`, dấu chấm đổi thành gạch). Kaggle cấp 2×T4 → batch toàn cục 64. Mỗi ô ~4–9 giờ (dừng sớm), nên một ô một kernel cho dưới 11 giờ. Model khác: `MODEL=bgem3 grid.sh ...`.

**Đưa code mới lên trước khi chạy tiếp (2026-12-12).** Trước khi push kernel tiếp theo (các ô grid còn lại, seed 43/44, bge-m3) phải đưa code mới lên dataset (`make_code_dataset.sh ... version`): kernel đọc bản mới nhất của dataset lúc push. Kernel đang chạy không bị ảnh hưởng: `run_kernel.py` chép code sang `/tmp/src` ngay khi bắt đầu, trước bước chạy thử (smoke).

**Seed 43 và 44 (2026-12-13)** chạy chung một kernel, mỗi seed một GPU, bằng `pair.sh <lr> <skip-top> <seedA> <seedB> <thư mục tạm> push` (slug `zalo-rq2-<model>-lr<lr>-skip<k>-s<A>s<B>`), xem [`../README.md`](../README.md) mục 6 của phần "Thay đổi sau khi chạy".

## Lượt đầu (2026-12-11)

Hai kernel riêng tư, GPU T4, có Internet (tải model từ Hugging Face, đã ghim revision). Mỗi kernel chạy `--smoke` trước (vài phút, bắt lỗi thư viện), rồi chạy thật. Chỉ train + dev; không tải test.

| Kernel | Model | Ước tính |
|---|---|---|
| `nguynhonggiahuy/zalo-rq2-a-bgem3` | `bgem3` | ~2–3 giờ |
| `nguynhonggiahuy/zalo-rq2-b-aiteam-e5` | `aiteam`, `e5base` | ~3–4 giờ |

Ước tính trước khi chạy (số đo sau này: trung vị 223 token, 17,6% điều dài hơn 510 token, xem thí nghiệm F trong [`../README.md`](../README.md)): điều luật dài trung vị 216 token, trung bình 261 (cắt ở 512); 19% dài hơn 512. Một lần mã hoá kho bằng model lớn trên T4 FP16 khoảng 15 phút; mỗi model cần 4 lần (model nền dùng chung cho đào negative và dev, 3 checkpoint). BM25 của 2.153 câu train ~0,5 giây/câu (CPU, chạy một lần mỗi kernel). Xa giới hạn 12 giờ.

```bash
export $(grep -E '^KAGGLE_API_TOKEN=' .env | xargs)
K="uvx --quiet --with six kaggle"
# 1. mã nguồn -> dataset riêng tư (lần sau: version)
KAGGLE="$K" bash artifacts/zalo-legal/rq2/kaggle/make_code_dataset.sh "$PWD" /tmp/rq2-stage create
# 2. kernel (tối đa 2 phiên GPU cùng lúc: xem `$K kernels list --mine` và `$K kernels status ...` trước)
$K kernels push -p artifacts/zalo-legal/rq2/kaggle/a-bgem3 --accelerator NvidiaTeslaT4
$K kernels push -p artifacts/zalo-legal/rq2/kaggle/b-aiteam-e5 --accelerator NvidiaTeslaT4
# 3. theo dõi, lấy kết quả
$K kernels status nguynhonggiahuy/zalo-rq2-a-bgem3
$K kernels output nguynhonggiahuy/zalo-rq2-a-bgem3 -p out-a
```

Kết quả trong `/kaggle/working/rq2/<mã>/`: `dev_metrics.json` (bảng base/ep1–3, dense và hybrid, McNemar so với base trên dev, checkpoint được chọn), `dev/*.jsonl` (xếp hạng top 100), `dev/*_score.json`, `mine_stats.json`, `negatives.jsonl` (chỉ ID), `train_stats.json` (thời gian, bộ nhớ đỉnh, loss), `run_config.json`, `model/` (checkpoint được chọn, FP16 safetensors). `rq2/smoke/` là lần chạy thử nhỏ, số không có nghĩa.
