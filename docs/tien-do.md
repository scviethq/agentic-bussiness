# Tiến độ

File này ghi việc đang làm, quyết định tự đưa ra và những thứ cần chủ dự án cung cấp. Cập nhật mỗi khi xong một phần.

## Đang chạy trên server

| | Phiên bản | Từ |
|---|---|---|
| Studio, "Minh Phát tập", `dnx` | 0.6.0 | 30/12/2026 |

## Các lát

| Lát | Trạng thái |
|---|---|
| 0a, 0b, 0c, 1a, 1b, 1c | Xong, đang chạy trên server |
| 2a. Đăng nhập, màn hình chỉ xem | 0.6.0 (đăng nhập, màn hình với số liệu mẫu) đã lên server. **Đang làm** 0.7.0 (đọc Odoo) trên nhánh `lat-2a-odoo`. [Kế hoạch](superpowers/plans/2026-12-30-lat-2a-workspace-chi-doc.md) |
| 2b. Ghi, duyệt, chat với AI | Chưa bắt đầu |
| 3. Studio khai bằng màn hình | Chưa bắt đầu |
| 4 đến 7 | Chưa bắt đầu |

## Cần chủ dự án cung cấp

Việc vẫn chạy tiếp khi chưa có, chỉ phần liên quan phải dừng ở dữ liệu mẫu.

| Cần | Để làm gì | Chặn việc gì |
|---|---|---|
| Một địa chỉ Odoo 19 gói Custom và tài khoản chỉ đọc, do khách đồng ý | Thử với dữ liệu thật | Tiêu chí "số khớp với Odoo của khách" |
| Tài khoản NetSuite thử | Adapter NetSuite | Phần NetSuite của 2b |
| Khóa API của nhà cung cấp AI, và mức tiền tối đa mỗi tháng | Chat và agent | Phần AI của 2b chạy bằng model giả cho tới khi có |
| Một nơi ở Việt Nam, ngoài tino2, để chép bản sao lưu | Server hỏng thì vẫn còn dữ liệu | Không được đưa dữ liệu khách thật lên khi chưa có |
| Ý kiến luật sư về dữ liệu cá nhân đã mã hóa thay thế | Gửi cho AI ở nước ngoài | Bật AI trên dữ liệu khách thật |

## Nhật ký

- **30/12/2026, 0.6.0 lên server:** Studio 33 giây, dnx 30 giây, Minh Phát tập khoảng 45 giây; trang của mỗi doanh nghiệp mất khoảng 8 giây lúc thay phần mềm. Mỗi doanh nghiệp tốn khoảng 350 MB RAM, server còn 7,3 GB. Minh Phát tập đã phát hành bản có màn hình "Đơn của tôi", có sẵn ba tài khoản tạo tự động (`quan-tri-thu`, `kinh-doanh-thu`, `ke-toan-thu`, đuôi `@example.vn`) không ai giữ mật khẩu. Muốn vào xem: Studio → Minh Phát tập → Mời quản trị, rồi cấp đường dẫn mới cho hai tài khoản kia.
- **30/12/2026, 0.6.0 viết xong:** đăng nhập, màn hình chỉ xem với số liệu mẫu, trang Người dùng, nút Mời quản trị. [Hướng dẫn](van-hanh/lat-2a.md).
  - Quyết định: xác thực hai bước cho tài khoản Studio dời sang 0.7.0, vì lúc đó mới có dữ liệu thật, và nó đổi cách đăng nhập nên phải báo trước.
  - Quyết định: thử adapter Odoo với Odoo thật dựng tạm trên GitHub Actions, không dựng trên máy cá nhân hay trên server.
  - Giới hạn đã biết: tồn kho và công nợ không chia theo người; ô "quá hạn tuần trước" luôn trống; các khung nhập liệu, so khớp, bảng việc và lịch sản xuất chưa có.
- **30/12/2026:** 0.5.0 lên server cho cả ba. Bắt đầu 2a.
