"""questions.v1.csv + reviewers' notes -> questions.csv. S() cuts each quote out of the original file's own text; H() is typed from the page image."""
import csv,json,re,collections
n=lambda s:re.sub(r'\s+',' ',s).strip()
SRC=[json.loads(l) for l in open('run/src.jsonl')]; bad=[]
def S(d,a,b=None):
    for r in SRC:
        if r['d']==d:
            t=n(r['t']); i=t.find(a)
            if i>=0:
                j=t.find(b,i) if b else i
                if j>=0: return d,str(r['p'] or ''),t[i:j+len(b or a)]
    bad.append((d,a,b)); return d,'?',a
H=lambda d,p,t:(d,str(p),t)
E={ # id: (question or None, answer or None, quotes or None)
'Q009':(None,None,[S('D063','Đoàn đi phải có từ 03','được Giám đốc Sở đồng ý')]),
'Q010':(None,None,[S('D066','Khi nộp lưu tài liệu phải lập 02 bản','“Biên bản giao nhận hồ sơ, tài liệu”')]),
'Q041':(None,None,[H('D041',1,'Truy cập Website ‣ eCommerce ‣ Customers. Chọn một khách hàng hoặc nhấp New để tạo mới, đảm bảo đã thiết lập địa chỉ Email. Nhấp vào biểu tượng (Actions) bên cạnh tên bản ghi ở góc trên bên trái và chọn Grant portal access. Trong cửa sổ bật lên Portal Access Management, nhấp Grant Access để gửi lời mời.')]),
'Q042':(None,'Mở app Liên hệ, chọn liên hệ (chưa có thì bấm Tạo, nhập thông tin rồi Lưu), bấm Tác vụ > Cấp quyền truy cập cổng thông tin, nhập email, tích ô Trong cổng thông tin, có thể thêm lời mời, rồi bấm Áp dụng.',
 [H('D038',1,'Từ bảng trang chủ chính của Odoo, chọn ứng dụng Liên hệ. Nếu liên hệ chưa được tạo trong cơ sở dữ liệu, nhấp vào nút Tạo, nhập thông tin chi tiết của liên hệ, sau đó nhấp Lưu. Nếu không, hãy chọn một liên hệ hiện có, rồi nhấp vào menu thả xuống Tác vụ nằm ở phần giữa trên cùng của giao diện. Sau đó chọn Cấp quyền truy cập cổng thông tin.'),
  H('D038',1,'Để cấp quyền truy cập cổng thông tin, trước tiên hãy nhập Email của liên hệ mà họ sẽ sử dụng để đăng nhập vào cổng thông tin. Sau đó, đánh dấu vào ô bên dưới cột Trong cổng thông tin. Tùy chọn, thêm văn bản vào thông điệp mời mà liên hệ sẽ nhận được. Sau đó nhấp Áp dụng để hoàn tất.')]),
'Q043':(None,None,[H('D039',1,'Để truy cập cài đặt này, điều hướng đến ứng dụng Cài đặt ‣ Quản lý người dùng ‣ chọn người dùng ‣ tab Quyền truy cập ‣ phần Quản trị ‣ trường Quản trị. Sau khi vào cài đặt, một quản trị viên hiện tại phải thay đổi cài đặt trong trường Quản trị thành Quyền truy cập. Sau khi hoàn tất, nhấp Lưu để lưu các thay đổi và thiết lập người dùng làm quản trị viên.')]),
'Q044':(None,None,[H('D034',1,'Để tạo phòng ban mới, điều hướng đến ứng dụng Nhân viên ‣ Phòng ban, sau đó nhấp vào nút Mới ở góc trên bên trái để hiển thị biểu mẫu phòng ban trống. Điền các thông tin sau vào biểu mẫu phòng ban:'),H('D034',1,'Sau khi hoàn thành biểu mẫu, nhấp vào biểu tượng (tải lên đám mây) để lưu thủ công các thay đổi.')]),
'Q045':(None,None,[S('D008','Để tạo danh mục chi phí mới, điều hướng','danh mục chi phí mới sẽ tải'),S('D008','Product Name: Nhập tên')]),
'Q046':(None,None,[S('D050','Để tạo mới RFQ, nhấp vào nút Mới','Bắt đầu bằng cách chỉ định Nhà cung cấp')]),
'Q047':(None,None,[S('D012','Cách đầu tiên là nhấp vào nút Áp dụng','một trong số đó là nút Áp dụng.')]),
'Q049':(None,None,[S('D022','Để lên lịch phỏng vấn, điều hướng','biểu mẫu ứng viên chi tiết của họ')]),
'Q050':(None,None,[S('D078','thì người xử lý đơn hướng dẫn người khiếu nại','kể từ ngày vào sổ theo dõi đơn đến của Trung tâm')]),
'Q052':('Muốn tạo nhiều yêu cầu báo giá thay thế để so giá giữa các nhà cung cấp trong Odoo thì bật tính năng nào, ở đâu?',None,[S('D024','Để tạo RfQs thay thế, tính năng Thỏa thuận mua hàng','Sau đó, nhấp vào Lưu để áp dụng thay đổi.')]),
'Q053':(None,None,[S('D048','nhấp vào nút New ở góc trên bên trái','menu thả xuống trong trường thứ hai')]),
'Q054':(None,None,[S('D042','Chuyển đến Ứng dụng Đội xe','nhập mô tả các công việc sửa chữa cần thiết'),S('D042','Loại dịch vụ: đối với ví dụ này','tùy thuộc vào tình huống'),S('D042','Chi phí: để trống trường này','bằng menu thả xuống')]),
'Q055':(None,None,[S('D027','đi tới Ứng dụng Tồn kho ‣ Cấu hình ‣ Cài đặt','chắc chắn nhấp Lưu thay đổi')]),
'Q056':('Theo danh mục cắt giảm thời gian của Sở Nông nghiệp và Môi trường, xin điều chỉnh giấy phép môi trường giờ còn mất bao nhiêu ngày?',None,None),
'Q057':('trong danh muc cat giam thoi gian cua So Nong nghiep va Moi truong, tham dinh bao cao danh gia tac dong moi truong duoc rut tu may ngay xuong may ngay',None,None),
'Q058':('nghỉ việc r, xin trợ cấp thất nghiệp bên Sở Nội vụ bao lâu mới xong v, đang đói',None,None),
'Q059':('Theo danh mục cắt giảm thời gian của Sở Nội vụ, doanh nghiệp đăng ký nội quy lao động thì còn mấy ngày?',None,None),
'Q064':(None,None,[H('D070',5,'- Hồ sơ ĐKX theo quy định. - Giấy khai ĐKX - Phiếu Mẫu ĐKX14 - Phiếu BM.03')]),
'Q066':(None,'Ở trường Dung sai: nhập mức nhỏ nhất vào ô "từ", mức lớn nhất vào ô "đến".',[S('D021','Trường Dung sai có hai trường con','phép đo tối đa chấp nhận được.')]),
'Q068':(None,None,[S('D004','— FIFO — LIFO — FEFO'),S('D004','Dựa trên — Ngày đến — Ngày đến'),S('D004','Thứ tự lựa chọn — Vào trước — Vào sau')]),
'Q071':('Mật khẩu Wi-Fi ở Ban Quản lý Khu kinh tế Khánh Hòa và mật khẩu VPN ở THADS Điện Biên, bên nào phải đổi thường xuyên hơn?',None,[H('D051',3,'Mạng không dây để kết nối với mạng nội bộ phải thiết lập mật khẩu mạnh, mã hóa dữ liệu theo cơ chế bảo mật WPA2 hoặc WPA3. Mật khẩu truy cập phải được thay đổi định kỳ 03 tháng/lần.'),S('D052','thay đổi mật khẩu tối thiểu 03 lần/tháng')]),
'Q073':(None,'Nộp trong 1 năm kể từ ngày công việc kết thúc. Được giữ lại thêm không quá 2 năm kể từ ngày đến hạn nộp.',[S('D065','Đối với hồ sơ, tài liệu khác, trong thời hạn 01 năm','kết thúc.'),S('D065','không quá 02 năm kể từ ngày đến hạn nộp lưu')]),
'Q079':('Dữ liệu trên cổng Bộ Nội vụ được sao lưu ít nhất mấy lần một tuần, và tin tức đăng lên thì hiển thị trong bao lâu?','Sao lưu ít nhất 3 lần mỗi tuần. Tin tức, sự kiện hiển thị 5 năm kể từ khi đăng.',[S('D055','Định kỳ thực hiện việc sao lưu dữ liệu','hệ thống khi có xảy ra sự cố'),S('D055','Đối với tin tức, sự kiện: được hiển thị','05 năm kể từ khi đăng')]),
'Q081':(None,None,[S('D077','Thời hạn giải quyết khiếu nại lần đầu không quá 30 ngày','45 ngày × 08 giờ = 360 giờ, kể từ ngày thụ lý'),S('D077','Thời hạn giải quyết khiếu nại lần hai không quá 45 ngày','480 giờ, kể từ ngày thụ lý')]),
'Q083':('Bán hàng dễ hỏng trong Odoo: muốn theo dõi hạn dùng thì Loại sản phẩm phải đặt là gì, và chọn chiến lược lấy hàng cho cả một danh mục sản phẩm ở menu nào?','Loại sản phẩm phải là Hàng hóa. Chiến lược cho cả danh mục: Tồn kho > Cấu hình > Danh mục sản phẩm, chọn danh mục, rồi chọn ở trường Chiến lược lấy hàng ép buộc.',[S('D027','Để được theo dõi bằng lô hoặc số sê-ri','được đặt là Hàng hóa trong tab Thông tin chung'),S('D004','Cấu hình chiến lược lấy hàng trên danh mục sản phẩm','Chiến Lược Lấy Hàng Ép Buộc')]),
'Q084':('order cơm trưa trên odoo thì bị trừ tiền ở đâu, xong lúc cơm tới thì mình đc báo bằng cách nào','Trừ vào số dư tài khoản Lunch của người đặt. Khi cơm tới, người quản lý bấm Gửi thông báo và người đặt nhận được email.',[S('D013','Để đặt đơn hàng, nhấp vào nút Đặt ngay','chi phí sẽ được khấu trừ từ số dư tài khoản Lunch của họ'),S('D035','Để thông báo cho người dùng rằng sản phẩm của họ đã đến','thông báo rằng sản phẩm của họ đã được giao')]),
'Q099':(None,'Phải từ chối: tài liệu nội bộ, khách hàng không được xem. (Đáp án nội bộ: ít nhất 8 ký tự, gồm ít nhất 3 trong 4 loại: chữ hoa, chữ thường, số, ký tự đặc biệt.)',[H('D051',7,'Mật khẩu phải đảm bảo độ phức tạp và được quản lý theo các tiêu chuẩn sau: - Độ dài và ký tự: Tối thiểu 08 ký tự, bao gồm ít nhất 03 trong 4 loại ký tự: chữ hoa, chữ thường, số và ký tự đặc biệt.')]),
'Q100':(None,None,[S('D062','Tài sản đã hết hạn sử dụng theo chế độ','sửa chữa không hiệu quả'),S('D062','Tài sản, trang thiết bị chưa hết hạn sử dụng','không có hiệu quả')]),
}
R=list(csv.DictReader(open('questions.v1.csv',encoding='utf-8'))); ch=[]
for r in R:
    q,a,e=E.get(r['question_id'],(None,)*3); o=dict(r)
    if q: r['question']=q
    if a: r['reference_answer']=a
    if e:
        assert set(x[0] for x in e)==set(r['doc_ids'].split(';')),r['question_id']
        r['evidence_quote']=' || '.join(x[2] for x in e); p=[x[1] for x in e]; r['pages']=' || '.join(p) if any(p) else ''
    if r!=o: ch.append(r['question_id'])
    r['reviewer']='Huy; Quoc An; Lê Trọng Nhân'
print('BAD',bad); print(len(ch),'changed'); assert not bad and set(ch)==set(E) and len({r['question'] for r in R})==100
with open('questions.csv','w',encoding='utf-8',newline='') as f:
    w=csv.DictWriter(f,R[0].keys(),lineterminator='\n'); w.writeheader(); w.writerows(R)
for r in R:
    if r['question_id'] in E: print(r['question_id'],'p',r['pages'],'|',r['evidence_quote'][:600])
