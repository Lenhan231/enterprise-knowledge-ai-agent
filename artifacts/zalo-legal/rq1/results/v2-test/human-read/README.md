# Đọc tay 50 câu `aiteam` trượt (phiếu cho người đọc)

**Trạng thái 17/12/2026:** người đọc 1 = Nhân, đã điền đủ 50 câu ([phieu-doc.csv](phieu-doc.csv)); kết quả và so sánh với bản của Claude ở [rq1/README.md](../../../README.md#đọc-tay-các-câu-trượt-câu-con-1c). Chưa có người đọc 2, nên chưa chạy `kappa.py`. Trang điền phiếu trên claude.ai (bản toàn văn, tự lưu, xuất CSV đúng định dạng) dùng được cho người đọc 2.

Mục P0 của rà soát 17/12: phân loại lỗi do người đọc, không dựa vào phân loại của Claude. Phiếu này **chưa có nhãn của AI**; đừng mở bảng nhóm lỗi trong [`../../../README.md`](../../../README.md#đọc-tay-các-câu-trượt-câu-con-1c) trước khi đọc xong.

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
