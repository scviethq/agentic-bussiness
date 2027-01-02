# Lát 7: xếp lịch sản xuất

**Mục tiêu:** người kế hoạch sản xuất bấm "Đề xuất lịch", xem lịch mới cạnh lịch cũ và vì sao lệnh nào vẫn trễ, duyệt thì lịch được ghi vào phần mềm nguồn. Dời từng lệnh bằng cách kéo trên lịch cũng được.

**Nguồn:** [màn hình và thao tác, mục Xếp lịch sản xuất](../specs/2026-12-26-views-methods-workspace-design.md#xếp-lịch-sản-xuất-aps).

| Phần | Nội dung | Phiên bản |
|---|---|---|
| **7a** | Nút ghi thẳng vào phần mềm và nút hỏi AI bấm được; kéo lệnh trên lịch máy | 0.21.0 |
| **7b** | Bộ xếp lịch, luồng đề xuất rồi duyệt rồi ghi, màn hình so lịch cũ và mới | 0.21.0 |

Thiết kế gốc nói làm lát này sau khi có dữ liệu thật về máy. Hiện chưa có. Vì vậy mọi thứ khác nhau giữa các xưởng đều được khai hoặc đọc từ nguồn, thiếu thì có cách tính thay và màn hình nói rõ đang tính thay. Số liệu mẫu dùng để thử. Có dữ liệu thật thì đối chiếu lại trước khi cho khách dùng.

## Quyết định

1. **Bộ xếp lịch viết bằng Python thuần, chưa dùng OR-Tools.** OR-Tools kéo theo pandas và numpy, làm image to thêm và vượt mức RAM đang cấp cho mỗi doanh nghiệp. Bài toán của bản đầu là mỗi lệnh chạy trên một máy, cỡ vài trăm lệnh, nên cách xếp theo hạn giao rồi đổi chỗ dần cho tới khi không khá hơn là đủ. Test so kết quả với cách thử hết mọi thứ tự trên các ca nhỏ. Khi khách cần nhiều công đoạn nối nhau hoặc thời gian thay khuôn thì xét lại OR-Tools; đầu vào và đầu ra của tool giữ nguyên.
2. **AI không xếp lịch và không sửa kết quả.** Lý do trễ do bộ xếp lịch nói ra, không phải AI đoán.
3. **Thứ tự ưu tiên:** tổng số ngày trễ ít nhất, rồi số lệnh trễ ít nhất, rồi dời ít lệnh nhất. Hai lịch tốt như nhau thì giữ lịch gần với lịch cũ hơn.
4. **Không dời lệnh đang chạy, đã xong, đang kiểm, và lệnh sắp bắt đầu.** "Sắp" là bao lâu thì doanh nghiệp khai, mặc định một ngày làm việc.
5. **Thông tin máy là tùy chọn:**

   | Thiếu | Cách tính thay |
   |---|---|
   | Danh sách máy | Các máy có tên trong lệnh sản xuất |
   | Giờ làm của máy | Giờ làm việc của doanh nghiệp |
   | Lệnh làm được trên máy nào | Giữ nguyên máy, chỉ đổi giờ |
   | Số giờ làm của lệnh | Số giờ làm việc giữa bắt đầu và kết thúc cũ |
   | Hạn giao | Không tính là trễ, xếp sau các lệnh có hạn |

6. **Người duyệt xong thì từng lệnh được ghi riêng**, qua cổng tool như mọi lệnh ghi khác. Lệnh đã bị ai đó đổi ở phần mềm nguồn từ lúc tính tới lúc ghi thì bỏ qua và nói ra, không ghi đè.
7. **Phần mềm nguồn chỉ cho đọc** (Excel, NetSuite hiện nay) vẫn xem được đề xuất và tải về bảng tính, không có nút ghi.
8. **Nút ghi thẳng dùng chung cho mọi màn hình**, không riêng sản xuất. Quyền, quy tắc cứng, chống ghi trùng và nhật ký do cổng tool lo như cũ. Việc nào có quy tắc phải xét trước thì vẫn phải qua luồng, trừ khi BA đã ghi lý do gọi thẳng.

## Cách làm 7a

- [x] `engine/actions.py`: `shown` trả thêm nút loại `tool` (ô nhập sinh từ tham số của tool, trừ ô đã có giá trị từ dòng hay thao tác kéo) và loại `ask`. Nguồn không ghi được thì nút ghi rõ vì sao, như nút bắt đầu luồng.
- [x] `POST /api/views/{view}/methods/{method}/run` với `request_id`: máy chủ tự tra tool nào, trình duyệt không được nói. Gửi lại cùng mã thì không ghi lần hai.
- [x] `manufacturing.reschedule_job`: kiểm máy có thật, giờ mới không ở quá khứ, lệnh chưa chạy; giữ nguyên độ dài theo giờ làm việc. Nguồn giả và số mẫu nhận `update`.
- [x] Lịch máy: kéo ngang đổi giờ, kéo sang hàng khác đổi máy, thả thì hỏi lại. Không dùng chuột thì có nút "Dời lệnh" ở dạng bảng, mở ô chọn máy và giờ.
- [x] Nút hỏi AI mở trang chat, điền sẵn câu hỏi và bộ lọc đang chọn, người dùng tự bấm gửi.
- [x] Studio: bỏ chữ "sẽ bấm được ở bản sau" và cho chọn hai loại nút này.
- [x] Test: không có quyền; gửi lại; quy tắc chặn; lệnh đang chạy; tài khoản thử không chạm nguồn thật; kéo thả trên trình duyệt thật.

## Cách làm 7b

- [x] Phân hệ sản xuất: thêm loại dữ liệu `machine` (mã, tên, giờ làm mỗi ngày, nhóm) và các trường tùy chọn của lệnh: mã máy, nhóm máy làm được, số giờ, mức ưu tiên. Mẫu Excel có thêm trang Máy.
- [x] `modules/scheduling.py`: hàm thuần, không đọc giờ hệ thống, cùng đầu vào thì cùng kết quả. Trả: lịch mới, các lệnh phải dời, lệnh còn trễ và lý do (máy kín chỗ, hạn đã qua, không còn đủ giờ), những gì đã tính thay.
- [x] `manufacturing.propose_schedule` (chỉ đọc) và `manufacturing.machine_load` có công suất khi biết giờ làm của máy.
- [x] Luồng mẫu "Xếp lịch sản xuất": tính, người kế hoạch xem, ghi từng lệnh, báo kết quả. Không có gì để dời thì kết thúc ngay.
- [x] Trang hồ sơ: bước của người hiện được bảng và lịch máy, lịch cũ mờ bên dưới lịch mới.
- [x] Test: so với thử hết mọi thứ tự trên ca nhỏ; 300 lệnh trên 20 máy xong trong 10 giây với RAM đang cấp; lệnh bị đổi giữa chừng; duyệt hai lần; nguồn hỏng giữa chừng rồi chạy tiếp.

## Làm khác kế hoạch

- Hai phần ra chung một bản 0.21.0, vì nút **Đề xuất lịch** và nút **Dời lệnh** nằm trên cùng một màn hình.
- Đường gọi của nút ghi là `/methods/{method}/write`.
- Máy chỉ có ba trường: tên, giờ bắt đầu ca, số giờ chạy mỗi ngày. Bỏ mã máy, nhóm máy và mức ưu tiên. Lệnh khai thẳng các máy làm được, khớp theo tên.
- Lịch cũ vẽ thành một lịch riêng bên dưới lịch mới. Vẽ mờ chồng lên nhau thì không đọc được khi nhiều lệnh đổi chỗ.
- Giữ nguyên lệnh bắt đầu trong 24 giờ tới, tính theo đồng hồ.
- Kéo thả đã thử bằng trình duyệt thật trên số liệu mẫu, làm tay. Bài kiểm tra tự động của phần này chạy trên trình duyệt giả lập.
- Nguồn chỉ cho đọc: luồng không bắt đầu được, nên xem đề xuất bằng cách đưa màn hình "Lịch đề xuất" vào menu.

## Chưa làm

- Nhiều công đoạn nối nhau, thời gian thay khuôn, thiếu nguyên liệu, ca làm khác nhau giữa các ngày.
- Đọc và ghi lệnh sản xuất ở Odoo và NetSuite: chưa có bộ nối, chờ tài khoản thử.
