# Thiết kế, phát hành và chạy thử trên Studio

Trang này đi trọn một vòng: lấy bản thiết kế mẫu, phát hành, chạy thử một đơn hàng, đổi một con số, phát hành lại, rồi quay về bản cũ. Khoảng 15 phút, không cần cài gì ngoài trình duyệt và một trình soạn văn bản như VS Code hay Notepad.

Hãy làm trên một doanh nghiệp thử. Phần mềm nguồn đang là giả: chưa có Odoo hay NetSuite thật, nên không việc nào ở đây chạm tới số liệu của khách.

## Phần 1. Cho BA

### 1. Lấy mẫu

Mở trang của doanh nghiệp, tìm phần **Bản thiết kế**. Bấm **Dùng mẫu Minh Phát**, rồi **Thay bằng mẫu**.

Bản nháp lúc này là một ví dụ đầy đủ: 15 vai trò, các quy tắc duyệt chiết khấu và công nợ, các luồng bán buôn. Tên doanh nghiệp vẫn là tên bạn đã đặt.

Dưới các nút có dòng **Nên xem lại**. Đó là lời nhắc, không cản việc phát hành. Mẫu Minh Phát có hơn hai mươi dòng như vậy, phần lớn vì NetSuite chưa được nối thật.

### 2. Phát hành

Bấm **Phát hành**. Lần đầu hệ thống dựng cả bản chạy nên mất vài phút. Từ lần thứ hai chỉ gửi bản thiết kế sang, xong trong vài giây và không ai bị ngắt.

### 3. Chạy thử một đơn

Ở phần **Chạy thử**, luồng **Đơn nhân viên nhập tay**, nhập chiết khấu `6` rồi bấm nút **Chạy thử**. Người và hàng đều là dữ liệu thử, hệ thống bấm duyệt hộ để đơn đi tới cuối.

Kết quả là từng dòng: giờ, tên bước, chuyện đã xảy ra. Tìm dòng này:

> Xét chiết khấu: Quy tắc “Thẩm quyền duyệt chiết khấu” (Quy chế bán hàng, mục 4.2), dòng 3, bản phát hành số 1: cần Trưởng phòng duyệt

Mẫu cho nhân viên tự duyệt tới 5%, nên 6% phải hỏi Trưởng phòng.

### 4. Đổi một con số

1. Bấm **Tải file xuống**, mở file bằng trình soạn văn bản.
2. Tìm `self_approve_max`. Ngay dưới đó có `"default": 5`. Sửa `5` thành `7`, lưu lại.
3. Bấm **Tải file lên**, chọn file vừa sửa.

Studio liệt kê những gì khác với bản đang chạy: **Sửa tham số: Mức chiết khấu tự duyệt**. Thấy nhiều hơn một dòng là bạn đã lỡ tay sửa chỗ khác.

Lúc này khách vẫn chạy theo bản cũ. Bấm **Phát hành**, chờ xong, chạy thử lại với `6`: lần này không ai phải duyệt, và dòng quy tắc ghi "bản phát hành số 2".

### 5. Đọc lỗi

Có hai loại lỗi:

**File không đúng dạng.** Studio không nhận file, bản nháp giữ nguyên. Hay gặp nhất là thiếu dấu phẩy hoặc dấu ngoặc khi sửa tay.

**Lỗi phải sửa.** Studio đã lưu bản nháp nhưng nút Phát hành tắt cho tới khi hết lỗi. Vài ví dụ, đều từ mẫu Minh Phát:

| Bạn sửa | Studio báo | Nghĩa là |
|---|---|---|
| Mức tự duyệt thành 12 | `params.self_approve_max: mặc định nằm ngoài khoảng cho phép` | Tham số này khai `"max": 10` |
| Mức tự duyệt thành 9 | `Kịch bản “Chiết khấu 8%: Trưởng phòng duyệt”: mong đợi cần duyệt, thực tế tự duyệt` | Bản thiết kế có sẵn ví dụ mẫu nói 8% phải hỏi Trưởng phòng. Nếu 9% đúng là ý của khách thì sửa cả ví dụ đó trong phần `tests` |
| Đặt một con số của kịch bản mẫu trong dấu ngoặc kép, ví dụ `"40000000"` | `Kịch bản “…”: không chạy được, có số liệu viết sai kiểu` | Bỏ dấu ngoặc kép quanh con số |
| Gõ sai mã phân hệ thành `mi_ban9` | `rules.rule_discount_approval.module_instance_ids.0: không có mi_ban9` | Phần đầu là đường đi tới chỗ sai trong file |

Một lỗi có thể kéo theo nhiều dòng. Sửa dòng đầu tiên trước rồi tải lên lại.

"Đã có người sửa bản thiết kế này" nghĩa là một người khác vừa lưu bản nháp. Tải bản mới nhất xuống rồi sửa lại trên đó. "Bản nháp vừa có người sửa" khi bấm Phát hành cũng vậy: Studio hiện bản của người đó để bạn xem trước, rồi bạn bấm lần nữa.

### 6. Quay về bản cũ

