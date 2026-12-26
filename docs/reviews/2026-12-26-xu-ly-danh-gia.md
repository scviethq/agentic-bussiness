# Cách xử lý từng phát hiện của đánh giá độc lập

**Đã có [đánh giá lần 2](2026-12-26-danh-gia-doc-lap-lan-2.md).** Lần đó xác nhận sáu mục đã đóng trên giấy (1, 2, 7, 9, 11, 12), chín mục còn lại mới xong một phần. Bảng dưới là lời của người thiết kế; khi khác nhau thì theo báo cáo lần 2. Xem mục cuối.

Ngày 26/12/2026. Báo cáo gốc: [2026-12-26-danh-gia-doc-lap.md](2026-12-26-danh-gia-doc-lap.md).

**"Đã sửa trên giấy" nghĩa là tài liệu, schema hoặc kế hoạch đã nói rõ cách làm. Chưa có gì được chứng minh bằng code.** Tôi không tự chấm lại điểm; muốn có điểm mới thì cho đánh giá lại độc lập.

Viết tắt: **CT** là thiết kế chi tiết, **KN** là thiết kế kết nối, **VM** là thiết kế views và methods, **KH** là kế hoạch lát 0.

| # | Phát hiện | Đã làm gì | Còn lại |
|---|---|---|---|
| 1 | Không có cách nâng schema | Giữ từng phiên bản trong `versions/`; hàm nâng từng bước, `/api/health` báo phiên bản đọc được, bản chạy từ chối bản lạ (CT 5.3, KH Task 0 và 2) | Viết code ở Task 0 |
| 2 | Kế hoạch lát 0 có năm chỗ sai | Bỏ ghi cứng schema 1.1; bộ quét chống kẹt; tách `/retry` khỏi `/publish`; đủ cột cho bản phát hành; nhiều khóa ký (KH Task 2, 4, 6, 7) | Viết code |
| 3 | Ba cách viết quy tắc, luồng, quyền | Schema 1.3 chốt một cách viết, theo mockup vì đầy đủ nhất. CT, mọi mockup, trang ví dụ từng bước và sơ đồ dữ liệu đã đổi theo. Phần `tests` khai kịch bản mẫu, mã K25 chặn phát hành khi kết quả khác mong đợi (CT 5.6) | Mới thử trên hai doanh nghiệp mẫu, chưa phải ba |
| 4 | AI ghi được mà không ai xác nhận | Khối `human_task` có `review_of`, mã K17, `auto` phải ghi rõ (CT 6, 7) | |
| 5 | Khai báo chuyển đổi không khớp tên trường tool | Nối nguồn gốc từng trường qua gói phân hệ và adapter, mã K20 (KN 8) | |
| 6 | Quy tắc cứng, phép tính chưa định nghĩa | `facts`, `calc`, `waiver`, thứ tự khi chồng nhau (CT 6). Quy tắc nợ vượt hạn mức và chi tiền mặt cộng dồn đã viết được trong ví dụ | 20 kịch bản mẫu chạy đúng bằng bộ chạy thử nhỏ trong `schemas/check.py`, chưa chạy trên ZEN Engine |
| 7 | Người duyệt đi vắng, công ty nhỏ kẹt | Ủy quyền trên Workspace, chủ được tự duyệt có ghi nhật ký, `approval_policy` (CT 6) | |
| 8 | Chưa kiểm phần mềm Việt Nam | Bản khai năng lực adapter, năm khai báo, bảng hiện trạng, đường nạp Excel, phép thử hai tuần (KN). Khách đầu tiên dùng Odoo và NetSuite nên đã đọc tài liệu hai hãng (KN 5b) | **Chưa thử với tài khoản thật nào.** MISA chưa rõ đọc được công nợ không. Bravo, Fast phải hỏi hãng |
| 9 | Kế thừa mẫu chưa rõ | Bản nháp giữ phần khác, có phần đã bỏ và phiên bản mẫu; cột có sẵn từ lát 0 (CT 5.2) | Thử thật ở lát 5 |
| 10 | Nhiều pháp nhân | `tax_code`, bảng nối đơn vị với mã nguồn, tham số theo đơn vị (KN 9, CT 5.5) | |
| 11 | Việc theo lịch không có chỗ khai | `start.schedule`, `start.event`, agent chạy nền chỉ đọc (CT 7, 9.1) | |
| 12 | Kho bí mật và đăng nhập quá muộn | Bản tối thiểu ở đầu lát 2a (KN 12, CT 16) | |
| 13 | Chi phí mỗi bản chạy | "Gói nhỏ" gộp tiến trình, bản thử tự tắt (CT 4.4) | **Chưa đo RAM.** Đo trong phép thử T, có đủ PostgreSQL và Temporal |
| 14 | Đánh giá, truy vết, chi phí AI sơ sài | Bộ thử có số câu và ngưỡng, nhật ký agent, ngân sách tháng (CT 9.3, VM 7) | Ngưỡng và độ trễ là đề xuất, chưa đo |
| 15 | Luật AI, quyền xóa | Danh sách chuẩn bị, nhãn AI, thời hạn lưu và thao tác che `ai_call` (CT 12, 13.2) | **Cần luật sư** |

Điểm nhỏ khác:

