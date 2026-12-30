# Khai doanh nghiệp trên Studio

Từ phiên bản 0.11.0, BA khai tổ chức và phần mềm ngay trên trang, không phải sửa file JSON. Vai trò, kết nối, màn hình, quy tắc và luồng vẫn sửa bằng file cho tới các bản sau.

Mở doanh nghiệp, ở phần **Bản thiết kế** có hai nút **Tổ chức** và **Phần mềm**.

- **Tổ chức:** loại hình, giờ làm việc, cây công ty, chi nhánh, phòng ban. Bấm **Thêm bên dưới** ở đơn vị cha.
- **Phần mềm:** mỗi phần mềm công ty đang dùng là một khối, bên trong là các phân hệ chạy trên nó. Phân hệ chỉ dùng cho vài đơn vị thì chọn ở **Đơn vị dùng**.

Bấm **Lưu** là lưu vào bản nháp. Bản đang chạy chỉ đổi khi bấm **Phát hành**.

| Thấy gì | Làm gì |
|---|---|
| "… vừa có người khác sửa" | Chép lại phần đang gõ, bấm **Thôi**, mở lại để xem bản của họ rồi sửa tiếp |
| "… lỗi phải sửa trước khi phát hành" | Bấm vào để xem. Vẫn lưu nháp được, chỉ chưa phát hành được |
| Không thấy nút **Bỏ** ở một đơn vị | Còn đơn vị bên dưới, hoặc đó là đơn vị gốc |
| Không thấy nút **Bỏ** ở một phần mềm | Còn phân hệ bên trong, đang cấp số liệu, hoặc là phần mềm duy nhất |
