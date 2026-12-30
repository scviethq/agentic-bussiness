# Khai doanh nghiệp trên Studio

Từ phiên bản 0.12.0, BA khai tổ chức, phần mềm, kết nối, dữ liệu gửi AI và vai trò ngay trên trang, không phải sửa file JSON. Màn hình, quy tắc và luồng vẫn sửa bằng file cho tới các bản sau.

Mở doanh nghiệp, ở phần **Bản thiết kế** bấm **Sửa trên trang**. Nên đi lần lượt từ trái sang phải, vì trang sau dùng những gì khai ở trang trước.

- **Tổ chức:** loại hình, giờ làm việc, cây công ty, chi nhánh, phòng ban. Bấm **Thêm bên dưới** ở đơn vị cha.
- **Phần mềm:** mỗi phần mềm công ty đang dùng là một khối, bên trong là các phân hệ chạy trên nó. Phân hệ chỉ dùng cho vài đơn vị thì chọn ở **Đơn vị dùng**.
- **Kết nối:** mỗi khối là phần mềm nào, có những vai trò nào bên trong, và từng loại số liệu (đơn bán, công nợ, tồn kho…) lấy từ đâu, hỏi trực tiếp hay giữ bản sao. Công ty dùng trường tự thêm thì điền ở **Trường riêng của công ty**. Không nhập địa chỉ hay tài khoản ở đây: quản trị của doanh nghiệp nhập trên trang của họ.
- **Dữ liệu gửi AI:** trường nào là dữ liệu cá nhân thì đổi thành mã hoặc giấu đi trước khi gửi cho AI. Trang tự gợi ý những trường có vẻ là dữ liệu cá nhân mà chưa khai; bấm **Xem và khai**, xem lại rồi lưu. **Trường không khai thì gửi nguyên**, nên hãy xử lý hết các gợi ý.
- **Vai trò:** thêm từ mẫu hoặc để trống, rồi chọn quyền ở từng phân hệ và khai các việc của vai trò đó. Có quyền ở một phần mềm thì phải chọn vai trò này tương ứng với vai trò nào trong phần mềm ấy.

Bấm **Lưu** là lưu vào bản nháp. Bản đang chạy chỉ đổi khi bấm **Phát hành**.

| Thấy gì | Làm gì |
|---|---|
| "… vừa có người khác sửa" | Chép lại phần đang gõ, bấm **Thôi**, mở lại để xem bản của họ rồi sửa tiếp |
| "… lỗi phải sửa trước khi phát hành" | Bấm vào để xem. Vẫn lưu nháp được, chỉ chưa phát hành được |
| Không thấy nút **Bỏ** ở một đơn vị | Còn đơn vị bên dưới, hoặc đó là đơn vị gốc |
| Không thấy nút **Bỏ** ở một phần mềm | Còn phân hệ bên trong, đang cấp số liệu, hoặc là phần mềm duy nhất |
| "… chỗ nên xem lại ở trang này" | Không chặn phát hành. Bấm vào để xem, ví dụ số liệu mà bộ nối chưa đọc được |
| Lỗi ghi "(sửa bằng file)" | Lỗi ở màn hình, quy tắc hoặc luồng, chưa có trang sửa |
| Chọn mẫu vai trò mà không thấy một phân hệ | Doanh nghiệp chưa khai phân hệ đó ở trang **Phần mềm** |
