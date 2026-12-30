# Tiến độ

File này ghi việc đang làm, quyết định tự đưa ra và những thứ cần chủ dự án cung cấp. Cập nhật mỗi khi xong một phần.

## Đang chạy trên server

| | Phiên bản | Từ |
|---|---|---|
| Studio, "Minh Phát tập", `dnx` | 0.9.0 | 30/12/2026 |

## Các lát

| Lát | Trạng thái |
|---|---|
| 0a, 0b, 0c, 1a, 1b, 1c | Xong, đang chạy trên server |
| 2a. Đăng nhập, màn hình chỉ xem | Xong, đang chạy trên server. Còn thiếu tiêu chí "số khớp với Odoo của khách", chờ tài khoản Odoo. [Kế hoạch](superpowers/plans/2026-12-30-lat-2a-workspace-chi-doc.md) |
| 2b. Ghi, duyệt, chat với AI | 0.9.0 (lên đơn, duyệt, ghi đơn thật vào Odoo) đang chạy trên server. **Đang làm** 0.10.0 (AI, chạy bằng model giả cho tới khi có khóa) trên nhánh `lat-2b-ai`. [Kế hoạch](superpowers/plans/2026-12-30-lat-2b-ghi-duyet-ai.md) |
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

## Chờ chủ dự án quyết định

- **Bật xác thực hai bước cho Studio.** Đã có trong 0.7.0 nhưng đang tắt trên server. Bật lên thì mọi tài khoản Studio phải cài ứng dụng xác thực ở lần đăng nhập kế tiếp. Cách bật ở [studio.md](van-hanh/studio.md#xác-thực-hai-bước-cho-studio). Nên bật trước khi nối Odoo của khách thật.

## Nhật ký

- **30/12/2026, 0.9.0 lên server:** Studio, Minh Phát tập 47 giây, dnx 34 giây. Quản trị bật được ghi đơn vào Odoo cho từng kết nối. [Hướng dẫn](van-hanh/lat-2b.md#phần-4-cho-ghi-đơn-thật-vào-odoo).
  - Ghi đơn đã thử với Odoo 17, 18, 19 dựng tạm, **chưa thử với Odoo của khách**. Chưa doanh nghiệp nào trên server nối Odoo, nên công tắc chưa được bật ở đâu cả.
  - Test nâng cấp với worker chết bị quá giờ một lần khi máy nặng tải, chạy riêng thì đạt.
- **30/12/2026, 0.8.0 rồi 0.8.1 lên server:** Studio, Minh Phát tập 50 giây, dnx 29 giây. Hai tài khoản thử đã chạy trọn một đơn chiết khấu 10% trên Minh Phát tập: gửi, duyệt, giao, xong.
  - Lỗi của 0.8.0: tài khoản thử thấy "Chưa ghi được" ở biểu mẫu. Sửa trong 0.8.1, có test giữ.
  - Sai sót lúc nâng cấp: bản sao lưu Studio trước 0.8.0 hỏng mà lệnh vẫn chạy tiếp. Lần đó database Studio không đổi cấu trúc, dữ liệu đã kiểm còn đủ, và đã sao lưu lại ngay sau đó. Từ nay sao lưu hỏng thì dừng.
- **30/12/2026, 0.7.0 lên server:** Studio 20 giây, dnx 50 giây, Minh Phát tập 33 giây, mỗi trang mất khoảng 8 đến 11 giây. Trang Kết nối đọc được Odoo 17, 18, 19 (thử với Odoo dựng tạm). Luồng tự động vẫn dùng nguồn mẫu, đến 0.8.0 và 0.9.0 mới nối.
  - Test Docker chạy ba nhánh cùng lúc trên máy cá nhân thì có 4 test nâng cấp quá giờ; chạy lại hai nhánh thì qua. Từ nay chạy hai nhánh.
- **30/12/2026, 0.6.0 lên server:** Studio 33 giây, dnx 30 giây, Minh Phát tập khoảng 45 giây; trang của mỗi doanh nghiệp mất khoảng 8 giây lúc thay phần mềm. Mỗi doanh nghiệp tốn khoảng 350 MB RAM, server còn 7,3 GB. Minh Phát tập đã phát hành bản có màn hình "Đơn của tôi", có sẵn ba tài khoản tạo tự động (`quan-tri-thu`, `kinh-doanh-thu`, `ke-toan-thu`, đuôi `@example.vn`) không ai giữ mật khẩu. Muốn vào xem: Studio → Minh Phát tập → Mời quản trị, rồi cấp đường dẫn mới cho hai tài khoản kia.
- **30/12/2026, 0.6.0 viết xong:** đăng nhập, màn hình chỉ xem với số liệu mẫu, trang Người dùng, nút Mời quản trị. [Hướng dẫn](van-hanh/lat-2a.md).
  - Quyết định: xác thực hai bước cho tài khoản Studio dời sang 0.7.0, vì lúc đó mới có dữ liệu thật, và nó đổi cách đăng nhập nên phải báo trước.
  - Quyết định: thử adapter Odoo với Odoo thật dựng tạm trên GitHub Actions, không dựng trên máy cá nhân hay trên server.
  - Giới hạn đã biết: tồn kho và công nợ không chia theo người; ô "quá hạn tuần trước" luôn trống; các khung nhập liệu, so khớp, bảng việc và lịch sản xuất chưa có.
- **30/12/2026:** 0.5.0 lên server cho cả ba. Bắt đầu 2a.
