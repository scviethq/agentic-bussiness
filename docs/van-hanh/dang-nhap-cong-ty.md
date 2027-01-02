# Đăng nhập bằng tài khoản công ty

Dành cho quản trị của doanh nghiệp. Có từ phiên bản 0.19.0.

Nhân viên bấm một nút ở trang đăng nhập, vào bằng tài khoản Google, Microsoft hoặc hệ thống đăng nhập riêng của công ty. Không phải nhớ thêm mật khẩu.

Bạn vẫn phải thêm từng người ở trang **Người dùng**, với đúng email công ty của họ. Người chưa được thêm thì có tài khoản công ty cũng không vào được.

## Bật

1. Vào **Đăng nhập công ty**, chọn nơi công ty giữ tài khoản. Trang hiện các bước và địa chỉ quay lại để chép.
2. Làm các bước đó ở phía Google, Microsoft hoặc hệ thống của công ty. Cần người có quyền quản trị ở bên đó.
3. Dán ba thông tin vào trang, bấm **Lưu**.
4. Mở một cửa sổ ẩn danh, vào trang của doanh nghiệp và đăng nhập thử. Mã ứng dụng và khóa chỉ biết đúng hay sai ở bước này. Hỏng thì lý do hiện ở trang **Đăng nhập công ty**.

| Công ty dùng | Cần có | Ghi chú |
|---|---|---|
| Google Workspace | Tên miền, Client ID, Client secret | Gmail cá nhân không vào được |
| Microsoft 365 (Entra) | Directory (tenant) ID, Application (client) ID, client secret | Khớp bằng tên đăng nhập Microsoft, nên email ở trang **Người dùng** phải đúng bằng tên đó. Khóa có ngày hết hạn, hết hạn thì phải thay |
| Bên khác | Địa chỉ bên phát, Client ID, Client secret | Phải theo chuẩn OpenID Connect và có chứng chỉ HTTPS mà máy khác tin được |

Nền tảng chạy chung server với doanh nghiệp khác thì hệ thống đăng nhập phải mở được từ Internet. Hệ thống trong mạng nội bộ chỉ dùng được khi chạy trên [server của chính công ty](server-cua-khach.md).

## Bắt buộc mọi người

Nút này bật được khi đã có ít nhất một người vào bằng tài khoản công ty. Bật rồi thì:

- Nhân viên đang vào bằng mật khẩu bị đăng xuất, và mật khẩu cũ không dùng được nữa.
- Quản trị vẫn dùng được mật khẩu và mã 6 số, để còn đường vào khi hệ thống của công ty hỏng. Tài khoản thử cũng vậy.
- Thêm người mới thì không còn đường dẫn đặt mật khẩu. Chỉ cần nhắn họ địa chỉ trang.

## Cần biết

| | |
|---|---|
| Quản trị | Vẫn phải nhập mã 6 số sau khi vào bằng tài khoản công ty |
| Người nghỉ việc | Khóa ở công ty thì chậm nhất 12 giờ sau không vào được nữa. Muốn ngay thì bấm **Khóa tài khoản** ở trang **Người dùng** |
| Đổi email ở công ty | Không phải làm gì, người đó vẫn vào được |
| Email cũ cấp cho người mới | Người mới bị từ chối. Khóa tài khoản cũ nếu người cũ đã nghỉ. Muốn giữ tài khoản cho người mới thì bấm **Bỏ nối tài khoản công ty** |
| Đổi bên đăng nhập hoặc mã ứng dụng | Mọi người được khớp lại từ đầu bằng email |
| Nền tảng đọc gì | Chỉ email và mã người dùng, lúc đăng nhập. Không đọc thư, lịch hay danh bạ |

## Người dùng báo không vào được

| Họ thấy | Làm gì |
|---|---|
| "chưa được thêm vào đây" | Thêm người đó, đúng email công ty. Hoặc họ chọn nhầm tài khoản |
| "đang bị khóa" | Mở khóa ở trang **Người dùng** |
| "thuộc về một người khác" | Xem dòng "Email cũ cấp cho người mới" ở trên |
| "Không nhận được tài khoản này" | Xem lý do ở trang **Đăng nhập công ty**. Thường do khóa hết hạn |
