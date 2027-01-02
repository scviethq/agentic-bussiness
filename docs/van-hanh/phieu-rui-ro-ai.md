# Phiếu tự phân loại rủi ro AI của nền tảng

Bản nháp ngày 30/12/2026, cập nhật 2/1/2027 cho phiên bản 0.18.0. **Chưa có luật sư xem.** Đây là bản tự khai để chuẩn bị theo Luật Trí tuệ nhân tạo 134/2025/QH15, không phải kết luận pháp lý. Mỗi doanh nghiệp dùng nền tảng cần một phiếu riêng, lập từ phiếu này.

## AI làm gì

| Việc | Ai kiểm lại |
|---|---|
| Trả lời câu hỏi về số liệu bán hàng, tồn kho, công nợ | Người hỏi, có nhật ký lấy số từ đâu |
| Lập sẵn thẻ để bắt đầu một luồng, ví dụ lên đơn | Người hỏi xem lại và bấm gửi, sau đó đi qua luồng duyệt |
| Làm một bước trong luồng, ví dụ đọc và tóm tắt | Bước duyệt của luồng, do BA khai |
| Đề xuất sửa bản thiết kế trong Studio (từ 0.16.0) | BA xem khác biệt rồi bấm Nhận, sau đó còn bước phát hành |

## AI không làm gì

- Không tự ghi vào phần mềm của doanh nghiệp.
- Không tự lưu và không tự phát hành bản thiết kế.
- Không tự duyệt. Hạn mức và điều kiện duyệt do quy tắc BA khai quyết định.
- Không xem được số liệu mà người hỏi không được xem.
- Không dùng để tuyển dụng, chấm điểm nhân viên, chấm điểm tín dụng cá nhân hay nhận dạng người.

## Rủi ro và cách giảm

| Rủi ro | Đang làm gì | Còn hở |
|---|---|---|
| Dữ liệu cá nhân ra nước ngoài | Trường đã khai được đổi thành mã; mặc định tắt với số liệu thật | Trường chưa khai và tên lạ gõ tay thì gửi nguyên |
| Dữ liệu cá nhân nằm trong câu hỏi hay tài liệu BA dán vào Studio | Câu có điện thoại, căn cước, email thì không gửi; các chỗ như vậy trong bản nháp được che | Tên người, địa chỉ không nhận ra được |
| Nội dung bản thiết kế đi tới bên AI mà quản trị chọn: Anthropic, OpenAI hoặc Google (trợ lý Studio, từ 0.18.0) | Trang ghi tên bên nhận trước khi lưu khóa; bỏ khóa thì không tự gửi sang bên khác; có nhật ký ai đổi | Chưa đối chiếu điều khoản giữ dữ liệu của OpenAI và Google. Khóa Gemini miễn phí cho Google dùng lại nội dung |
| AI nói sai số | Số lấy qua tool, có nhật ký nguồn, có câu nhắc xem lại | Chưa đo tỷ lệ sai với model thật |
| Chữ trong dữ liệu xúi AI làm bậy | AI không có tool ghi; đường dẫn AI viết ra không bấm được | Bộ câu hỏi tấn công còn ít, mới chạy với AI giả |
| Tốn tiền ngoài ý muốn | Trần mỗi câu hỏi, ngân sách mỗi tháng | Tiền là ước lượng |
| Người dùng tưởng là người thật trả lời | Trang ghi rõ "AI viết", hoặc "AI giả trả lời" | |

## Tự xếp loại

Đề nghị xếp vào mức **trung bình trở xuống**: AI hỗ trợ tra cứu nội bộ, người dùng quyết định, không tự gây hậu quả. Mức chính thức và nghĩa vụ thông báo cần luật sư xác nhận.

## Phải xong trước khi bật cho số liệu thật

- [ ] Luật sư xem phiếu này, và cho ý kiến về việc gửi dữ liệu đã đổi thành mã ra nước ngoài.
- [ ] BA rà đủ các trường dữ liệu cá nhân của doanh nghiệp đó.
- [ ] Chạy bộ câu hỏi đánh giá với model thật và đạt.
- [ ] Doanh nghiệp biết nhà cung cấp AI giữ nội dung 30 ngày và đồng ý.
- [ ] Có nơi sao lưu ngoài server, đặt ở Việt Nam.
