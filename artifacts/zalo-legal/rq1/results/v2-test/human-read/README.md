# Đọc tay 50 câu `aiteam` trượt (phiếu cho người đọc)

**Trạng thái 17/12/2026:** người đọc 1 = Nhân, người đọc 2 = Huy, đều điền đủ 50 câu ([phieu-doc.csv](phieu-doc.csv)). Chạy `python kappa.py` ra tỉ lệ đồng ý 0,760 (38/50 câu) và Cohen's κ 0,698 (κ đo mức đồng ý sau khi trừ phần trùng do ngẫu nhiên).

**Ghi chú 18/12:** cột `nhom_thong_nhat` đã điền, hồ sơ đóng băng.
- 38 câu hai người đồng ý giữ nguyên nhóm.
- 12 câu lệch (số thứ tự 7, 12, 18, 19, 21, 26, 29, 39, 40, 43, 45, 50) do **Claude đề xuất** theo định nghĩa mã nhóm, sau khi đối chiếu vị trí đoạn trả lời với độ dài token và top 5. **Chủ đề tài đã chốt ngày 18/12/2026.**
- Phân bố sau thống nhất: A 16, C 9, K 8, D 7, B 6, M 3, E 1.
- Câu 18, 26, 29, 43, 45 (Điều 15 Nghị định 100/2019): đoạn trả lời nằm ở khoảng ký tự 1.100–1.650 của điều dài 1.709 token, nên phần lớn vẫn nằm trong 512 token đầu và không xếp A.
- Câu 19: đoạn trả lời ở khoản 6 cuối điều (590 token), nằm sau token 512, xếp A.
- Câu 7: điều có nhãn không có con số phần trăm nào, xếp D nhưng đáng xem lại là nhãn đáng ngờ.

Kết quả và so sánh với bản của Claude ở [rq1/README.md](../../../README.md#đọc-tay-các-câu-trượt-câu-con-1c).

**Hướng dẫn đọc** (viết trước khi đọc, đã làm xong ngày 17/12; giữ lại để biết hai người đã đọc theo cách nào). Đây là việc ưu tiên cao nhất (P0) của đợt rà soát 17/12: phân loại lỗi do người đọc, không dựa vào phân loại của Claude. Phiếu này **không kèm nhãn của AI**; đừng mở bảng nhóm lỗi trong [`../../../README.md`](../../../README.md#đọc-tay-các-câu-trượt-câu-con-1c) trước khi đọc xong.

1. Mở [`failures-aiteam-fulltext.md`](failures-aiteam-fulltext.md), đọc từng câu theo `stt` (câu hỏi, điều có nhãn kèm hạng, top 5 của `aiteam`), **toàn văn**. Bản cũ [`../failures-aiteam.md`](../failures-aiteam.md) cắt mỗi điều ở 700 ký tự: 45/53 điều đúng bị cắt, ở 42/50 câu, nên không đủ để đọc. Hai file cùng 50 câu, cùng thứ tự, seed 42 và qrels. Độ dài token của từng điều đúng: [`gold-token-length.md`](gold-token-length.md).
   - Với câu xếp nhóm `A`, ghi vào lý do đoạn trả lời câu hỏi nằm ở khoản/điểm nào và có nằm sau token 512 không (dò bằng bảng độ dài; điều ≤ 510 token thì không thể là do cắt).
2. Điền vào [`phieu-doc.csv`](phieu-doc.csv): mã nhóm và một câu lý do. Hai người đọc độc lập thì mỗi người điền cột của mình, không xem cột kia.
3. Mã nhóm:
   - `A` đáp án nằm sâu trong điều dài dạng liệt kê
   - `B` đúng văn bản, sai điều
   - `C` nhãn đáng ngờ: điều trả về trả lời được câu hỏi, hoặc khớp hơn điều có nhãn
   - `D` câu hỏi đời thường, phải suy luận mới nối được với điều luật
   - `M` câu có nhiều điều đúng, chỉ tìm được một phần
   - `E` bản trùng chữ của điều đúng đứng trên
   - `K` khác (ghi rõ ở lý do)
4. Cột `nhan_dang_ngo`: ghi `co` nếu người đọc cho rằng nhãn gốc sai. **Không sửa qrels**; chỉ báo số câu.
5. Có hai người đọc: chạy `python kappa.py` để ra Cohen's κ trước khi ngồi thống nhất, rồi điền `nhom_thong_nhat`.

Sau khi đọc: cập nhật bảng đếm trong rq1/README.md bằng số của người, ghi tên người đọc, κ, và so với phân loại của Claude.
