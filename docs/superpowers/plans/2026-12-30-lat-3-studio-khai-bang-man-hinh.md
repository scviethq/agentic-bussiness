# Lát 3: khai doanh nghiệp bằng màn hình

**Mục tiêu:** BA tạo một doanh nghiệp mới, khai tổ chức, phần mềm, vai trò, màn hình rồi phát hành mà không mở file nào. Đọc cùng mục 5 và mục 10 của [thiết kế chi tiết](../../../thiet-ke-chi-tiet.md).

## Quyết định

| # | Chọn | Vì sao |
|---|---|---|
| 1 | Lưu từng phần tử, kèm nội dung người sửa đã thấy (`before`). Khác với bản trong CSDL thì báo xung đột | Hai BA sửa hai chỗ khác nhau không chặn nhau |
| 2 | Sai hình dạng thì từ chối; sai nội dung vẫn lưu và hiện ở danh sách lỗi | Nháp là để sửa dần, giống tải file lên |
| 3 | Các bước là các trang của cùng một bản nháp, không phải trình hướng dẫn bắt đi tuần tự | BA quay lại sửa nhiều lần |
| 4 | Danh sách lựa chọn (loại phân hệ, phần mềm, loại dữ liệu, tool) lấy từ danh mục, không viết cứng ở giao diện | Thêm phần mềm mới không phải sửa Studio |
| 5 | Địa chỉ, tài khoản phần mềm không nhập ở Studio | Đã chốt: nhập ở bản chạy |
| 6 | Quy tắc và luồng vẫn sửa bằng file tới lát 4 | Cần canvas |
| 7 | Vẫn giữ tải file lên và xuống | Sao chép giữa hai doanh nghiệp, và lối thoát khi màn hình thiếu ô |

## 0.11.0. Tổ chức và phần mềm

- [x] **1. Đường lưu từng phần tử:** `GET /design/doc`, `PATCH /design/items`.
- [x] **2. Trang Tổ chức:** hồ sơ, giờ làm việc, cây đơn vị.
- [x] **3. Trang Phần mềm và phân hệ:** gom phân hệ vào phần mềm, đặt tên, đơn vị nào dùng.
- [x] **4. Mỗi trang hiện số lỗi còn phải sửa.** Bấm lỗi để tới đúng chỗ thì làm ở 0.12.0, khi đã có đủ trang.
- [x] **5. Lên server 0.11.0.**

## 0.12.0. Kết nối và vai trò

- [x] **6. Trang Kết nối:** phần mềm thật, loại dữ liệu nằm ở đâu, bản gốc, trường riêng.
- [x] **7. Trường gửi cho AI:** che, thay bằng mã, hay giữ lại.
- [x] **8. Trang Vai trò:** phạm vi, quyền theo phân hệ, công việc. Có mẫu vai trò để chọn.
- [x] **9. Lên server 0.12.0.**

## 0.13.0. Màn hình và phát hành

- [x] **10. Trang Màn hình:** chọn khối, cột, nút; menu và trang chủ của từng vai trò; xem trước với số mẫu.
- [x] **11. Xem khác biệt chi tiết** tới từng trường trước khi phát hành, hỏi lý do khi lùi bản.
- [x] **12. Hai bộ màn hình còn lại** của Workspace.
- [x] **13. Đi trọn:** tạo doanh nghiệp mới chỉ bằng màn hình, có test trên trình duyệt.
- [ ] **14. Lên server 0.13.0.**

## Phải đúng

| Tình huống | Kết quả |
|---|---|
| Hai BA sửa hai đơn vị khác nhau cùng lúc | Cả hai được lưu |
| Hai BA sửa cùng một đơn vị | Người sau được báo, không đè mất bản của người trước |
| Mạng đứt, bấm lưu lại đúng nội dung | Không báo xung đột giả |
| Xóa phần mềm còn phân hệ bên trong | Vẫn lưu nháp, hiện lỗi phải sửa, không phát hành được |
| Tài khoản chỉ được xem | Xem được, không sửa được |
