# Lên đơn, duyệt và theo dõi hồ sơ

Từ phiên bản 0.8.0, nhân viên làm việc được ngay trên trang của doanh nghiệp: gửi biểu mẫu, xử lý việc được giao, duyệt, và xem một hồ sơ đang ở đâu.

**Tài khoản thử** luôn chạy trên số liệu mẫu, không đụng tới phần mềm thật. **Người thật** gửi được đơn từ phiên bản 0.9.0, sau khi quản trị bật ghi vào Odoo ([phần 4](#phần-4-cho-ghi-đơn-thật-vào-odoo)). Chưa bật thì biểu mẫu nói rõ còn thiếu gì, và không có đơn giả nào được tạo.

## Phần 1. Cho BA: tập một đơn trọn vòng

Làm trên doanh nghiệp tập, ví dụ "Minh Phát tập". Cần hai tài khoản thử, vì người gửi đơn không tự duyệt được đơn của mình.

1. Đăng nhập bằng tài khoản quản trị, vào **Người dùng**, thêm hai **Tài khoản thử** ở cùng một đơn vị: một người giữ vai trò Nhân viên kinh doanh, một người giữ vai trò Trưởng phòng.
2. Đăng nhập bằng tài khoản nhân viên, mở **Lên đơn nhanh**. Chọn đại lý, chọn hàng, nhập số lượng và chiết khấu 8%. Trang báo trước giá trị đơn và ai sẽ phải duyệt.
3. Bấm **Gửi đơn**. Trang của hồ sơ mở ra, ghi "Chờ Trưởng phòng duyệt".
4. Đăng nhập bằng tài khoản trưởng phòng (dùng trình duyệt khác hoặc cửa sổ ẩn danh), mở **Hộp duyệt**, bấm **Xem và duyệt**, rồi **Duyệt**.
5. Hồ sơ ghi đơn vào kho số liệu mẫu, rồi chờ kho báo đã giao. Không có phần mềm kho nào báo cho hồ sơ thử, nên bấm **Giả lập tin báo**.
6. Quay lại tài khoản nhân viên: **Việc của tôi** có tin báo mới, và đơn nằm trong **Đơn của tôi**.

Thử thêm: gửi đơn chiết khấu 3% thì không phải duyệt; trưởng phòng bấm **Từ chối** thì phải ghi lý do.

## Phần 2. Cho nhân viên

- **Việc của tôi:** việc đang chờ bạn làm, tin báo, và các hồ sơ bạn đã gửi. Số màu đỏ cạnh menu là số việc và tin chưa đọc.
- **Hộp duyệt:** những gì đang chờ bạn duyệt. Hai người cùng duyệt được thì ai bấm trước là xong; người sau thấy "Đã có người xử lý".
- **Trang hồ sơ:** đang chờ ai, quy tắc nào được áp dụng, ai đã làm gì lúc nào. Trang tự cập nhật.
- **Nhập số:** viết kiểu Việt Nam, ví dụ `1.200` là một nghìn hai trăm, `2,5` là hai rưỡi. Viết `2.5` thì trang báo lỗi, không tự đoán.
- **Mạng đứt lúc bấm gửi:** cứ bấm gửi lại trên chính trang đó. Vẫn chỉ thành một hồ sơ. Tải lại trang rồi nhập lại thì là hồ sơ mới, nên xem **Việc của tôi** trước.

### Nhờ người duyệt thay

Ở cuối trang **Hộp duyệt**, người giữ vai trò duyệt chọn người, từ ngày nào đến hết ngày nào. Trong thời gian đó cả hai đều duyệt được. Hồ sơ ghi rõ ai duyệt thay ai. Bấm **Thôi nhờ** thì hết hiệu lực ngay. Người gửi hồ sơ không duyệt được hồ sơ của mình, kể cả khi đang duyệt thay.

## Phần 3. Khi hồ sơ bị kẹt

Người giữ vai trò chủ doanh nghiệp thấy hồ sơ kẹt trong **Việc của tôi**, và chọn một trong ba cách:

| Cách | Dùng khi |
|---|---|
| Thử lại bước này | Lỗi đã hết, ví dụ phần mềm nguồn chạy lại rồi |
| Bỏ qua bước này | Đã làm tay ở phần mềm nguồn. Phải nhập số liệu bước sau cần, ví dụ số đơn |
| Hủy hồ sơ | Không làm nữa. Những gì đã ghi được gỡ trước |

Trang nhắc "phần mềm nguồn có thể đã ghi rồi" thì phải mở phần mềm đó ra xem trước. Thử lại khi chứng từ đã có là thành hai chứng từ.

## Phần 4. Cho ghi đơn thật vào Odoo

Đã thử với Odoo 17, 18, 19 cộng đồng dựng tạm, chưa thử với Odoo của một khách thật. Lần đầu nên bật trên một database Odoo thử của khách.

### Bật

1. Trong Odoo, cho tài khoản nối quyền **Bán hàng: Người dùng, xem mọi tài liệu**. Luồng có giữ hàng thì thêm quyền **Kho: Người dùng**.
2. Ở trang của doanh nghiệp, vào **Kết nối**, bấm **Cho tạo đơn**, đọc câu nhắc rồi bấm **Bật ghi**. Trang thử lại quyền ngay lúc đó, thiếu quyền thì không bật.
3. Vào **Người dùng**, chọn từng nhân viên là ai trong Odoo. Đơn đứng tên người đó. Chưa chọn thì người đó chưa gửi được.
4. Gửi một đơn nhỏ, rồi mở Odoo xem: khách, hàng, số lượng, chiết khấu, thuế, tổng tiền, người bán.

Đổi khóa, địa chỉ hay tài khoản thì công tắc tự tắt, phải bật lại. Bấm **Tắt ghi** thì ngừng ngay; hồ sơ đang chạy dở sẽ kẹt ở bước ghi và báo cho chủ doanh nghiệp.

### Nền tảng làm gì trong Odoo

- Đơn chỉ được tạo sau khi đã duyệt xong. Nền tảng tạo nháp, so tổng tiền (trước hoặc sau thuế) với số đã duyệt, khớp mới xác nhận. Lệch quá 1 đồng thì hủy nháp và báo lý do.
- Ô **Chứng từ gốc** của đơn giữ mã hồ sơ. Đừng sửa ô này: mất mạng giữa chừng thì nền tảng dựa vào nó để tìm lại, không tạo đơn thứ hai.
- Hủy hồ sơ sau khi đã có đơn thì đơn trong Odoo cũng được hủy, trừ khi Odoo không cho.
- Đơn và kho cùng ở Odoo thì khoảng 5 phút một lần nền tảng xem đơn đã giao đủ chưa, để hồ sơ đi tiếp.

### Chưa làm được

- Giá lấy theo giá bán chung của mặt hàng. Khách có bảng giá riêng trong Odoo thì tổng tiền lệch và đơn bị từ chối.
- Chưa ghi khách hàng mới, lịch thăm hay hóa đơn vào Odoo.
- Chưa ghi vào NetSuite. Luồng có bước ghi ở NetSuite thì người thật chưa gửi được.

## Khi có lỗi

| Thấy gì | Làm gì |
|---|---|
| "Chưa ghi được vào …" ở biểu mẫu | Đọc lý do đi kèm: chưa nối, chưa bật ghi, chưa chọn người gửi là ai trong Odoo, hoặc phần mềm đó chưa ghi được. Muốn tập thì dùng tài khoản thử |
| Hồ sơ báo tổng tiền ở Odoo không khớp | Giá hoặc đơn vị tính trong Odoo khác với lúc duyệt, thường do bảng giá riêng. Sửa ở Odoo rồi bấm **Thử lại bước này** |
| Gửi rồi mà hồ sơ đứng ở "Mới gửi" | Bộ phận chạy luồng đang khởi động lại. Chờ một phút, không gửi lại |
| "Không có hồ sơ này, hoặc bạn không được xem" | Chỉ người gửi, người có phần xử lý và chủ doanh nghiệp xem được. Hồ sơ thử và hồ sơ thật không thấy nhau |
| Hộp duyệt trống dù có đơn đang chờ | Người gửi và người duyệt phải cùng loại tài khoản (cùng là thử), và người duyệt giữ vai trò ở đúng đơn vị hoặc đơn vị trên |
| Không thấy biểu mẫu trong menu | Vai trò chưa có màn hình đó trong bản đang chạy, hoặc luồng không cho vai trò đó bắt đầu |
