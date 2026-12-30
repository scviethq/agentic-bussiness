# Lát 2b: ghi, duyệt và AI

**Mục tiêu:** hai vai trò xử lý trọn một hồ sơ trên trang của doanh nghiệp, một phần qua chat. Thiết kế: [thiet-ke-chi-tiet.md](../../../thiet-ke-chi-tiet.md) mục 6, 7, 9, 11, 13.1; [màn hình và thao tác](../specs/2026-12-26-views-methods-workspace-design.md); [bộ chuyển đổi](../specs/2026-12-25-bo-chuyen-doi-du-lieu-ca-nhan-design.md).

Bộ máy đã có sẵn việc bắt đầu hồ sơ, giao việc, duyệt, gỡ hồ sơ kẹt (`engine/desk.py`). Lát này mở chúng ra cho người dùng, nối luồng với nguồn thật, rồi mới thêm AI. Chia ba bản, mỗi bản dùng được ngay.

## Quyết định

1. **Ba bản:** 0.8.0 làm việc và duyệt; 0.9.0 ghi vào Odoo; 0.10.0 AI. Bản sau hỏng không giữ chân bản trước.
2. **Hồ sơ của người thử và người thật dùng nguồn khác nhau.** Người thử: nguồn mẫu, không bao giờ ra ngoài. Người thật: Odoo hoặc file; chưa nối thì bước đó dừng và nói rõ thiếu kết nối nào, không ghi vào nguồn mẫu.
3. **Người thử thấy cùng một bộ số liệu** ở màn hình và ở luồng: lên đơn xong thì đơn hiện trong "Đơn của tôi".
4. **Trình duyệt không gửi tên tool hay tên luồng.** Nó gửi màn hình, thao tác và các ô; máy chủ tra bản đang chạy.
5. **Mở một việc từ "Việc của tôi" thì nút gửi chỉ trả dữ liệu về luồng**, không chạy thao tác của màn hình.
6. **Ghi vào Odoo tắt sẵn.** Quản trị bật riêng cho từng kết nối, sau khi kiểm tra thấy tài khoản ghi được. Bản thiết kế chi tiết đòi mức `tested`, tức đã thử với tài khoản của khách; việc bật của quản trị chính là lần thử đó, và lần ghi đầu phải có người xác nhận ở nguồn.
7. **AI chạy bằng model giả cho tới khi có khóa.** Đổi sang model thật là điền khóa ở bản chạy, không phát hành lại.
8. **NetSuite chờ tài khoản thử**, không viết mò.

## 0.8.0. Làm việc và duyệt

- [x] **1. Nguồn theo hồ sơ:** worker chọn nguồn theo người lập hồ sơ (thử hay thật); một bộ số liệu thử chung cho màn hình và luồng.
- [x] **2. Thao tác:** `POST /api/views/{view}/methods/{method}`: bắt đầu luồng, mở màn hình khác, xuất bảng. Khối `form`: ô nhập sinh từ khai báo, ô chọn khách và mặt hàng tra bằng tool đọc, xem trước giá trị đơn.
- [x] **3. Việc của tôi:** việc được giao, hồ sơ tôi lập, thông báo; điền và gửi trả về luồng.
- [x] **4. Hộp duyệt:** duyệt, từ chối, trả lại; thấy đủ số liệu và quy tắc đã đòi duyệt.
- [x] **5. Trang hồ sơ:** đang ở bước nào, ai đã làm gì, quy tắc nào khớp; hủy; chủ gỡ hồ sơ kẹt.
- [x] **6. Ủy quyền duyệt:** cho ai, vai trò nào, từ ngày nào tới ngày nào.
- [ ] **7. Lên server 0.8.0**, chạy trọn một đơn bằng hai tài khoản thử ở "Minh Phát tập".

## 0.9.0. Ghi vào Odoo

- [ ] **8. Ghi đơn, hủy đơn, giữ hàng** qua Odoo; tìm lại bằng khóa chống trùng trước khi tạo; thử với Odoo 17, 18, 19 dựng tạm.
- [ ] **9. Công tắc cho phép ghi** ở trang Kết nối; worker đọc được khóa kết nối.
- [ ] **10. Lên server 0.9.0.**

## 0.10.0. AI

- [ ] **11. `privacy`:** từ điển mã thay thế, chuyển đi và dịch lại; trường đã khai mà chưa chuyển được thì ngừng gọi AI.
- [ ] **12. `ai-gateway`:** một cửa gọi model, model giả, trần chi phí mỗi lượt và mỗi tháng, nhật ký.
- [ ] **13. Bước `agent` trong luồng** và người kiểm lại.
- [ ] **14. Chat:** hỏi số liệu bằng tool đọc, thẻ xác nhận để bắt đầu luồng, nhật ký từng bước.
- [ ] **15. Bộ đánh giá** chạy bằng model giả; chạy lại với model thật khi có khóa.
- [ ] **16. Lên server 0.10.0.**

## Phải đúng

| Tình huống | Kết quả |
|---|---|
| Bấm đúp "Gửi đơn", hoặc mạng đứt rồi bấm lại | Một hồ sơ, một đơn |
| Người lập đơn mở Hộp duyệt | Không thấy, và gọi thẳng API cũng bị chặn |
| Hai người cùng duyệt | Người sau thấy "Đã có người xử lý" |
| Người thật gửi đơn khi chưa nối Odoo | Hồ sơ dừng, nói thiếu kết nối; không có đơn giả |
| Worker đang tắt mà người dùng bấm duyệt | Nhận, và chạy tiếp khi worker lên lại |
| Người bị thu vai trò trong lúc đang mở việc | Gửi bị từ chối |
| Tên khách nằm trong trường đã khai | Không có trong nội dung gửi AI, kể cả khi người dùng gõ tay tên đó |
