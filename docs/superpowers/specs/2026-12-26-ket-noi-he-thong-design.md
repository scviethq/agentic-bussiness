# Kết nối với phần mềm doanh nghiệp đang dùng

| | |
|---|---|
| Ngày | 26/12/2026 |
| Trạng thái | Chưa có code, chưa thử với tài khoản thật nào. Đã chốt ngày 26/12: khách đầu tiên dùng Odoo và NetSuite; nền tảng không tự giữ lịch thăm hay chỉ tiêu (mục 11) |
| Trả lời phát hiện | 5, 8, 10, 12 của [đánh giá độc lập](../../reviews/2026-12-26-danh-gia-doc-lap.md) |
| Dữ liệu đi kèm | [schemas/adapter/v1/](../../../schemas/adapter/v1/adapter.schema.json), năm khai báo adapter: Odoo, NetSuite, KiotViet, MISA, bảng tính |

## 1. Vấn đề

Nền tảng không tự làm ERP, nên giá trị của nó phụ thuộc vào việc đọc và ghi được phần mềm khách đang có. Thiết kế cũ có lớp adapter nhưng chưa nói phần mềm nào ở Việt Nam nối được tới đâu. Nếu để tới khách đầu tiên mới biết không đọc được công nợ thì đã muộn.

**Cách xử lý: mỗi phần mềm có một bản khai năng lực.** BA thấy ngay trên Studio phần mềm này làm được gì, chưa làm được gì, và điều đó đã được thử thật hay mới đọc trong tài liệu.

## 2. Ví dụ

Cửa hàng Hoa Mai có 15 người, bán trên KiotViet, ghi sổ quỹ bằng Excel.

1. BA chọn KiotViet cho "Bán hàng và kho", chọn Bảng tính cho "Sổ quỹ".
2. Studio đọc bản khai năng lực và báo: tồn kho xem được ngay; đơn hàng đồng bộ mỗi 15 phút; lịch thăm khách thì KiotViet không có.
3. BA phát hành. Quản trị kỹ thuật mở bản chạy, dán mã kết nối của KiotViet và bấm **Kiểm tra kết nối**.
4. Bản chạy đọc thử mỗi loại dữ liệu một trang, rồi hiện danh sách chi nhánh để nối "Cửa hàng 1" với chi nhánh tương ứng.
5. Thu ngân mở "Tra tồn kho" và thấy số mới nhất, kèm giờ lấy số.

## 3. Các cách đã cân nhắc

| Cách | Được | Mất | Kết luận |
|---|---|---|---|
| **A. Tự viết adapter nhỏ, có bản khai năng lực** | Kiểm soát quyền, chống ghi trùng, dữ liệu ở trong nước | Tốn công cho từng phần mềm | **Chọn** |
| B. Dùng nền tảng kết nối có sẵn (iPaaS) | Có nhiều kết nối sẵn | Dữ liệu đi qua bên thứ ba, thường ở nước ngoài; ít phần mềm Việt Nam | Loại, trái N11 |
| C. Cho agent điều khiển giao diện web của phần mềm | Nối được cả nơi không có API | Dễ hỏng khi giao diện đổi, khó chống ghi trùng, khó kiểm quyền | Loại cho thao tác ghi |
| D. Đọc thẳng CSDL của phần mềm khách | Đọc được mọi thứ | Phụ thuộc cấu trúc nội bộ, ghi thẳng dễ hỏng sổ | Chỉ dùng để đọc, khi khách và hãng đồng ý |

## 4. Bản khai năng lực của một adapter

Schema: `schemas/adapter/v1/adapter.schema.json`. Trích bản khai KiotViet:

```yaml
key: kiotviet
limits: {reads_per_hour: 5000, page_size: 100}
entities:
  stock: {read: live, changed_since: true, write: [], evidence: documented}
  order: {read: live, changed_since: true, write: [create, update, cancel], write_result: final, evidence: documented}
events: {mode: push, signature: hmac_sha256, reply_within_seconds: 5, reconcile_every: 30m}
idempotency: {strategy: reference, field: description, evidence: unknown}
```