| Điểm | Xử lý |
|---|---|
| Hai BA cùng sửa bị xung đột cả bản | So theo từng phần tử (CT 5.2) |
| Giao nhiều đợt, từng dòng hàng | `for_each` cho từng dòng. Giao nhiều đợt vẫn do tool lo |
| Trả lại để sửa | `return_to`, có giới hạn số lần |
| Hóa đơn điện tử không hủy được | `undo` là việc giao cho người |
| Kênh thông báo | Email trước, Zalo sau (KN 10) |
| Kế hoạch lát 0 bỏ `CoolifyDriver` | Tách thành lát 0a và 0b |

## Những tiêu chí chỉ tăng điểm khi có số đo

Sửa tài liệu không giúp được các mục này: công sức BA mỗi khách, chi phí mỗi bản chạy, thời gian tới giá trị đầu tiên, nối phần mềm đang dùng. Vì vậy có ba phép thử chạy song song với lát 0 (CT 16).

## Sau đánh giá lần 2

Lần 2 nêu 15 phát hiện mới, chủ dự án đã duyệt sửa hết. **Cả 15 đã sửa trên giấy.** Các số dòng trong báo cáo lần 2 là của bản trước khi sửa. Tôi không tự chấm lại điểm.

| # | Phát hiện | Đã làm gì | Còn lại |
|---|---|---|---|
| 1 | "Gửi đơn" đi vòng qua duyệt | Nút chạy luồng `wf_quick_order`, cùng quy tắc chiết khấu và hạn mức nợ. Tool ghi đã có quy tắc động thì không được gắn thẳng vào nút, trừ khi BA ghi `direct_reason` (K26). Có kịch bản mẫu chiết khấu 40% | Cổng tool phải chặn thật ở lát 1 |
| 2 | Hai công ty không thể mỗi bên giữ công nợ | K23 xét theo từng đơn vị. Bán buôn ở Odoo và bán lẻ ở KiotViet cùng giữ đơn hàng đã khai được | Cổng tool chọn đúng nơi theo đơn vị, lát 1 |
| 3 | Tắt worker phải đợi 10 phút | Thêm nhịp báo sống trong lúc chờ Docker (KH Task 8) | Chưa chạy thử nhịp báo sống |
| 4 | Bảy lỗi nhỏ trong kế hoạch lát 0 | Sửa cả bảy trong KH. Giữ dữ liệu thì giữ luôn mật khẩu | Viết code |
| 5 | Khai báo dữ liệu cá nhân không nối tới bảng thật | Sửa tên bảng và trường theo bản khai adapter, khai thêm khách ở Odoo. `check.py` so khai báo với bản khai adapter; trường nào chưa nối được thì báo (K20) | Bản khai lấy từ tài liệu, chưa đối chiếu tài khoản thật |
| 6 | Chặn nợ dùng số cũ tới một giờ | `max_age` trong `facts`, bắt buộc khi nguồn đồng bộ (K28). Quy tắc nợ cộng thêm đơn chưa ra hóa đơn | |
| 7 | Bước giao cho người không khai kết quả, có thể tạo hai đơn | `human_task.output`. Mở màn hình từ một việc thì nút gửi chỉ trả dữ liệu về luồng | |
| 8 | Vài điều thường gặp chưa khai được | Từ chối thẳng, báo cho vai trò hoặc khách, giá sàn từng dòng, ngày cuối tháng, giờ làm việc | Một lịch làm việc chung cho cả doanh nghiệp, chưa khai riêng từng đơn vị |
| 9 | Duyệt phát sinh từ quy tắc cứng không có chỗ chờ | CT 6, mục "Khi quy tắc cứng đòi duyệt"; nhánh `on_blocked` | |
| 10 | Tool chưa có schema | `schemas/module/v1`, sáu phân hệ mẫu có đủ tham số vào và kết quả | |
| 11 | Bộ kiểm để lọt nhiều lỗi | Thêm kiểm tên tool, sự kiện, bước, tham số, cây tổ chức; K17 xét theo nguồn dữ liệu. 82 ca sai phải bị bắt. Chạy lại bộ lỗi của người đánh giá: bắt 30 trên 32 | Hai ca không chặn, cố ý: quy tắc chép thừa không ai hỏi chỉ cảnh báo (K27); chu kỳ đồng bộ dài vẫn hợp lệ, số quá cũ bị `max_age` chặn lúc chạy |
| 12 | Lịch hẹn Odoo không có ô khách | Khai trường riêng, không có thì suy từ người dự, không ra thì ghi "chưa rõ khách" (KN 5b). Màn Kiểm tra kết nối đếm số lịch có khách | Cách suy từ người dự chưa thử |
| 13 | Nâng cấp, khôi phục không thuộc lát nào; lát 2 quá to | Đưa vào 0b. Tách 2a (chỉ xem, chưa AI) và 2b (ghi, duyệt, chat) | |
| 14 | Tài liệu, ví dụ, mockup nói khác nhau | JSON trong mockup Quy tắc, Luồng lấy từ `examples/minh-phat.json`; mockup nào hiện dữ liệu đều được kiểm bằng schema | Việc kiểm mockup chạy tay, chưa nằm trong `check.py` |
| 15 | Đo RAM thiếu Temporal | Chuyển vào phép thử T, đo với đủ PostgreSQL, Temporal và các tiến trình rỗng | Chưa đo |

Trong lúc sửa còn thấy thêm một chỗ hở: hai quy tắc cùng việc, một chung một riêng cho chi nhánh, không có cách chọn. Đã thêm `replaces` (CT 6, K24).

**Việc không sửa được bằng giấy:** thử với tài khoản Odoo, NetSuite, KiotViet thật; đo RAM; đo ngưỡng của AI; bấm giờ công BA; ý kiến luật sư.
