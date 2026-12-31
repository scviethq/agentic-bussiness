# Lát 5: mẫu ngành và mô hình thứ hai

**Đích:** doanh nghiệp sau được tạo từ một mẫu ngành và chỉ khai phần khác; mẫu ra bản mới thì cập nhật được mà không mất phần đã sửa. Một ngành khác hẳn (bán lẻ) chạy trọn đường mà không sửa lõi.

**Thiết kế gốc:** `thiet-ke-chi-tiet.md` mục 5.2, 6 (bước 1), lát 5 ở lộ trình.

## Quyết định

1. **Mẫu là file có phiên bản trong kho mã**, `templates/<khóa>/<số>.json`. Bản đã ra thì không sửa, muốn đổi thì thêm số mới; test giữ mã băm của từng bản. Bản cũ vẫn đi kèm, vì so ba bên cần nó.
2. **Bản nháp vẫn là bản đầy đủ**, kèm khóa và số của mẫu; phần khác được tính ra khi cần. Thiết kế từng định chỉ lưu phần khác, nhưng mọi trang sửa, trợ lý, phát hành và nhật ký đều đang đọc bản đầy đủ, và kết quả cho người dùng như nhau. Cột `removed` vì thế để trống: phần tử có trong mẫu mà không có trong nháp là đã bỏ.
3. **Mẫu không chứa phần của riêng khách**: tên, mã số thuế, kết nối, bảng và cột của phần mềm nguồn, khai báo dữ liệu cá nhân theo bảng. Trang tạo và trang so với mẫu nhắc những việc này còn phải khai.
4. **So theo từng phần tử** (một quy tắc, một vai trò, một luồng…). Hai phần `business` và `ai` so theo từng ô. Vị trí hình vẽ không tính là khác.
5. **Mẫu ra bản mới, gộp ba bên:** doanh nghiệp chưa đụng thì theo mẫu; mẫu không đổi thì giữ của doanh nghiệp; cả hai cùng đổi thì hỏi BA, chọn giữ, lấy mẫu, hoặc gộp cả hai khi hai bên sửa khác ô. Không tự gộp trong im lặng.
6. **Khóa (`locked`)** nằm trong mẫu. Nháp đang theo mẫu thì phần khóa luôn giống mẫu: sửa trang, nạp file, nhận đề xuất của trợ lý đều bị từ chối. Hai mẫu đầu chưa khóa gì, đợi đội BA quyết.
7. **Hai mẫu đầu rút từ bản ví dụ**, không từ khách thật: `san-xuat-ban-buon` (Minh Phát) và `ban-le` (Cửa hàng Hoa Mai). Trên trang ghi rõ như vậy. Có khách thật thì đối chiếu rồi ra số mới.
8. Thôi theo mẫu được bất kỳ lúc nào, nội dung giữ nguyên. Doanh nghiệp đang có cũng gắn vào mẫu để so được.

## Việc

- [ ] `control/templates.py`: đọc mẫu, đặt tên doanh nghiệp vào mẫu, so, gộp ba bên, khóa, rút mẫu từ bản thiết kế. Kèm test.
- [ ] Hai file mẫu; test mọi mẫu: đúng schema, không lỗi chặn, kịch bản đạt, không có kết nối hay mã số thuế, bản đã ra không bị sửa.
- [ ] API: danh sách mẫu, tạo doanh nghiệp từ mẫu, xem khác mẫu, lấy lại theo mẫu, lên bản mới, gắn hoặc thôi theo mẫu; khóa ở mọi đường lưu; quyền; nhật ký.
- [ ] Studio: chọn mẫu ở trang tạo; trang “So với mẫu”; báo có bản mẫu mới ở trang doanh nghiệp.
- [ ] Docker: doanh nghiệp bán lẻ tạo từ mẫu, phát hành, chạy thử, đổi con số; đi thử bằng trình duyệt cả lúc mẫu ra bản mới.
- [ ] Tài liệu, 0.17.0, đưa Studio lên tino2.
