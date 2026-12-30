# Đổi con số, nạp file Excel và lịch chạy

Từ phiên bản 0.5.0, trang của mỗi doanh nghiệp trên Studio có thêm ba phần: **Con số của doanh nghiệp**, **Dữ liệu lấy từ file** và **Lịch chạy**. Ba phần này hiện ra khi doanh nghiệp đã phát hành ít nhất một lần.

Nên làm [lat-1b.md](lat-1b.md) trước, và làm cả hai trên một doanh nghiệp thử.

## Phần 1. Cho BA

### 1. Đổi một con số

Trước đây, muốn đổi mức chiết khấu tự duyệt từ 5% thành 7% phải sửa file rồi phát hành lại. Giờ đổi ngay trên trang:

1. Ở phần **Con số của doanh nghiệp**, bấm **Đổi con số**.
2. Sửa **Mức chiết khấu tự duyệt** thành `7`, ghi lý do, bấm **Gửi**.
3. Con số này cần hai người, nên nó nằm ở khung **Đang chờ xác nhận**. Một người khác mở trang này và bấm **Xác nhận**.
4. Chạy thử với chiết khấu `6`: đơn đi thẳng, không cần Trưởng phòng duyệt.

**Người xác nhận** phải là một tài khoản Studio khác, đã đặt mật khẩu, và có quyền vận hành ở doanh nghiệp này hoặc là quản trị. Chưa có ai thì thêm ở phần **Người tham gia**. Người đề nghị không tự xác nhận được, chỉ rút lại được.

Số nào cần hai người là do bản thiết kế khai. Doanh nghiệp chỉ có một người thì bản thiết kế cũng nói luôn: không cho đổi (mẫu Minh Phát chọn cách này), hoặc cho đổi nhưng 24 giờ sau mới áp dụng.

Vài điều nên biết:

| Chuyện | Kết quả |
|---|---|
| Đơn đang chờ duyệt lúc bạn đổi số | Vẫn theo số cũ. Chỉ đơn mới theo số mới. Riêng số nào bản thiết kế ghi `"apply": "immediately"` thì áp dụng ngay cho mọi đơn |
| Muốn đổi trước dịp Tết rồi đổi về | Gửi mức Tết với **Áp dụng từ** là ngày bắt đầu, rồi gửi mức cũ với ngày sau Tết. Số cần hai người thì phải xác nhận xong lần đầu mới gửi được lần sau. Các số đã hẹn hiện ngay cạnh số đang dùng |
| Hẹn nhầm | Gửi lại số bạn muốn với đúng ngày giờ đã hẹn. Lần sau thay lần trước |
| Doanh nghiệp đặt 7, sau đó bạn phát hành bản có mặc định 8 | Vẫn chạy 7. Muốn theo mặc định thì vào Đổi con số, chọn **Thôi tự đặt** |
| Bản thiết kế mới chỉ cho tối đa 6 mà doanh nghiệp đang đặt 7, hoặc đã hẹn 7 | Chưa phát hành được. Đổi con số trước, kể cả số đã hẹn |
| Bạn đang sửa thì có người khác đổi trước | Chưa gửi được. Trang ghi số đó vừa đổi từ mấy thành mấy; số bạn gõ còn nguyên, xem lại rồi bấm **Gửi** lần nữa |
| Quay về một bản cũ không cho mức 7 | Vẫn quay về được. Số không hợp dùng mặc định của bản cũ, và trang ghi rõ điều đó |

Mọi lần đổi, kể cả lần bị từ chối, được giữ lại và không xóa được. Trang hiện 50 lần gần nhất ở **Các lần đổi**.

### 2. Ngày nghỉ

Mở **Ngày nghỉ**, thêm ngày, ghi lý do, bấm **Lưu ngày nghỉ**. Hạn tính theo giờ làm việc sẽ bỏ qua các ngày này. Ngày nghỉ áp dụng ngay cho đơn mới, không cần người thứ hai. Đơn đang dở giữ danh sách ngày nghỉ lúc nó bắt đầu.

