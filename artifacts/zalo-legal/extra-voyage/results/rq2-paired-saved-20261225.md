# RQ2 của report: kiểm định cặp trên thứ hạng đã lưu (25/12/2026)

Chấm lại các file thứ hạng của những lần chạy trước, không chạy model nào. Script: `rq2_missing.py`, phần đầu. Hiệu là nDCG@10, mỗi cấu hình có 3 seed thì lấy trung bình 3 seed theo từng câu. CI95 là cluster bootstrap 10.000 lần (câu chung một gold thuộc một cụm). Đây là phân tích sau khi đã biết kết quả, không hiệu chỉnh so sánh nhiều lần.

Kiểm tra trước: 36/36 giá trị nDCG@10 của A, B, C, D, F, G (và E, Voyage ở nơi có) trên 5 bộ này khớp Table 6.27 của report. ALQAC và LegalBench chưa có ở đây vì nhãn của hai bộ chỉ nằm trên Kaggle; script Kaggle tính nốt.

Voyage trên Zalo cũng chờ lần chạy đó. D là RQ2+RQ3, S0 là e5-base + mMiniLM gốc, S0r là e5-base không rerank.

| Bộ | So sánh | Δ | CI95 | CI có chứa 0 | Số cụm |
|---|---|---:|---|---|---:|
| Zalo test | E − B | −0,003 | [−0,009; +0,002] | có | 442 |
| Zalo test | E − C | +0,028 | [+0,009; +0,046] | không | 442 |
| Zalo test | E − D | +0,031 | [+0,013; +0,049] | không | 442 |
| Zalo test | E − A | +0,033 | [−0,011; +0,093] | có | 442 |
| Zalo test | C − B | −0,031 | [−0,048; −0,012] | không | 442 |
| Zalo test | D − B | −0,034 | [−0,052; −0,014] | không | 442 |
| Zalo test | D − A | +0,001 | [−0,047; +0,070] | có | 442 |
| Zalo test | K − F | −0,073 | [−0,102; −0,048] | không | 442 |
| Zalo test | L − B | −0,001 | [−0,004; +0,003] | có | 442 |
| Zalo test | D − S0 | +0,108 | [+0,080; +0,139] | không | 442 |
| Zalo test | S0 − S0r | +0,072 | [+0,038; +0,104] | không | 442 |
| Zalo test | interaction D − E − C + B | −0,001 | [−0,005; +0,005] | có | 442 |
| ViRE | C − B | +0,002 | [−0,006; +0,010] | có | 304 |
| ViRE | D − B | +0,004 | [−0,005; +0,013] | có | 304 |
| ViRE | D − A | +0,011 | [−0,002; +0,025] | có | 304 |
| ViRE | Voyage − B | +0,017 | [+0,008; +0,027] | không | 304 |
| EduCoQA | C − B | +0,045 | [+0,024; +0,068] | không | 247 |
| EduCoQA | D − B | +0,050 | [+0,026; +0,076] | không | 247 |
| EduCoQA | D − A | +0,056 | [+0,031; +0,082] | không | 247 |
| EduCoQA | K − F | +0,032 | [+0,009; +0,055] | không | 247 |
| EduCoQA | L − B | +0,009 | [−0,002; +0,020] | có | 247 |
| EduCoQA | D − S0 | +0,036 | [+0,011; +0,062] | không | 247 |
| EduCoQA | S0 − S0r | −0,005 | [−0,033; +0,026] | có | 247 |
| EduCoQA | Voyage − B | +0,062 | [+0,038; +0,087] | không | 247 |
| EduCoQA | Voyage − L | +0,054 | [+0,028; +0,081] | không | 247 |
| CSConDa | E − B | −0,046 | [−0,063; −0,029] | không | 953 |
| CSConDa | E − C | −0,032 | [−0,051; −0,013] | không | 953 |
| CSConDa | E − D | +0,016 | [+0,005; +0,027] | không | 953 |
| CSConDa | E − A | −0,046 | [−0,063; −0,029] | không | 953 |
| CSConDa | C − B | −0,014 | [−0,027; −0,001] | không | 953 |
| CSConDa | D − B | −0,061 | [−0,081; −0,041] | không | 953 |
| CSConDa | D − A | −0,061 | [−0,081; −0,041] | không | 953 |
| CSConDa | K − F | +0,030 | [+0,015; +0,045] | không | 953 |
| CSConDa | L − B | +0,016 | [+0,005; +0,026] | không | 953 |
| CSConDa | D − S0 | −0,020 | [−0,038; −0,003] | không | 953 |
| CSConDa | S0 − S0r | +0,086 | [+0,068; +0,104] | không | 953 |
| CSConDa | Voyage − B | +0,136 | [+0,116; +0,156] | không | 953 |
| CSConDa | Voyage − L | +0,120 | [+0,101; +0,140] | không | 953 |
| CSConDa | interaction D − E − C + B | −0,002 | [−0,012; +0,009] | có | 953 |
| ViHealthQA | C − B | +0,000 | [−0,010; +0,011] | có | 2008 |
| ViHealthQA | D − B | −0,011 | [−0,023; +0,002] | có | 2008 |
| ViHealthQA | D − A | −0,010 | [−0,023; +0,002] | có | 2008 |
| ViHealthQA | K − F | +0,019 | [+0,009; +0,030] | không | 2008 |
| ViHealthQA | L − B | +0,005 | [−0,002; +0,011] | có | 2008 |
| ViHealthQA | D − S0 | +0,003 | [−0,006; +0,012] | có | 2008 |
| ViHealthQA | S0 − S0r | −0,010 | [−0,022; +0,003] | có | 2008 |
| ViHealthQA | Voyage − B | +0,164 | [+0,150; +0,179] | không | 2008 |
| ViHealthQA | Voyage − L | +0,160 | [+0,146; +0,174] | không | 2008 |

## Hai chỗ khác với Table 6.30 của report

Table 6.30 dùng D seed 42. Với D trung bình 3 seed (chấm từ các lần chạy đã đóng băng):

- CSConDa: D − S0 là −0,021 [−0,038; −0,003], CI không chứa 0. Report ghi −0,017 [−0,036; +0,002], chưa thấy khác biệt.
- ViHealthQA: D − S0 là +0,003 [−0,006; +0,012], CI chứa 0. Report ghi +0,011 [+0,001; +0,020].

Zalo và EduCoQA giữ nguyên kết luận (D cao hơn S0). S0 vẫn chỉ có một lần chạy.
