# Đăng nhập và màn hình cho từng người

Từ phiên bản 0.6.0, trang của mỗi doanh nghiệp (ví dụ `https://minh-phat-tap.ceverp.io.vn`) là nơi nhân viên đăng nhập. Mỗi người thấy các màn hình đã khai cho vai trò của mình. Bản này chỉ xem; nhập đơn, duyệt và hỏi AI sẽ có ở bản sau.

Bản 0.6.0 chưa nối với Odoo hay phần mềm nào khác. Tài khoản thử thấy số liệu mẫu. Người dùng thật chỉ thấy số liệu nào đang lấy từ file đã nạp; phần còn lại ghi "Chưa có kết nối tới …", không bao giờ hiện số giả.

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

Chọn vai trò và đơn vị, bấm **Thêm**, rồi gửi đường dẫn đặt mật khẩu cho người đó.

**Giao vai trò cho một nhân viên thật thì nút Chạy thử trên Studio ngừng hoạt động** ở doanh nghiệp này, để hồ sơ thử không lẫn vào việc thật. Đang tập làm quen thì chỉ dùng tài khoản thử.

Người nghỉ việc: bấm **Sửa**, rồi **Khóa tài khoản**. Người đó bị đăng xuất ngay. Luôn phải còn ít nhất một quản trị.

### Mã nhân viên ở phần mềm khác

Muốn nhân viên thấy đúng đơn của mình, phần mềm phải biết người đó là ai trong Odoo hay phần mềm bán hàng. Ô này nằm trong phần **Sửa** của từng người. Bản 0.6.0 chưa đọc phần mềm nào nên chưa cần điền.

## Phần 3. Cho người vận hành

### Khóa mã hóa

Mỗi bản chạy tự tạo một khóa trong volume `secrets` lúc khởi động lần đầu. Khóa này mở phần xác thực hai bước, và không nằm trong bản sao lưu database.

Khôi phục sang server khác thì khóa cũ không còn. Mật khẩu vẫn dùng được, nhưng quản trị phải cài lại ứng dụng xác thực ở lần đăng nhập kế tiếp.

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
| "sẽ có ở bản sau" trong một khung | Loại khung đó (nhập liệu, so khớp, bảng việc, lịch sản xuất) chưa làm |