Luồng chạy theo lịch **vẫn chạy vào ngày nghỉ**.

### 3. Lấy công nợ từ file Excel

Mẫu Minh Phát định lấy công nợ từ NetSuite. Muốn dùng file thì sửa hai chỗ trong bản thiết kế rồi phát hành:

1. Trong `module_instances.mi_kt1.data`, sửa dòng `receivable`. `sys_5` là hệ thống loại bảng tính đã có sẵn trong mẫu:

   ```json
   "receivable": { "mode": "synced", "every": "1d", "master": true, "system_id": "sys_5" },
   ```

2. Trong `rules.rule_credit_limit.facts`, sửa `max_age` của `debt` và `credit_limit` từ `"30m"` thành `"2d"`. Số này nghĩa là: file nạp quá 2 ngày thì coi như không có. Để `30m` thì nửa tiếng sau khi nạp là đơn bị chặn hết. Studio sẽ nhắc nếu bạn để số này ngắn hơn chu kỳ nạp.

Phát hành xong, phần **Dữ liệu lấy từ file** hiện mục công nợ.

**Nạp file:**

1. Bấm **Nạp file mới**, rồi **Mở trang nạp file**. Trang này nằm ở địa chỉ của doanh nghiệp, không phải Studio, vì file có dữ liệu khách.
2. Chọn file `.xlsx` hoặc `.csv`, tối đa 5 MB, 50.000 dòng và 600.000 ô. File đầy 50.000 dòng thì chỉ nên có khoảng 12 cột.
3. Kiểm mỗi mục đang lấy ở cột nào. Trang tự đoán theo tên cột, và nhớ cách chọn của lần trước.
4. Xem số dòng và tổng tiền chênh bao nhiêu so với lần trước, rồi bấm nhận. Chênh nhiều bất thường thì có thể là nhầm file.

Đường dẫn dùng một lần và hết hạn sau 15 phút. **Ai có đường dẫn là nạp được file**, nên đừng gửi vào nhóm chat.

Sai một dòng là cả file không được nhận. Trang chỉ ra từng dòng sai, tối đa 50 dòng đầu. Sửa trong Excel rồi chọn lại file. Số đang dùng không đổi cho tới khi bạn bấm nhận. Mỗi lần nhận **thay toàn bộ** lần trước, nên file phải có đủ mọi khách.

**Khách không có trong file thì đơn của họ bị chặn,** không phải coi như nợ 0. Phần mềm không biết khách đó không nợ, hay kế toán quên ghi. Vì vậy file cần có cả khách không nợ, ghi số nợ là `0`. Khách mới cũng phải thêm vào file. Một khách có nhiều dòng thì số nợ được cộng lại; nếu các dòng ghi hạn mức khác nhau thì đơn của khách đó cũng bị chặn, vì không biết hạn mức nào đúng.

File gốc không được lưu. Chỉ các cột đã chọn được giữ, của 3 lần nạp gần nhất. File đọc thử mà không bấm nhận thì dữ liệu tự xóa sau khoảng một giờ.

**Chạy thử** lúc này có thêm ô **Mã khách trong file công nợ**. Nhập mã của một khách có trong file.

### 4. Lịch chạy

Phần **Lịch chạy** liệt kê các việc bản thiết kế khai theo lịch, và lần chạy tới.

| Thấy gì | Nghĩa là |
|---|---|
| Một ngày giờ | Tự chạy lúc đó |
| Chờ AI, chưa tự chạy | Việc giao cho AI, phải đợi bản sau. Trong mẫu là "Rà công nợ" và "Theo dõi đơn trễ" |
| Người tự làm trên màn hình | Không có luồng nào để chạy |
| Cần người nhập lúc bắt đầu, chưa tự chạy | Luồng đòi số liệu mà lịch không có để đưa vào |