Bảng cuối phần Bản thiết kế liệt kê mọi bản đã phát hành. Bấm **Dùng lại bản này** ở bản 1, rồi **Dùng lại**. Vài giây sau chạy thử `6` sẽ lại cần Trưởng phòng duyệt.

Bản nháp không đổi khi dùng lại bản cũ, vẫn là bản có mức 7. Phát hành lần nữa là quay lại mức 7. Muốn sửa tiếp từ bản cũ thì bấm **Tải xuống** ở dòng của bản đó, rồi **Tải file lên**.

### Hồ sơ đang làm dở thì sao

Mỗi hồ sơ đi hết đường theo bản thiết kế lúc nó bắt đầu. Đơn 6% gửi duyệt hôm qua vẫn chờ Trưởng phòng, dù sáng nay bạn đã phát hành mức 7. Chỉ hồ sơ mới theo bản mới.

## Phần 2. Cho người vận hành

### Bản chạy có thêm gì từ 0.4.0

| Tiến trình | Việc |
|---|---|
| `temporal` | Nhớ từng hồ sơ đang ở bước nào. Ghi chung database với bản chạy, ở schema riêng |
| `worker` | Chạy các luồng, gọi tool, kiểm quy tắc |

Bản chạy còn ở 0.3.0 thì vẫn phát hành được, nhưng phần Chạy thử ghi là phải nâng cấp trước. Bấm Nâng cấp như mọi lần, dữ liệu giữ nguyên.

RAM, đo ngày 29/12/2026 trên máy Mac bằng `docker stats`, một bản chạy sau 6 lần chạy thử:

| Dịch vụ | Đang dùng | Giới hạn |
|---|---|---|
| temporal | 97 MB | 384 MB |
| db | 96 MB | 512 MB |
| api | 95 MB | 256 MB |
| worker | 73 MB | 256 MB |
| web | 9 MB | 64 MB |
| backup | 1 MB | 64 MB |
| **Tổng** | **khoảng 370 MB** | **khoảng 1,5 GB** |

Bản 0.3.0 dùng khoảng 118 MB, nên mỗi doanh nghiệp tốn thêm chừng 250 MB. Chưa dùng số này để báo giá: chưa có dữ liệu và người dùng thật.

Tắt trung tâm thì hồ sơ của khách vẫn chạy. Tắt worker thì hồ sơ đứng tại chỗ, bật lại là đi tiếp, không ghi trùng.

### Khôi phục khi có hồ sơ dở

Bản sao lưu chứa cả dữ liệu lẫn vị trí của từng hồ sơ tại cùng một thời điểm. Khôi phục xong, hồ sơ đang chờ duyệt lúc sao lưu quay lại đúng chỗ chờ duyệt.

**Đơn nhập sau bản sao lưu thì mất khỏi hệ thống. Nhưng chứng từ đã ghi sang phần mềm nguồn (Odoo, NetSuite…) thì vẫn còn ở đó.** Trước khi khôi phục, ghi lại giờ của bản sao lưu. Khôi phục xong thì mở phần mềm nguồn, lọc chứng từ tạo sau giờ đó và báo cho khách. Nhập lại những đơn ấy mà không kiểm là thành hai chứng từ.

### Khi có lỗi

| Thấy gì | Làm gì |
|---|---|
| Chạy thử báo "Bộ phận triển khai không trả lời" | Worker của trung tâm chưa chạy. Bật lại rồi bấm lần nữa |
| Chạy thử báo "Bộ máy chạy luồng chưa lên" hoặc "Chưa nối được bộ máy chạy luồng" | Xem log `worker` và `temporal`: `docker logs biz-<tên miền con>-live-worker-1`. Trên server thì theo [coolify.md](coolify.md#xem-log) |
| "Chưa gửi được bản 2, bản chạy vẫn dùng bản 1" | Khách không bị ảnh hưởng. Đọc phần lý do ở cuối câu: bản chạy tự kiểm lại bản thiết kế khi nhận, và từ chối bản nó không chạy được. Sửa rồi phát hành lại |
| "Chưa rõ bản chạy đã nhận bản 2 chưa" | Mất mạng đúng lúc gửi. Muốn dùng bản 2 thì bấm Dùng lại bản này ở bản 2. Không muốn nữa thì bấm ở bản đang chạy. Bỏ mặc thì bản 2 sẽ được gửi lại ở lần Chạy lại hoặc Khôi phục tới |
| "Bản chạy chưa biết khóa ký đang dùng" | Trung tâm vừa đổi khóa ký. Bấm Tạm dừng rồi Chạy lại, sau đó phát hành lại |
| Nâng cấp xong bị lùi, lý do có "Bộ máy chạy luồng của bản chạy chưa lên" | Worker của bản mới không lên được trong hai phút. Xem log `worker` |
| `worker` khởi động lại liên tục | Thường do `temporal` chưa lên. `docker logs biz-<tên miền con>-live-temporal-1` |

Hồ sơ bị kẹt vì phần mềm nguồn ngừng, thiếu hàng hay không có người duyệt thì xử lý theo [lat-1a.md](lat-1a.md#hồ-sơ-bị-kẹt).
