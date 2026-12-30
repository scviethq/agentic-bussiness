# Lát 2a: Đăng nhập và màn hình chỉ xem

**Mục tiêu:** Người của doanh nghiệp mở địa chỉ của mình, đăng nhập, thấy menu theo vai trò, xem lịch thăm, đơn, KPI, tồn kho. Chưa ghi, chưa có AI.

**Spec:** [views và methods](../specs/2026-12-26-views-methods-workspace-design.md), [kết nối](../specs/2026-12-26-ket-noi-he-thong-design.md), [thiết kế chi tiết](../../../thiet-ke-chi-tiet.md) mục 8.3, 11, 12, 13. Tiến độ chung: [docs/tien-do.md](../../tien-do.md).

## Quyết định

Người dùng đã giao tự quyết và làm liên tục từ 30/12/2026. Cột phải là cái giá nếu quyết định sai.

| # | Quyết định | Nếu sai |
|---|---|---|
| 1 | Hai lần lên server: 0.6.0 có đăng nhập và màn hình, chạy bằng dữ liệu mẫu; 0.7.0 nối Odoo thật | Thêm một lần nâng cấp |
| 2 | Tài khoản có hai loại. **Thử:** luôn thấy dữ liệu mẫu, có dải chữ báo. **Thật:** không bao giờ thấy số mẫu; nguồn chưa nối thì ghi "chưa có kết nối" | Phải tạo thêm tài khoản để xem mẫu |
| 3 | Quản trị đầu tiên của doanh nghiệp được mời từ Studio bằng đường dẫn dùng một lần. Studio giữ token, bản chạy chỉ nhận mã băm | |
| 4 | Quản trị là quyền riêng, không kèm quyền xem đơn hay KPI của ai | Quản trị muốn xem thì phải tự nhận vai trò, và việc đó có nhật ký |
| 5 | Xác thực hai bước bắt buộc với quản trị của doanh nghiệp và mọi tài khoản Studio; người khác chưa cần | Đăng nhập thêm một bước |
| 6 | Bí mật của xác thực hai bước được mã hóa trong CSDL; khóa nằm ngoài CSDL và ngoài bản sao lưu. Khôi phục ở server khác thì phải cài lại bước hai | Quản trị cài lại qua đường dẫn mới |
| 7 | "Của mình" tính theo mã của người đó ở phần mềm nguồn (`registry.source_user`). Phạm vi `own`, `unit`, `company`, `group` do vai trò khai, lọc ở cổng tool, không nằm trong tool | Người chưa nối mã thì không thấy dòng nào, có lời nhắc |
| 8 | Biểu đồ và lịch tuần tự vẽ bằng SVG và CSS, không dùng ECharts và FullCalendar như spec ghi. Trang nhẹ hơn khoảng 1 MB | Khi cần dạng biểu đồ khó thì thêm thư viện, bản thiết kế không đổi |
| 9 | Doanh số là đơn đã xác nhận, theo ngày đặt, trước thuế nếu nguồn có số đó. Chỉ tiêu tuần bằng chỉ tiêu tháng chia theo số ngày của tuần trong tháng | BA đổi trường, không sửa code |
| 10 | Thêm màn hình "Đơn của tôi" vào mẫu Minh Phát | |
| 11 | Khối chưa làm (so khớp, Gantt, cột dọc, biểu mẫu) hiện chữ "sẽ có ở bản sau"; nút ghi chưa hiện | |

## Việc

- [x] **1. Thư viện `libs/login`:** băm mật khẩu, luật mật khẩu, email, token, đếm lần thử (chuyển từ `control.accounts`), thêm mã sáu số theo RFC 6238 và hộp mã hóa. Bản chạy và Studio dùng chung.
- [x] **2. CSDL bản chạy `0005_people`:** `registry.account`, `session`, `password_link`, `source_user`. Chỉ thêm, 0.5.0 vẫn chạy được.
- [x] **3. Đăng nhập ở bản chạy:** `/api/login`, `/api/logout`, `/api/me`, `/api/password`, bước hai cho quản trị; lệnh đã ký `admin.invite`.
- [x] **4. Quản trị người dùng:** thêm người, giao vai trò theo đơn vị, khóa, cấp lại đường dẫn, nối mã nguồn.
- [x] **5. Đọc màn hình:** `/api/me/menu`, `/api/views/{view}/blocks/{block}/data`. Kỳ mặc định tính ở máy chủ. Lọc phạm vi ở cổng tool. Tool lịch thăm, đơn, KPI. Dữ liệu mẫu tính theo ngày hôm nay.
- [x] **6. Giao diện `web/workspace`:** đăng nhập, trang chủ, menu, bốn loại khối, trang quản trị; dùng được trên điện thoại. Image `instance-web` build từ đây.
- [x] **7. Studio:** nút "Mời quản trị" ở trang doanh nghiệp. Xác thực hai bước cho tài khoản Studio dời sang 0.7.0.
- [ ] **8. Lên tino2 0.6.0:** Studio, `minh-phat-tap`, `dnx`. Đo lại RAM.
- [ ] **9. Adapter Odoo chỉ đọc**, kho khóa kết nối, trang Kết nối có nút Kiểm tra, thử với Odoo 19 cộng đồng dựng tạm.
- [ ] **10. Lên tino2 0.7.0.**

## Phải đúng

- Bấm thẳng API vào màn hình không có trong menu → 403 và có nhật ký.
- Khóa tài khoản hoặc bỏ vai trò → lần gọi kế tiếp đã mất quyền.
- Nhân viên A không thấy dòng nào của nhân viên B, kể cả khi tự sửa bộ lọc gửi lên.
- Tài khoản thật không thấy số mẫu ở bất kỳ khối nào.
- Có người dùng thật rồi thì tài khoản thử vẫn dùng được; "Chạy thử" trên Studio vẫn theo luật cũ.
- Bản sao lưu không chứa mật khẩu dạng đọc được, token hay khóa mã hóa.