Mẫu có một việc chạy thật: 7:30 sáng, thứ Hai tới thứ Bảy, nhắc Kế toán trưởng nạp file công nợ. Lúc này chưa có trang cho Kế toán trưởng xem lời nhắc; bạn xem nó đã chạy hay chưa ở **Các lần gần nhất**.

Mỗi việc chạy nhiều nhất một lần mỗi ngày. Lịch đang là 8:00, lúc 7:30 bạn đổi thành 7:00: hôm nay chưa chạy nên nó chạy luôn. Giờ mới đã qua hơn 1 giờ thì hôm nay bỏ, và **Các lần gần nhất** ghi lý do. Hôm nay đã chạy rồi thì đổi giờ chỉ có tác dụng từ ngày sau.

Giờ hiện trên trang là giờ chung. Đơn vị nào đặt giờ riêng thì trang có ghi, và nó chạy theo giờ riêng đó.

## Phần 2. Cho người vận hành

### Trước khi nâng lên 0.5.0

- **Docker trên server phải từ bản 25.** Xem bằng `docker version --format '{{.Server.Version}}'`. Bản cũ hơn không hiểu cách kiểm tra sức khỏe mới của api và web, và không dựng được bản chạy.
- Nâng Studio trước, rồi nâng từng doanh nghiệp. Doanh nghiệp còn ở 0.4.0 vẫn chạy bình thường; phần Con số của họ ghi là phải nâng cấp.
- Hồ sơ đang chờ duyệt lúc nâng cấp sẽ đi tiếp sau đó.
- Bấm Chạy thử đúng lúc đang nâng Studio thì có thể báo lỗi một lần. Bấm lại là được.

### Khi server tắt đúng giờ của lịch

Bật lại trong vòng 1 giờ thì chạy bù. Lâu hơn thì bỏ lần đó, và **Các lần gần nhất** ghi lý do. Cần thì nhắc người phụ trách làm tay.

### Khôi phục

Con số, ngày nghỉ, dữ liệu từ file và lịch đều nằm trong bản sao lưu của doanh nghiệp, nên khôi phục là quay về đúng lúc sao lưu. Khôi phục xong, xem lại phần Con số và phần file: lần đổi hoặc lần nạp sau bản sao lưu đã mất, phải làm lại.

### Khi có lỗi

| Thấy gì | Làm gì |
|---|---|
| "Đường dẫn này đã hết hạn hoặc đã dùng rồi" | Quay lại Studio, bấm Nạp file mới |
| "File đang có mật khẩu, hoặc là file .xls kiểu cũ" | Mở bằng Excel, bỏ mật khẩu, lưu lại dạng `.xlsx` |
| "File CSV không phải dạng UTF-8" | Lưu lại bằng "CSV UTF-8", hoặc dùng `.xlsx` |
| Mọi đơn bị quy tắc nợ chặn | Xem ngày nạp ở phần file. Quá `max_age` thì nạp file mới |
| Chỉ đơn của một khách bị chặn | Khách đó không có trong file, hoặc mã khách trong file khác mã trên đơn |
| Lịch ghi "Không chạy: …" | Đọc lý do đi kèm. Hay gặp là server tắt quá 1 giờ, hoặc chưa có ai giữ vai trò đó |

### So và thử bản thiết kế bằng dòng lệnh

Hai lệnh này chạy trên file, không cần Studio hay mạng. Dùng khi giữ bản thiết kế trong git, hoặc để kiểm trước khi tải lên:

```bash
uv run agb blueprint diff ban-cu.json ban-moi.json     # mỗi mục khác nhau một dòng
uv run agb blueprint simulate ban-moi.json             # chạy các kịch bản mẫu trong phần tests
uv run agb blueprint simulate ban-moi.json --test <mã> # chỉ một kịch bản
```

`simulate` thoát với mã 1 khi có kịch bản sai. Thêm `--json` để máy đọc. Phát hành, quay về bản cũ và nâng cấp thì vẫn dùng nút trên Studio.
