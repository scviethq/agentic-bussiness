# Lát 4: quy tắc, vẽ luồng, trợ lý thiết kế

**Mục tiêu:** BA khai quy tắc và luồng trên trang, chạy thử tình huống trước khi phát hành, và đổi được thẩm quyền bằng một câu nói: trợ lý đưa ra khác biệt, người bấm nhận rồi mới vào bản nháp. Đọc cùng mục 5.6, 6, 7, 9.4 và 10 của [thiết kế chi tiết](../../../thiet-ke-chi-tiet.md).

## Quyết định

| # | Chọn | Vì sao |
|---|---|---|
| 1 | Ba bản phát hành: 0.14.0 quy tắc, 0.15.0 luồng, 0.16.0 trợ lý | Mỗi bản dùng được riêng |
| 2 | Lưu qua đường sửa từng phần tử có từ 0.11.0 | Đã có xét xung đột và kiểm hình dạng |
| 3 | Thử quy tắc và luồng chạy bằng `core` ở trung tâm, không viết lại phép xét ở giao diện | Thử ra sao thì chạy thật ra vậy |
| 4 | Thử được cả phần đang gõ chưa lưu. Kết quả thử lưu thành kịch bản mẫu bằng một nút | BA không phải tự viết kịch bản |
| 5 | Kịch bản mẫu nằm ngay dưới quy tắc hoặc luồng của nó, có dấu đạt hay không | Sửa xong thấy ngay hỏng chỗ nào |
| 6 | Canvas dùng React Flow. Vị trí khối ở `layout`, chưa có thì tự xếp | Đã chốt ở mục 15. `layout` không tính là thay đổi khi phát hành |
| 7 | Nối bước bằng ô chọn ở bảng thuộc tính, và kéo dây trên canvas; hai cách cùng sửa một chỗ | Dùng được bằng bàn phím và trên điện thoại |
| 8 | Trợ lý không có đường lưu và không có đường phát hành. Nó trả danh sách sửa; máy chủ kiểm trên bản sao rồi hiện khác biệt; người bấm Nhận thì lưu bằng quyền của người đó | Mục 9.4 |
| 9 | Trợ lý chạy bằng model giả cho tới khi có khóa API | Chưa được phép gọi model trả tiền |
| 10 | Mô tả nghiệp vụ BA gõ cho trợ lý phải qua bộ dò dữ liệu cá nhân trước khi gửi | K15 và chính sách dữ liệu cá nhân |

## 0.14.0. Quy tắc và con số

- [x] **1. Danh mục đủ tool và sự kiện** cho trang khai: tên, đầu vào, đầu ra, đọc hay ghi.
- [x] **2. Đường thử quy tắc** và kết quả từng kịch bản mẫu.
- [x] **3. Con số doanh nghiệp tự đổi:** khai tham số và ràng buộc giữa hai tham số.
- [x] **4. Bảng quyết định:** dữ liệu vào, số liệu cần tra, phép tính, dòng, cấp duyệt, quy tắc riêng cho đơn vị.
- [x] **5. Quy tắc chặn:** công cụ bị canh, điều kiện, chặn hay xin duyệt, cho qua một lần.
- [x] **6. Thử ngay và lưu thành kịch bản mẫu.**
- [x] **7. Lên server 0.14.0.**

## 0.15.0. Luồng

- [x] **8. Canvas một luồng:** đủ mười loại khối, chia làn theo phần mềm, vị trí lưu ở `layout`.
- [x] **9. Bảng thuộc tính từng loại khối,** cách bắt đầu và điểm kết thúc, chỉ cho chọn dữ liệu đã có trên mọi đường đi tới bước đó.
- [x] **10. Chạy thử tình huống:** nhập câu trả lời giả từng bước, đường đi hiện trên canvas, lưu thành kịch bản mẫu.
- [x] **11. Agent trong luồng** và việc của vai trò gắn với luồng.
- [x] **12. Bản đồ doanh nghiệp:** phần mềm, phân hệ, luồng đi qua đâu.
- [x] **13. Lên server 0.15.0.**

## 0.16.0. Trợ lý thiết kế

- [x] **14. Đề xuất:** danh sách sửa, lý do, điều khoản gốc; làm lại khi bản nháp đã đổi.
- [x] **15. Vòng gọi tool của trợ lý** với model giả và adapter Claude, có trần số bước và chi phí.
- [x] **16. Khung trợ lý trên Studio:** hỏi, xem khác biệt và lỗi, Nhận hoặc Bỏ.
- [x] **17. Đi trọn:** đổi thẩm quyền bằng một câu nói, xem khác biệt, phát hành; test trên trình duyệt.
- [x] **18. Lên server 0.16.0.**

## Phải đúng

| Tình huống | Kết quả |
|---|---|
| Mở một quy tắc hay luồng của bản ví dụ rồi lưu lại | Không đổi chữ nào |
| Bỏ tham số còn quy tắc dùng | Vẫn lưu nháp, hiện lỗi phải sửa |
| Bỏ quy tắc | Kịch bản mẫu của nó đi theo |
| Bảng quyết định | Dòng cuối luôn là "còn lại", không bỏ và không dời được |
| Thử quy tắc bằng số để trống | Nói thiếu số nào, không báo lỗi chung chung |
| Kéo khối trên canvas | Không tính là thay đổi cần phát hành |
| Người chỉ được xem | Thử được, không lưu được |
| Trợ lý đề xuất trên bản nháp đã cũ | Không nhận được, phải hỏi lại |
