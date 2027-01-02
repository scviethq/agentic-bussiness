# Đăng nhập và màn hình cho từng người

Từ phiên bản 0.6.0, trang của mỗi doanh nghiệp (ví dụ `https://minh-phat-tap.ceverp.io.vn`) là nơi nhân viên đăng nhập. Mỗi người thấy các màn hình đã khai cho vai trò của mình. Lên đơn và duyệt có từ 0.8.0, xem [lat-2b.md](lat-2b.md).

Từ 0.7.0, màn hình đọc được số liệu thật từ Odoo. Người dùng thật chỉ thấy số liệu từ Odoo đã nối hoặc từ file đã nạp; phần còn lại ghi "Chưa có kết nối tới …", không bao giờ hiện số giả. Tài khoản thử luôn thấy số liệu mẫu, kể cả khi đã nối Odoo.

**Từ 0.8.0, luồng của người thật không còn dùng số liệu mẫu.** Chưa có người thật nào giữ vai trò thì luồng chạy theo lịch vẫn dùng số liệu mẫu để tập. Có rồi thì mọi luồng chỉ đọc file đã nạp, đến bản sau mới đọc và ghi Odoo. Bước nào cần nguồn chưa nối thì dừng và ghi rõ thiếu nguồn nào.

## Phần 1. Cho BA

### 1. Mời quản trị của doanh nghiệp

1. Nâng doanh nghiệp lên 0.6.0.
2. Ở trang của doanh nghiệp trên Studio, tìm phần **Quản trị của doanh nghiệp**, điền tên và email, bấm **Mời quản trị**.
3. Gửi đường dẫn hiện ra cho đúng người đó. Đường dẫn dùng một lần, trong 72 giờ. **Ai có đường dẫn là đặt được mật khẩu**, nên đừng gửi vào nhóm chat.

Quản trị quên mật khẩu hoặc mất điện thoại thì mời lại bằng đúng email cũ.

### 2. Khai màn hình cho vai trò

Vai trò nào thấy màn hình nào nằm ở mục `menu` và `home` của vai trò trong bản thiết kế. Người đang giữ vai trò mà vai trò chưa có `menu` thì đăng nhập vào chỉ thấy trang trống. Mẫu Minh Phát có sẵn màn hình cho Nhân viên kinh doanh, Kế toán trưởng, Sale admin và Kế hoạch sản xuất.

Doanh nghiệp tạo từ mẫu cũ chưa có màn hình "Đơn của tôi". Muốn có thì chép phần `views.view_my_orders` và dòng cùng tên trong `menu` từ mẫu mới, rồi phát hành.

### 3. Ai thấy dòng nào

Ở những loại dữ liệu có người đứng tên, như đơn hàng, phạm vi (`scope`) của vai trò quyết định:

| Phạm vi | Thấy |
|---|---|
| Của mình | Đơn mình đứng tên |
| Đơn vị | Đơn của mọi người trong đơn vị và các đơn vị bên dưới |
| Chi nhánh, công ty | Đơn của mọi người trong chi nhánh hoặc công ty đó |
| Cả nhóm | Tất cả |

**Tồn kho và công nợ không chia theo người.** Ai có màn hình đó trong menu thì thấy hết. Không muốn vai trò nào thấy thì đừng đưa màn hình vào menu của vai trò đó.

## Phần 2. Cho quản trị của doanh nghiệp

### Lần đầu

1. Mở đường dẫn BA gửi, đặt mật khẩu.
2. Cài một ứng dụng xác thực trên điện thoại, ví dụ Google Authenticator, quét mã trên màn hình rồi nhập 6 số. Quản trị bắt buộc có bước này; nhân viên thì không.

### Thêm người

Vào **Người dùng**, bấm **Thêm người**, điền tên, email, chọn loại:

| Loại | Dùng khi |
|---|---|
| Người dùng | Nhân viên thật |
| Quản trị | Thêm người và giao vai trò. Tự nó không cho xem số liệu; muốn xem thì giao thêm vai trò |
| Tài khoản thử | Xem thử màn hình bằng số liệu mẫu. Không đổi thành tài khoản thật được |

Chọn vai trò và đơn vị, bấm **Thêm**, rồi gửi đường dẫn đặt mật khẩu cho người đó. Muốn họ vào bằng tài khoản Google hay Microsoft của công ty thì xem [dang-nhap-cong-ty.md](dang-nhap-cong-ty.md).

**Giao vai trò cho một nhân viên thật thì nút Chạy thử trên Studio ngừng hoạt động** ở doanh nghiệp này, để hồ sơ thử không lẫn vào việc thật. Đang tập làm quen thì chỉ dùng tài khoản thử.

Người nghỉ việc: bấm **Sửa**, rồi **Khóa tài khoản**. Người đó bị đăng xuất ngay. Luôn phải còn ít nhất một quản trị.

### Nối Odoo

Cần có sẵn, ở phía Odoo:

- Odoo từ bản 17. Đã thử với bản 17, 18 và 19 cộng đồng, chưa thử với Odoo của một khách thật.
- Odoo mở được từ internet bằng `https://`. Địa chỉ trong mạng nội bộ chỉ nối được khi chạy trên [server của chính công ty](server-cua-khach.md).
- Nếu dùng Odoo Online: theo tài liệu của Odoo, chỉ gói Custom mới cho phần mềm khác nối vào.
- **Một tài khoản riêng.** Chỉ lấy số liệu thì cho quyền xem là đủ; muốn tạo đơn từ trang của doanh nghiệp thì xem thêm [cho ghi vào Odoo](lat-2b.md#phần-4-cho-ghi-đơn-thật-vào-odoo). Quyền xem cần có: bán hàng, kho, hóa đơn và lịch. Tài khoản phải xem được đơn của mọi người, vì nền tảng tự lọc theo từng nhân viên. Có nhiều công ty trong một Odoo thì cho tài khoản này vào đủ các công ty.

Các bước:

1. Đăng nhập Odoo bằng tài khoản riêng đó. Bấm ảnh đại diện → **Hồ sơ của tôi** → **Bảo mật tài khoản** → **Khóa API mới**. Chép khóa, Odoo chỉ hiện một lần.
2. Ở trang của doanh nghiệp, vào **Kết nối**, điền địa chỉ, tên database, tên đăng nhập và khóa, bấm **Lưu và kiểm tra**.
3. Xem kết quả. Mỗi loại dữ liệu ghi "đọc được" hoặc lý do không đọc được, ví dụ tài khoản thiếu quyền hay Odoo chưa cài phân hệ đó.

Nối xong thì nền tảng mới chỉ đọc. Muốn ghi phải bật riêng ở cùng trang này.

Khóa lưu dưới dạng đã mã hóa và không xem lại được. **Khóa Odoo thường hết hạn sau 90 ngày**: tạo khóa mới, bấm **Sửa** rồi dán vào.

### Cho biết ai là ai trong Odoo

Muốn nhân viên thấy đúng đơn của mình, phải chỉ ra người đó là ai trong Odoo. Vào **Người dùng**, bấm **Sửa** ở từng người, chọn tên trong danh sách lấy từ Odoo. Người có cùng email được gợi ý sẵn, nhưng vẫn phải bấm lưu.

Chưa chọn thì các màn hình "của tôi" báo thiếu mã, không hiện đơn của người khác.

## Phần 3. Cho người vận hành

### Khóa mã hóa

Mỗi bản chạy tự tạo một khóa trong volume `secrets` lúc khởi động lần đầu. Khóa này mở phần xác thực hai bước và khóa API của Odoo, và không nằm trong bản sao lưu database.

Khôi phục sang server khác thì khóa cũ không còn. Mật khẩu vẫn dùng được, nhưng quản trị phải cài lại ứng dụng xác thực ở lần đăng nhập kế tiếp, và nhập lại khóa API ở trang Kết nối.

### Đăng nhập

- Phiên hết hạn sau 12 giờ không dùng, và nhiều nhất là 7 ngày.
- Sai mật khẩu 5 lần thì phải đợi 15 phút.
- Mỗi lần đăng nhập, đăng nhập sai, thêm người, đổi vai trò đều được ghi lại trong nhật ký của doanh nghiệp.
- BA có quyền vận hành thì mời được quản trị, kể cả tự mời mình. Studio ghi lại mỗi lần mời. Chỉ giao quyền vận hành cho người được phép vào dữ liệu của doanh nghiệp đó.

### Khi có lỗi

| Thấy gì | Làm gì |
|---|---|
| "Đường dẫn đã dùng hoặc hết hạn" | Quản trị cấp đường dẫn mới; nếu là quản trị thì BA mời lại |
| "Mã không đúng hoặc đã dùng rồi" | Chờ mã kế tiếp. Vẫn sai thì chỉnh giờ điện thoại về tự động |
| "Lệnh này không đến từ trang của doanh nghiệp" | Đang mở trang qua một địa chỉ khác. Dùng đúng địa chỉ ghi trên Studio |
| Nhân viên đăng nhập được mà không có menu | Chưa giao vai trò, hoặc vai trò chưa khai `menu` trong bản đang chạy |
| "Khóa đã lưu không đọc được nữa" ở trang Kết nối | Vừa khôi phục sang server khác. Nhập lại khóa API |
| Trang Kết nối báo sai khóa API | Khóa hết hạn hoặc đã bị xóa trong Odoo. Tạo khóa mới |
| Màn hình trống dù Odoo có đơn | Kiểm tra đã chọn đúng người trong Odoo ở phần **Sửa** của người đó chưa, và tài khoản đọc có vào được công ty của đơn không |
| "sẽ có ở bản sau" trong một khung | Loại khung đó (so khớp, bảng việc, lịch sản xuất) chưa làm |