| Mục | Để làm gì |
|---|---|
| `read` | `live` hỏi ngay, `list` chỉ lấy danh sách, `import` nạp file, `none` không đọc được |
| `write_result` | `final` có hiệu lực ngay, `request` chỉ là đề nghị chờ người, `async` kết quả về sau |
| `limits` | Cổng tool chia lượt gọi, không để báo cáo dùng hết lượt của màn hình tra cứu. `concurrent` là số lượt gọi cùng lúc, tính chung với phần mềm khác của khách |
| `credential_max_days` | Khóa kết nối sống bao lâu, để bản chạy đổi trước hạn |
| `events` | Nguồn tự báo hay phải hỏi định kỳ, phải trả lời trong bao lâu |
| `idempotency` | Cách tránh tạo hai chứng từ khi mạng đứt giữa chừng |
| `fields` | Tên chuẩn của nền tảng ứng với bảng và trường nào ở nguồn (mục 8) |
| `evidence` | Mức chắc chắn: `unknown`, `third_party`, `documented`, `sandbox`, `tested` |

**Chỉ mức `tested` mới được bật ghi khi chạy thật.** Mức thấp hơn vẫn cho đọc ở môi trường thử.

## 5. Hiện trạng các phần mềm hay gặp

Tra ngày 26/12/2026. **Chưa dòng nào được thử với tài khoản thật.**

| Phần mềm | Đọc | Ghi | Báo thay đổi | Mức chắc chắn |
|---|---|---|---|---|
| **KiotViet** | Hàng, tồn, đơn, hóa đơn, khách (có số nợ hiện tại), sổ quỹ | Đơn, hóa đơn, khách | Có webhook cho tồn, đơn, hóa đơn, khách | Đã đọc tài liệu của hãng |
| **MISA AMIS Kế toán** | Danh mục khách, vật tư. **Công nợ, sổ cái, tồn: chưa tìm thấy** | Chứng từ, ở dạng đề nghị chờ kế toán sinh chứng từ | Có gọi lại kết quả ghi | Trang trợ giúp của hãng và nguồn bên thứ ba |
| **Sapo** | Đơn, khách, hàng. Tồn: chưa thấy trong phần đã đọc | Đơn, khách, hàng | Có webhook | Đã đọc một phần tài liệu của hãng |
| **Haravan** | Chưa đọc | Chưa đọc | Chưa đọc | Mới biết giới hạn: thùng 80 lượt, hồi 4 lượt mỗi giây |
| **Odoo 19** | Khách, hàng, tồn, đơn, lịch hẹn, công nợ, sổ cái, sao kê | Khách, đơn, lịch hẹn | Quản trị Odoo dựng tự động hóa để gửi ra | Đã đọc tài liệu và mã nguồn bản cộng đồng. Chi tiết ở mục 5b |
| **NetSuite** | Khách, hàng, đơn, hóa đơn, lịch hẹn, lệnh sản xuất. Tồn theo kho và chỉ tiêu: chưa xác nhận | Khách, đơn, lịch hẹn | Phải cài script vào tài khoản khách; giai đoạn đầu hỏi định kỳ | Đã đọc tài liệu của Oracle. Chi tiết ở mục 5b |
| **Bravo, Fast** | Chưa rõ | Chưa rõ | Chưa rõ | Không thấy tài liệu kỹ thuật công khai, phải hỏi hãng |
| **Excel, CSV** | Nạp file | Không, chỉ xuất file mới | Không | Do nền tảng tự làm |
| **Zalo OA (ZNS)** | Không áp dụng | Gửi thông báo theo mẫu đã duyệt | Chưa đọc | Nguồn bên thứ ba, xem mục 10 |

Hai điều rút ra:

- **Adapter thật đầu tiên là Odoo, rồi NetSuite,** theo khách đầu tiên. KiotViet làm sau.
- **Với MISA, đừng hứa đọc công nợ.** Trong lúc chờ xác nhận, kế toán xuất bảng công nợ ra Excel và nạp vào. Màn hình vẫn chạy, chỉ khác là số liệu mới tới lần nạp gần nhất.

## 5b. Khách đầu tiên: Odoo và NetSuite

Đọc tài liệu ngày 26/12/2026, chưa có tài khoản để thử. Phần nào nằm ở hệ thống nào là việc BA khai trên Studio. Ví dụ Minh Phát đặt kế toán và kho ở NetSuite, khách hàng và bán hàng ở Odoo, chỉ tiêu ở Excel; tổ hợp khác chỉ cần đổi khai báo.

### Bộ màn hình sale cần gì

| Màn hình cần | Ở Odoo | Ở NetSuite | Ở Excel |
|---|---|---|---|
| Lịch thăm: xem, thêm, dời | `calendar.event`. **Không có ô khách hàng** | `calendarEvent`, có sẵn ô khách hàng (`company`) | Chỉ xem |
| Đánh dấu đã thăm | Không có sẵn, khai trường riêng của công ty | Chưa thấy trong phần đã đọc, khai trường riêng | Cột trong file |
| Chỉ tiêu tháng | Cả nhóm: `crm.team`. Từng người: tính năng Commissions, chưa đọc tên bảng | Quota theo người và tháng. Có trên giao diện, chưa chắc đọc được qua API | Nạp file, chắc chắn chạy |
| Lên đơn nhanh | `sale.order` | `salesOrder` | Không |
| Tra tồn | `stock.quant` | `aggregateItemLocation`, theo nguồn bên thứ ba | Theo lần nạp gần nhất |
| Công nợ | `account.move.line` | `transaction`, theo nguồn bên thứ ba | Theo lần nạp gần nhất |

**Lịch Odoo thuộc về khách nào?** Lịch hẹn Odoo 19 chỉ có danh sách người dự. Nền tảng xác định khách theo thứ tự:

1. Trường riêng của công ty, nếu BA khai ở `data.visit.fields.customer_id`.
2. Người dự duy nhất không phải nhân viên.
3. Không xác định được thì lịch vẫn hiện, ghi "chưa rõ khách", và nút Lên đơn mở biểu mẫu để người dùng tự chọn đại lý.

Bước Kiểm tra kết nối cho biết bao nhiêu lịch hẹn rơi vào từng trường hợp. Cách 2 chưa thử với dữ liệu thật.

**Tên bảng của NetSuite** cho khách hàng, công nợ và tồn kho lấy từ nguồn bên thứ ba, chưa thấy trong tài liệu Oracle. Bước Kiểm tra kết nối phải đối chiếu với Records Catalog của khách. Hạn mức nợ và phiếu chi tiền mặt chưa tìm được tên trường.

### Những điểm ảnh hưởng tới cách làm

| Điểm | Odoo | NetSuite |
|---|---|---|
| Điều kiện nối | API JSON-2 cần Odoo 19 và gói Custom. Bản cũ dùng XML-RPC, bị gỡ ở Odoo 22 | REST với OAuth 2.0 và chứng thư. Từ bản 2027.1 không tạo được kết nối mới bằng khóa TBA hay SOAP |
| Khóa kết nối | Sống tối đa ba tháng, bản chạy phải tự đổi trước hạn | Chứng thư, đổi được qua API |
| Giới hạn | Tài liệu không ghi con số | Gói Standard chỉ 5 lượt cùng lúc cho **cả tài khoản**, chung với các phần mềm khác của khách |
| Chống tạo trùng | Không có khóa. Ghi mã hồ sơ vào một trường rồi tìm lại | Tốt: `externalId`, gửi lại thì sửa đúng bản ghi cũ |
| Bản ghi đã xóa | Không thấy API báo. So lại danh sách mã mỗi ngày | Chỉ có nhật ký xóa cho một số loại |
| Nơi đặt dữ liệu | Tùy khách: Odoo Online, Odoo.sh hay máy chủ riêng | Danh sách trung tâm dữ liệu tìm được không có Việt Nam |

