# Xếp lịch sản xuất

Người kế hoạch bấm **Đề xuất lịch**, xem lịch mới, đồng ý thì lịch được ghi vào phần mềm nguồn. Dời từng lệnh bằng chuột cũng được.

> Mới thử trên số liệu mẫu. Trước khi cho một xưởng dùng, hãy đối chiếu lịch đề xuất với người kế hoạch của xưởng đó.

## Cho người kế hoạch

**Dời một lệnh.** Mở **Lịch sản xuất**, kéo lệnh sang giờ khác hoặc máy khác. Một khung hiện ra để xem lại máy và giờ, bấm **Đồng ý, ghi** thì mới ghi. Trên điện thoại hoặc khi không dùng chuột: mở **Xem dạng bảng** rồi bấm **Dời lệnh** ở dòng đó. Lệnh đã bắt đầu làm thì không dời được.

**Xếp lại cả lịch.**

1. Bấm **Đề xuất lịch**, chọn đơn vị. Đơn vị phải nằm trong công ty có người giữ vai trò Kế hoạch sản xuất.
2. Hồ sơ mở ra, có bảng từng lệnh (lệnh phải dời ở trên), lịch mới và lịch đang có. Cột **Vì sao vẫn trễ** ghi lý do của lệnh còn trễ.
3. Đồng ý thì bấm **Đồng ý, đi tiếp**. Không đồng ý thì bấm **Hủy hồ sơ**; chưa có gì được ghi.

Lệnh nào vừa bị người khác đổi trong lúc bạn đang xem thì được bỏ qua và ghi rõ trong hồ sơ, không bị ghi đè.

**Hỏi AI về lệnh trễ** mở trang Hỏi AI với câu hỏi điền sẵn. Bạn sửa lại nếu cần rồi tự bấm gửi. AI chỉ trả lời, không xếp lịch.

## Máy xếp theo thứ tự nào

1. Tổng số ngày trễ ít nhất.
2. Số lệnh trễ ít nhất.
3. Phải dời ít lệnh nhất, và dời gần nhất.

Lệnh đang làm và lệnh sắp bắt đầu được giữ nguyên. "Sắp" là 24 giờ, đổi ở con số **Không dời lệnh bắt đầu trong bao lâu tới**.

## Cho BA: khai gì

| Khai | Ở đâu | Không khai thì |
|---|---|---|
| Danh sách máy, giờ bắt đầu ca, số giờ chạy mỗi ngày | **Kết nối**, phân hệ Sản xuất, mục Máy | Lấy các máy có tên trong lệnh, tính theo giờ làm việc của doanh nghiệp. Biểu đồ tải máy không có vạch sức máy |
| Các máy làm được của từng lệnh, cách nhau dấu phẩy | **Kết nối**, mục Lệnh sản xuất | Chỉ đổi giờ, không đổi máy |
| Số giờ máy cần của lệnh | **Kết nối**, mục Lệnh sản xuất | Lấy số giờ làm việc giữa bắt đầu và kết thúc đang ghi |
| Hạn giao | **Kết nối**, mục Lệnh sản xuất | Lệnh đó không bao giờ tính là trễ |
| Ngày làm, giờ làm | Trang **Tổ chức**. Ngày nghỉ lễ khai ở Con số của doanh nghiệp | Tính 8 giờ mỗi ngày, từ thứ hai đến thứ bảy |

Tên máy trong lệnh phải trùng với tên trong danh sách máy. Chỗ nào đang tính thay thì hồ sơ có ghi.

**Doanh nghiệp mới** tạo từ mẫu "Sản xuất và bán buôn" có sẵn luồng này. **Doanh nghiệp đang theo bản 1 của mẫu** mở trang **So với mẫu** để lấy bản 2.

**Lệnh sản xuất nằm trong Excel.** Nền tảng không ghi ngược vào file, nên nút **Đề xuất lịch** và **Dời lệnh** sẽ báo chưa ghi được. Hãy thêm màn hình **Lịch đề xuất** vào menu của người kế hoạch: mở ra là thấy lịch mới, rồi họ tự sửa file và nạp lại.

**Nút trên màn hình khác.** Ở trang **Màn hình**, khi sửa một màn hình có thêm hai loại nút: chạy một luồng, và hỏi AI một câu soạn sẵn. Nút ghi thẳng và kéo thả chỉ có trong mẫu "Lịch sản xuất" hoặc khai bằng file.

## Chưa làm được

- Chưa có bộ nối nào ghi lệnh sản xuất vào phần mềm thật. Bộ nối Odoo chưa đọc lệnh sản xuất, bộ nối NetSuite chờ tài khoản thử.
- Nhiều công đoạn nối nhau, thời gian thay khuôn, thiếu nguyên liệu, ca khác nhau giữa các ngày.
- Mỗi lần xếp tối đa 500 lệnh chưa xong.
