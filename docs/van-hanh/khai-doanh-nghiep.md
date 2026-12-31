# Khai doanh nghiệp trên Studio

Từ phiên bản 0.13.0, BA khai tổ chức, phần mềm, kết nối, dữ liệu gửi AI, vai trò và màn hình ngay trên trang, không phải sửa file JSON. Quy tắc và luồng vẫn sửa bằng file cho tới các bản sau.

Mở doanh nghiệp, ở phần **Bản thiết kế** bấm **Sửa trên trang**. Nên đi lần lượt từ trái sang phải, vì trang sau dùng những gì khai ở trang trước.

- **Tổ chức:** loại hình, giờ làm việc, cây công ty, chi nhánh, phòng ban. Bấm **Thêm bên dưới** ở đơn vị cha.
- **Phần mềm:** mỗi phần mềm công ty đang dùng là một khối, bên trong là các phân hệ chạy trên nó. Phân hệ chỉ dùng cho vài đơn vị thì chọn ở **Đơn vị dùng**.
- **Kết nối:** mỗi khối là phần mềm nào, có những vai trò nào bên trong, và từng loại số liệu (đơn bán, công nợ, tồn kho…) lấy từ đâu, hỏi trực tiếp hay giữ bản sao. Công ty dùng trường tự thêm thì điền ở **Trường riêng của công ty**. Không nhập địa chỉ hay tài khoản ở đây: quản trị của doanh nghiệp nhập trên trang của họ.
- **Dữ liệu gửi AI:** trường nào là dữ liệu cá nhân thì đổi thành mã hoặc giấu đi trước khi gửi cho AI. Trang tự gợi ý những trường có vẻ là dữ liệu cá nhân mà chưa khai; bấm **Xem và khai**, xem lại rồi lưu. **Trường không khai thì gửi nguyên**, nên hãy xử lý hết các gợi ý.
- **Vai trò:** thêm từ mẫu hoặc để trống, rồi chọn quyền ở từng phân hệ và khai các việc của vai trò đó. Có quyền ở một phần mềm thì phải chọn vai trò này tương ứng với vai trò nào trong phần mềm ấy.

- **Màn hình:** mỗi vai trò thấy gì khi đăng nhập. Xem phần dưới.

Bấm **Lưu** là lưu vào bản nháp. Bản đang chạy chỉ đổi khi bấm **Phát hành**.

## Màn hình của từng vai trò

1. Chọn **Vai trò**. Chỉ chọn được màn hình thuộc các phân hệ mà vai trò đã có quyền xem.
2. Ở **Menu**, chọn một mẫu có sẵn rồi bấm **Thêm vào menu**. Nút ↑ ↓ đổi thứ tự. Bấm **Sửa** để xếp vào nhóm hoặc giấu bớt nút.
3. Ở **Trang chủ**, chọn các khối cần thấy ngay khi đăng nhập, rồi chọn cỡ.
4. Muốn đổi cột, bộ lọc hay thêm khối thì xuống **Các màn hình** và bấm **Sửa**. Chưa có mẫu phù hợp thì bấm **Màn hình mới**. Một màn hình dùng chung cho nhiều vai trò, nên sửa ở đây là đổi cho tất cả.

**Xem trước** vẽ màn hình bằng số liệu mẫu, không phải số của doanh nghiệp. Nếu dưới hình có ghi chú số liệu nào đó chưa khai lấy ở đâu thì khi chạy thật khối đó sẽ trống: bấm **Mở trang Kết nối** để khai.

Những điều nên biết trước:

- Giấu nút chỉ làm màn hình gọn hơn. Quyền làm hay không vẫn theo trang **Vai trò**.
- Khối so khớp, biểu mẫu nhập và khối riêng: trên trang chỉ đổi được tiêu đề và cỡ, phần bên trong sửa bằng file. Biểu mẫu nhập chưa xem trước được.
- Màn hình so khớp tiền về và lịch máy hiện chỉ để xem. Nút ghép tiền với phiếu thu, kéo thả lệnh sản xuất và nhờ AI đề xuất chưa hiện. Lịch máy chưa có công suất của máy.
- Báo cáo tài chính tính số phát sinh bằng Nợ trừ Có. Nạp sổ cái từ Excel thì phải bỏ các bút toán kết chuyển cuối năm sang tài khoản 911, nếu không doanh thu và chi phí sẽ về 0. Bộ nối Odoo chưa đọc sổ cái.

## Phát hành và dùng lại bản cũ

Trước khi phát hành, danh sách khác biệt ghi rõ từng chỗ: trước là gì, sau là gì. Dùng lại một bản cũ thì phải ghi **Vì sao dùng lại**; lý do được giữ trong lịch sử phát hành.

## Khi gặp trục trặc

| Thấy gì | Làm gì |
|---|---|
| "… vừa có người khác sửa" | Chép lại phần đang gõ, bấm **Thôi**, mở lại để xem bản của họ rồi sửa tiếp |
| "… lỗi phải sửa trước khi phát hành" | Bấm vào để xem. Vẫn lưu nháp được, chỉ chưa phát hành được |
| Không thấy nút **Bỏ** ở một đơn vị | Còn đơn vị bên dưới, hoặc đó là đơn vị gốc |
| Không thấy nút **Bỏ** ở một phần mềm | Còn phân hệ bên trong, đang cấp số liệu, hoặc là phần mềm duy nhất |
| "… chỗ nên xem lại ở trang này" | Không chặn phát hành. Bấm vào để xem, ví dụ số liệu mà bộ nối chưa đọc được |
| Lỗi ghi "(sửa bằng file)" | Lỗi ở quy tắc hoặc luồng, chưa có trang sửa |
| Chọn mẫu vai trò mà không thấy một phân hệ | Doanh nghiệp chưa khai phân hệ đó ở trang **Phần mềm** |
| Không thấy màn hình cần thêm vào menu | Vai trò chưa có quyền xem phân hệ của màn hình đó, cấp ở trang **Vai trò** |