**Dữ liệu cá nhân trong NetSuite.** Bộ chuyển đổi của mình chỉ chặn tên thật đi tới AI. Nó không thay đổi việc khách đang lưu dữ liệu ở NetSuite, có thể là ngoài Việt Nam. Khi Workspace ghi khách hàng mới vào NetSuite thì tên thật cũng đi theo. Khách cần tự xác nhận căn cứ pháp lý cho việc này, và nên hỏi luật sư trước khi bật ghi.

### Khi hai hệ thống cùng giữ một khách hàng

- Khách hàng là danh mục dùng chung, nên cả doanh nghiệp chọn **một** nơi giữ bản gốc. Đơn, tồn, công nợ thì mỗi đơn vị một nơi: hai công ty có hai sổ kế toán là khai được. K23 chặn khi một đơn vị có hai nơi giữ.
- Nối mã khách hai bên trong `registry.entity_link`, gợi ý theo mã số thuế rồi người xác nhận. Khách chưa nối thì màn hình ghi rõ "chưa có công nợ" thay vì đoán theo tên.
- Tên khách có ở cả hai bên nên **phải khai chuyển đổi ở cả hai bên**. K12 cảnh báo khi một bên đã khai mà bên kia chưa. Cùng một khách phải ra cùng một mã thay thế.

Những khác biệt này không nằm trong code. Chúng được khai hoặc tự dò khi thiết lập, theo mục 5c.

## 5c. Thiết lập kết nối cho từng công ty

Mỗi công ty dùng một tổ hợp phần mềm khác nhau, nên mọi điểm khác biệt phải là **khai báo** hoặc **tự dò**, không phải sửa code.

Mockup: hai bảng “3. Kết nối: phần mềm và nguồn dữ liệu” và “Bản chạy: Kiểm tra kết nối” trong [bộ mockup Studio và Workspace](https://claude.ai/artifact/4quoCtF1gPLvVYi1nsVv2u).

| Khác nhau ở | Ai lo | Ghi ở đâu |
|---|---|---|
| Dùng phần mềm nào, loại dữ liệu nào ở đâu | BA, bước 2 và 3 trên Studio | `systems.*.connection`, `module_instances.*.data.*.system_id` |
| Trường riêng, ví dụ "đã thăm" | BA, bước 3 | `module_instances.*.data.*.fields` |
| Đọc trực tiếp hay đồng bộ, bao lâu một lần | BA, bước 3 | `mode`, `every` |
| Địa chỉ, tài khoản, khóa | Quản trị kỹ thuật, ở bản chạy | Kho bí mật |
| Phiên bản, gói, trường có thật, quyền đọc và ghi | **Tự dò** khi bấm Kiểm tra kết nối | `registry.connection_probe` |
| Trần số lượt gọi cùng lúc | Quản trị nhập hoặc tự dò, mặc định mức thấp nhất trong bản khai | `registry.system_connection` |
| Chi nhánh, khách hàng ứng với mã nào | Gợi ý, người xác nhận | `registry.source_unit`, `registry.entity_link` |

Ví dụ khai trường riêng của một công ty trên Odoo:

```yaml
mi_crm1:
  system_id: sys_3
  data:
    visit:
      mode: live
      master: true
      fields:
        customer_id: {table: calendar.event, field: x_customer_id}
        done_at:     {table: calendar.event, field: x_visited_at}
```

- **Không khai thì dùng mặc định của adapter.** Phần lớn công ty không phải khai gì thêm.
- **Thiếu dữ liệu thì màn hình tự rút gọn,** không hỏng. Không có `done_at` thì lịch thăm hiện "đã qua giờ"; nguồn không cho ghi thì nút tự ẩn.
- **Một phần mềm có thể có nhiều cách nối** (`variants` trong bản khai adapter). Odoo 17 và Odoo 19 khác cách gọi, nhưng tool, màn hình và luồng phía trên giống nhau.
- **Kết quả dò thuộc về từng bản chạy.** `evidence` trong bản khai adapter nói chung cho mọi khách; muốn bật ghi thì chính bản chạy đó cũng phải qua Kiểm tra kết nối.
- Trường BA khai được kiểm là có thật khi dò. Không có thì báo tên trường và dừng việc bật dữ liệu đó.

## 6. Đọc trực tiếp và bản sao chỉ đọc

Báo cáo tài chính hay biểu đồ theo tháng cần đọc hàng nghìn dòng. Hỏi thẳng nguồn mỗi lần mở màn hình thì chậm và hết lượt gọi. BA chọn cho từng loại dữ liệu:

| Cách | Dùng khi | Ví dụ |
|---|---|---|
| `live` | Cần đúng ngay lúc này, ít dòng | Tra tồn kho, xem một đơn |
| `synced` | Báo cáo, biểu đồ, so khớp | Công nợ mỗi giờ, sổ cái mỗi ngày |

- Bản sao nằm trong CSDL bản chạy, schema `mirror`, **chỉ đọc**. Nguồn vẫn làm chủ.
- Mọi khối trên màn hình ghi rõ "Số liệu lúc 08:05, từ KT-01".
- Quyết định có hậu quả, như giữ hàng hay chặn nợ, luôn hỏi `live`. Nguồn không cho hỏi `live` thì quy tắc phải ghi `max_age`, tuổi tối đa của số liệu (K28). Cũ hơn thì cổng tool đồng bộ lại ngay cho riêng đối tượng đó; vẫn không được thì chặn hoặc vào ngoại lệ, tùy `on_missing`.
- Bản sao cũng chứa dữ liệu cá nhân, nên theo cùng quy định về nơi đặt, sao lưu và xóa.

## 7. Nhận thay đổi từ nguồn

1. Nhận webhook, kiểm chữ ký, ghi vào `runtime.event_inbox`, trả 200 trong chưa tới một giây. Xử lý sau.
2. **Không trả mã 4xx cho webhook có chữ ký đúng,** kể cả khi nội dung lạ. Tài liệu KiotViet ghi rằng họ ngừng gửi tới nơi trả 4xx. Nội dung lạ được cất lại và báo quản trị.
3. Quét lại định kỳ bằng bộ lọc "đổi sau thời điểm", vì webhook có thể mất.
4. Bản chạy trên máy chủ của khách không mở cổng vào thì chỉ dùng quét định kỳ.

## 8. Ghi mà không bị trùng

Tình huống khó nhất: đã gửi lệnh tạo đơn, mạng đứt, không biết nguồn đã tạo hay chưa.

| Nguồn có gì | Cách làm |
|---|---|
| Trường khóa chống trùng | Gửi khóa. Gửi lại bao nhiêu lần cũng ra một chứng từ |
| Không có khóa, nhưng tìm lại được | Ghi mã hồ sơ vào trường ghi chú, tìm lại trước khi tạo |
| Không tìm lại được | **Không tự thử lại.** Đưa hồ sơ vào hàng ngoại lệ để người kiểm ở phần mềm nguồn |

KiotViet hiện thuộc dòng hai: tài liệu tạo đơn không có trường mã tham chiếu ngoài. Cách tìm lại qua ghi chú phải được thử trước khi bật ghi.

### Nối tên trường để bộ chuyển đổi không bị lọt

BA khai trường cần mã hóa theo bảng nguồn, còn agent nhận kết quả theo tên của tool. Hai tên có thể khác nhau, nên cần một chuỗi nối rõ ràng:

```
tool trả customer_name  ─►  gói phân hệ: customer.name  ─►  adapter NetSuite: customer.companyname  ─►  BA khai: token
```

- Mỗi trường kết quả của tool phải ghi lấy từ dữ liệu nào, hoặc ghi `computed` nếu là số được tính ra.
- **Trường không nối được tới bảng thật thì không gửi cho AI** (K20). Đây là lỗi của gói phân hệ hoặc của bản khai adapter, không phải của BA.
- **Trường nối được mà BA không khai thì gửi nguyên,** đúng quy định "không khai thì không chuyển", kèm cảnh báo K12.
- Bộ kiểm thử của `core` chạy cả chuỗi này trên hai ví dụ: tên bảng và trường trong `data_objects` phải khớp bản khai adapter (K13).

## 9. Nhiều công ty, nhiều chi nhánh

Phần mềm nguồn có mã chi nhánh riêng. Bảng `registry.source_unit` trong bản chạy nối hai bên:

| Đơn vị trong bản thiết kế | Hệ thống | Mã ở nguồn |
|---|---|---|
| Cửa hàng 1 | Bán hàng và kho | 10234 |
| Công ty Thương mại | Tài chính và kho | CTY02 |

- Pháp nhân có `tax_code` trong bản thiết kế, dùng để gợi ý cặp nối.
- Bảng này do quản trị kỹ thuật nhập ở bản chạy, vì mã ở nguồn thuộc môi trường.
- **Chưa nối đơn vị nào thì dữ liệu của đơn vị đó không hiện,** thay vì hiện cho tất cả.
- Một người phụ trách hai công ty là hai dòng trong `registry.user_role`, mỗi dòng một đơn vị.

## 10. Thông báo ra ngoài

Email làm trước vì không cần ai duyệt. Zalo làm sau, qua cùng một giao diện `notify`.

Theo tài liệu của các đơn vị trung gian, tin ZNS phải dùng mẫu được Zalo duyệt trước. Tôi chưa đọc được tài liệu gốc của Zalo nên giá và giới hạn cần kiểm lại. Dù qua kênh nào, tin nhắn chỉ có mã hồ sơ và đường dẫn, không có tên, số điện thoại hay số tiền. Việc duyệt vẫn diễn ra trên Workspace sau khi đăng nhập.

| Gửi cho | Trên Workspace | Ra email, Zalo |
|---|---|---|
| Người trong công ty | Đủ nội dung viết ở bước `notify` | Chỉ mã hồ sơ và đường dẫn |
| Khách hàng | Không có | Đúng nội dung viết ở bước `notify`. BA không đưa số tiền hay thông tin cá nhân vào; Zalo thì phải khớp mẫu đã duyệt |

## 11. Lịch thăm, chỉ tiêu và dữ liệu nằm rải rác

**Đã chốt ngày 26/12/2026: nền tảng không tự giữ dữ liệu này.** Lịch thăm và chỉ tiêu nằm ở Odoo, NetSuite, phần mềm khác hoặc Excel; nền tảng chỉ nối vào. Đề xuất "sổ nhẹ" đã bỏ, giả định G1 giữ nguyên.

Một phân hệ có thể lấy từng loại dữ liệu ở nơi khác nhau. Ví dụ đơn hàng ở Odoo, chỉ tiêu ở Excel:

```yaml
mi_ban1:
  system_id: sys_3                 # Odoo
  data:
    order: {mode: live, master: true}
    sales_target: {mode: synced, every: 1d, master: true, system_id: sys_5}   # Excel
```

- Màn hình không đổi khi chuyển nguồn, chỉ đổi dòng khai báo.
- Nguồn không cho ghi thì nút ghi tự ẩn và Studio báo trước (K21). Lịch thăm trong Excel thì chỉ xem được.
- Khách chưa có nơi nào giữ dữ liệu đó thì lập một file Excel theo mẫu.

## 12. Bí mật và đăng nhập

Chuyển từ lát 6 lên lát 2a, bản tối thiểu:

- **Kho bí mật:** file mã hóa bằng `age`, giải mã lúc khởi động, chỉ `gateway` và `privacy` đọc được phần của mình. Kho bí mật chuyên dụng: lát 6 đã xét và chưa dùng, thay bằng đổi khóa cho từng bản chạy, xem [quyết định 6c](../plans/2027-01-02-lat-6-san-sang-cho-khach.md#quyết-định-6c).
- **Đăng nhập:** tài khoản và mật khẩu trong bản chạy, bắt buộc xác thực hai bước cho người có quyền đặt luật và quản trị. Đăng nhập một lần của doanh nghiệp để lại lát 6.

## 13. Phép thử hai tuần, làm song song lát 0

Mục đích là biết sớm, không phải làm sản phẩm. Chỉ đọc, trên tài khoản do khách đồng ý.

| Việc | Xong khi |
|---|---|
| Lấy quyền kết nối phần mềm của khách đầu tiên | Có mã kết nối, có người liên hệ phía hãng nếu cần |
| Đọc thử từng loại dữ liệu mà ba màn hình đầu cần | Mỗi loại có kết quả: đọc được, đọc được một phần, không đọc được |
| Đo độ trễ khi đọc tồn và đơn; với NetSuite, hỏi số giấy phép SuiteCloud Plus và đếm số lượt gọi cùng lúc còn trống | Biết màn hình tra tồn có nhanh không và được dùng bao nhiêu lượt |
| Nhận thông báo thay đổi từ Odoo trong ba ngày | Biết tỷ lệ mất và độ trễ |
| Thử tạo đơn trùng ở tài khoản thử | Odoo: tìm lại được đơn cũ. NetSuite: `externalId` không tạo đơn thứ hai |
| Đếm lịch hẹn Odoo xác định được khách | Biết có cần thêm trường riêng không |
| Dựng một bản chạy có PostgreSQL, Temporal và các tiến trình rỗng | Có số RAM thật của một bản chạy |
| Viết tay bản thiết kế cho khách đó và bấm giờ | Có số giờ thật của BA |

Kết quả ghi vào `evidence` của bản khai năng lực.

## 14. Kiểm tra trước khi phát hành

| Mã | Kiểm tra | Mức |
|---|---|---|
| K20 | Mọi trường kết quả tool nối được tới bảng và trường thật ở nguồn | Chặn với tool mà agent đã khai dùng, cảnh báo với tool khác |
| K21 | Nơi giữ dữ liệu đọc, ghi được những gì màn hình, quy tắc và luồng cần; ghi thật cần mức `tested` | Cảnh báo ở bản nháp, chặn khi phát hành vào môi trường |
| K22 | Mỗi đơn vị có người dùng đã nối với mã ở nguồn | Chặn khi phát hành vào môi trường |
| K23 | Mỗi loại dữ liệu, mỗi đơn vị có đúng một nơi giữ bản gốc; danh mục dùng chung thì cả doanh nghiệp một nơi | Chặn |
| K28 | Quy tắc dùng số liệu đồng bộ phải ghi `max_age` | Chặn |

## 15. Đạt khi

| Kiểm thử | Kết quả cần có |
|---|---|
| Ngắt mạng ngay sau khi gửi lệnh tạo đơn | Nguồn có đúng một đơn, hoặc hồ sơ vào hàng ngoại lệ |
| Gửi webhook sai chữ ký, sai nội dung, gửi trùng | Sai chữ ký bị bỏ; sai nội dung được cất lại; trùng chỉ xử lý một lần |
| Bỏ mất một webhook | Lần quét sau bù được |
| Báo cáo và 20 người tra tồn cùng lúc | Không vượt giới hạn lượt gọi; tra tồn được ưu tiên |
| Adapter đổi tên trường mà quên sửa nối trường | Trường đó không tới AI, có cảnh báo |
| Người của công ty A mở công nợ | Không thấy dòng nào của công ty B, kể cả khi hai công ty dùng hai phần mềm kế toán |
| Đại lý đặt hai đơn cách nhau một phút, cộng lại vượt hạn mức nợ | Đơn thứ hai bị chặn |
| Thêm adapter mới | Không sửa code lõi |
| Chuyển kho từ Odoo sang NetSuite, chỉ tiêu từ Odoo sang Excel | Chỉ đổi khai báo và phát hành lại; màn hình, quy tắc, luồng không đổi |
| Cùng một bản thiết kế nối Odoo 17 và Odoo 19 | Kiểm tra kết nối tự chọn cách nối, màn hình như nhau |

## 16. Nguồn

- [KiotViet Public API](https://www.kiotviet.vn/huong-dan-su-dung-kiotviet/retail-ket-noi-api/public-api/): đã tải và đọc các mục 2.1 đến 2.12.
- [MISA AMIS Kế toán, kết nối qua API](https://helpact.misa.vn/kb/lap-chung-tu-hach-toan-tu-du-lieu-ket-noi-voi-cac-ung-dung-khac-qua-api/): trang trợ giúp. Trang tài liệu Open API của MISA trả lỗi 404 khi tôi mở, nên phần còn lại dựa vào [mô tả của một dự án khác](https://github.com/DOS/Ludy/issues/3854).
- [Sapo API](https://support.sapo.vn/gioi-thieu-api), [webhook của Sapo](https://support.sapo.vn/sapo-webhook), [giới hạn của Haravan](https://docs.haravan.com/docs/omni-apis/api-call-limit/).
- Odoo 19: [API ngoài](https://www.odoo.com/documentation/19.0/developer/reference/external_api.html), [tự động hóa](https://www.odoo.com/documentation/19.0/applications/studio/automated_actions.html), [Commissions](https://www.odoo.com/documentation/19.0/applications/sales/sales/commissions.html), [mã nguồn bản cộng đồng](https://github.com/odoo/odoo/tree/19.0/addons).
- NetSuite: [REST](https://docs.oracle.com/en/cloud/saas/netsuite/ns-online-help/chapter_1540391670.html), [bản ghi hỗ trợ](https://docs.oracle.com/en/cloud/saas/netsuite/ns-online-help/article_3100712104.html), [lịch hẹn](https://docs.oracle.com/en/cloud/saas/netsuite/ns-online-help/article_161013672126.html), [SuiteQL](https://docs.oracle.com/en/cloud/saas/netsuite/ns-online-help/section_157909186990.html), [ghi bằng externalId](https://docs.oracle.com/en/cloud/saas/netsuite/ns-online-help/section_156335203191.html), [ngừng TBA](https://docs.oracle.com/en/cloud/saas/netsuite/ns-online-help/section_0525020842.html), [giới hạn gọi cùng lúc](https://docs.oracle.com/en/cloud/saas/netsuite/ns-online-help/bridgehead_1500275603.html), [quota](https://docs.oracle.com/en/cloud/saas/netsuite/ns-online-help/subsect_1106031127.html).
- [Trung tâm dữ liệu NetSuite](https://www.netsuite.com/portal/assets/public-pdf/ds-netsuite-data-center.pdf): mới đọc qua trích đoạn tìm kiếm, file gốc không tải được.
- Tên bảng NetSuite cho khách hàng, công nợ, tồn kho, đều là nguồn bên thứ ba: [Tim Dietrich](https://timdietrich.me/blog/netsuite-suiteql-customer-invoices-by-date-range/), [CData](https://cdn.cdata.com/help/DNM/ado/pg_SuiteQLtable-aggregateitemlocation.htm), [Coefficient](https://coefficient.io/use-cases/netsuite-suiteanalytics-query-pending-invoices-csv).
- Lịch hẹn Odoo 19: [mã nguồn lịch](https://github.com/odoo/odoo/blob/19.0/addons/calendar/models/calendar_event.py), [phần CRM thêm vào](https://github.com/odoo/odoo/blob/19.0/addons/crm/models/calendar.py).
- [Hướng dẫn ZNS của Infobip](https://www.infobip.com/docs/zalo/compliance-guidelines), nguồn trung gian.
