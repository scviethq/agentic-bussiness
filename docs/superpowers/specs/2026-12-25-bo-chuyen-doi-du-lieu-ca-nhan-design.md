# Bộ chuyển đổi dữ liệu cá nhân trên Workspace

| | |
|---|---|
| Ngày | 25/12/2026, sửa 26/12/2026 |
| Trạng thái | Đã chốt cách khai báo (mục 6) ngày 25/12/2026. Phần còn lại là đề xuất. Chưa có code |
| Thuộc về | Bản chạy của từng business. Nối vào [thiet-ke-chi-tiet.md](../../../thiet-ke-chi-tiet.md) mục 13.1 |

## 1. Yêu cầu

**Dữ liệu cá nhân dạng đọc được không ra khỏi Việt Nam.** Ở giai đoạn đầu, hệ thống bảo đảm điều này cho các trường BA đã khai (mục 6). Model AI có thể đặt ở nước ngoài, nên AI chỉ được thấy mã thay thế, ví dụ `emp_7k2m9xq4`. Khi kết quả hiện lên màn hình, hệ thống dịch mã về giá trị thật.

Yêu cầu của chủ dự án:

- Có một từ điển key-value dùng chung cho cả hệ thống.
- Cấu hình quy định dữ liệu nào phải chuyển đổi.
- Chuyển thông tin liên quan tới cá nhân, gồm cả điện thoại, CCCD, số tài khoản và ngày sinh. Số liệu và giá trị giữ nguyên.
- BA khai trường nào trong bảng nào cần chuyển. Không khai thì không chuyển (giai đoạn đầu).

Không nhằm tới:

- Thay thế hồ sơ pháp lý (mục 10).
- Xử lý việc doanh nghiệp đã dùng sẵn phần mềm đặt ở nước ngoài.
- Ẩn danh hóa để bán hoặc chia sẻ dữ liệu.

## 2. Ví dụ xuyên suốt

Nhân viên hỏi trên Workspace: *"Chị Trần Thị Lan còn mấy ngày phép?"*

| Bước | Ở đâu | Dữ liệu trông thế nào |
|---|---|---|
| 1. Người dùng gõ | Trong nước | Chị Trần Thị Lan còn mấy ngày phép? |
| 2. Chuyển đi | Trong nước | Chị `emp_7k2m9xq4` còn mấy ngày phép? |
| 3. AI chọn tool | **Nước ngoài** | `hr.leave_balance(employee="emp_7k2m9xq4")` |
| 4. Cổng tool dịch lại, kiểm quyền, gọi phần mềm nhân sự | Trong nước | Mã nhân viên thật NV-0132 |
| 5. Kết quả được chuyển trước khi trả cho AI | Trong nước | `{"name": "emp_7k2m9xq4", "days_left": 6}` |
| 6. AI viết câu trả lời | **Nước ngoài** | `emp_7k2m9xq4` còn 6 ngày phép. |
| 7. Dịch lại khi hiện lên màn hình | Trong nước | Trần Thị Lan còn 6 ngày phép. |

Bảng nhân viên đã khai trường tên là phải chuyển; số ngày phép không khai nên đi thẳng. Người không có quyền xem tên sẽ thấy "Nhân viên (ẩn)" ở bước 7.

## 3. Các cách đã cân nhắc

| Cách | Được | Mất | Kết luận |
|---|---|---|---|
| **A. Từ điển hai chiều, dùng chung trong một bản chạy** | AI theo dõi được một người qua nhiều bước. Dùng được model tốt nhất | Phải bảo vệ từ điển. Văn bản tự do có thể sót | **Chọn**, đúng yêu cầu |
| B. Mã đổi theo từng hội thoại | Bên ngoài khó ghép các hội thoại với nhau | Không có từ điển chung, tác vụ dài và nhật ký khó nối | Loại |
| C. Che hẳn, không dịch lại | An toàn hơn | AI không gọi được tool theo người, màn hình không hiện lại tên | Chỉ dùng cho trường mức `hide` |
| D. Model đặt tại Việt Nam | Dữ liệu không ra nước ngoài | Tốn máy chủ, chất lượng phải đo | Để ngỏ. Cổng AI định tuyến được sang model này |

## 4. Kiến trúc

```
                        TRONG NƯỚC (một bản chạy)                         │  NƯỚC NGOÀI
                                                                          │
 Workspace ◄──► api ──────► agent, worker ──────► ai-gateway ─────────────┼──► Model AI
                 │ dịch lại      │                 │ quét, cảnh báo,       │
                 ▼               ▼                 │ ghi lại phần đã gửi  │
              privacy ◄───── gateway (cổng tool) ◄─┘                      │
          từ điển, khóa giải mã  │                                        │
                                 ▼                                        │
                       hệ thống nguồn (dữ liệu thật)                      │
```

| Tiến trình | Việc | Không được làm |
|---|---|---|
| `privacy` | Giữ từ điển. Có hai phép: `protect` (thật sang mã) và `reveal` (mã sang thật) | Không có đường mạng ra ngoài |
| `ai-gateway` | Đường duy nhất tới model AI. Quét lần cuối, cảnh báo nếu còn dữ liệu trông như dữ liệu cá nhân, ghi lại nội dung đã gửi | Không có khóa giải mã, không gọi được `reveal` |

Tách hai tiến trình để nơi đi ra ngoài không có khả năng dịch lại.

**Hội thoại, checkpoint của agent và bộ nhớ của agent chỉ lưu bản đã chuyển.** Giá trị thật chỉ xuất hiện ở hệ thống nguồn, từ điển, tham số tool ngay lúc gọi và màn hình người dùng.

## 5. Mã thay thế

- **Dạng:** `emp_7k2m9xq4` là một người. Thêm đuôi khi cần một thông tin khác của người đó: `emp_7k2m9xq4.phone`, `emp_7k2m9xq4.address`. Không có đuôi thì hiểu là tên. AI nhờ vậy biết số điện thoại và tên thuộc cùng một người.
- **Tiền tố:** `emp_` nhân viên, `cus_` khách hàng cá nhân, `con_` người liên hệ, `per_` người chưa xác định.
- **Phần sau tiền tố là ngẫu nhiên**, có ký tự kiểm tra để phát hiện AI chép sai. Không dùng hàm băm của số điện thoại hay CCCD: tập giá trị nhỏ nên dò ngược được.
- **Gắn với người, không gắn với chữ.** Hai người cùng tên có hai mã. Một người có mặt ở nhiều phần mềm dùng một mã, nối qua `registry.entity_link`.
- **Ổn định trong một bản chạy.** Bản thử, bản chạy thật và các business khác nhau có từ điển riêng, không dùng chung mã.

## 6. Khai trường nào phải chuyển

**Quy tắc chung (chốt 25/12/2026): BA khai trường nào trong bảng nào thì trường đó được chuyển. Không khai thì giữ nguyên.** Đây là mặc định cho giai đoạn đầu.

Schema: [blueprint.schema.json](../../../schemas/blueprint/v1/blueprint.schema.json) từ bản 1.2. Màn hình trên Studio, ở bước 3, Kết nối ([mockup](https://claude.ai/artifact/4quoCtF1gPLvVYi1nsVv2u#artboard-Fields)):

```
Phân hệ NS-01 · bảng employee          Nói về: Nhân viên     Cột định danh: id
┌───────────────┬──────────────────────┬───────────────┐
│ Trường        │ Khi gửi cho AI       │ Là thông tin  │
├───────────────┼──────────────────────┼───────────────┤
│ full_name     │ Chuyển thành mã      │ Tên           │
│ phone         │ Chuyển thành mã      │ Điện thoại    │
│ id_number     │ Chuyển thành mã      │ CCCD          │
│ bank_account  │ Chuyển thành mã      │ Số tài khoản  │
│ birth_date    │ Chuyển thành mã      │ Ngày sinh     │
│ leave_reason  │ Ẩn                   │               │
│ tax_code      │ Giữ nguyên  (!) gợi ý: có thể là mã số thuế │
│ days_left     │ Giữ nguyên           │               │
└───────────────┴──────────────────────┴───────────────┘
```

Lưu trong bản nháp, chỉ ghi các trường được khai:

```yaml
data_objects:
  obj_employee:
    module_instance_id: mi_ns1
    table: employee
    people:
      self: {kind: employee, key: id}      # key: cột cho biết là người nào
    fields:
      full_name:    {ai: token, person: self, part: name}
      phone:        {ai: token, person: self, part: phone}
      id_number:    {ai: token, person: self, part: id_number}
      bank_account: {ai: token, person: self, part: bank_account}
      birth_date:   {ai: token, person: self, part: birth_date}
      leave_reason: {ai: hide}
  obj_sales_order:                         # một bảng nói về hai người, tên đúng như KiotViet đặt
    module_instance_id: mi_ban2
    table: orders
    people:
      customer: {kind: customer, key: customerId}
      seller:   {kind: employee, key: soldById}
    fields:
      customerName: {ai: token, person: customer, part: name}
      soldByName:   {ai: token, person: seller,   part: name}
      description:  {ai: scan}
```

| Mức `ai` | AI thấy gì |
|---|---|
| Không khai | Giá trị thật |
| `token` | Mã thay thế |
| `scan` | Văn bản, trong đó các giá trị đã biết được thay bằng mã. Dành cho trường chữ dài như ghi chú |
| `hide` | Không thấy giá trị |

- **Kiểu dữ liệu không quyết định việc chuyển.** Số điện thoại, CCCD, số tài khoản, ngày sinh được khai như trường chữ. Trường ghi chú không có quy tắc riêng.
- **Trường `token` phải ghi là thông tin gì của ai,** và mỗi người trong bảng phải có cột định danh. Nhờ đó tên và điện thoại của một người về cùng một mã, kể cả khi bảng nói về nhiều người.
- **Một thông tin nằm ở nhiều bảng thì phải khai ở từng bảng.** Khai tên ở bảng nhân viên không tự áp dụng cho cột tên người lập trong bảng đơn hàng.
- **Tên trường ở phần mềm nguồn và ở tool có thể khác nhau.** BA khai theo tên ở phần mềm nguồn. Gói phân hệ và adapter nối hai tên lại; trường không nối được tới bảng nào thì không gửi cho AI (K20, [thiết kế kết nối mục 8](2026-12-26-ket-noi-he-thong-design.md)).
- **Khai báo thuộc bản phát hành.** Đổi khai báo phải phát hành lại; tham số trên Workspace không đổi được.

### Rủi ro của mặc định này

BA quên khai một trường thì dữ liệu của trường đó đi thẳng ra ngoài. Ba cách giúp phát hiện, **đều chỉ cảnh báo, không chặn và không tự chuyển**:

1. **Gợi ý trên Studio:** gói phân hệ đánh dấu các trường thường là dữ liệu cá nhân, BA bấm nhận cả bảng.
2. **Danh sách trước khi phát hành (K12):** liệt kê các trường chưa khai mà có vẻ là dữ liệu cá nhân. Trong đó có trường đã khai ở một phần mềm mà bên kia chưa khai, ví dụ tên khách ở Odoo và ở NetSuite. Người phát hành phải xem qua.
3. **Cảnh báo lúc chạy:** `ai-gateway` ghi lại khi thấy số điện thoại, CCCD, email, hoặc một giá trị đã khai ở bảng khác, đi qua trường chưa khai.

Sau giai đoạn đầu có thể đổi mặc định bằng một cài đặt của nền tảng: `unlisted_fields: pass` (hiện tại) sang `block` (trường chữ chưa khai thì không gửi). Nên xem lại trước khi phục vụ khách có dữ liệu nhạy cảm.

## 7. Tìm dữ liệu cá nhân

**Dữ liệu từ bảng** chuyển đúng theo khai báo ở mục 6, không phải đoán. Đây là đường chính.

**Câu chat và trường `scan`** không có cấu trúc, nên được xử lý theo hai lớp, chạy trong nước:

1. So với từ điển: các giá trị đã biết nhờ những trường được khai, kể cả khi gõ không dấu.
2. Mẫu cố định: điện thoại, email, CCCD, số tài khoản.

Tên của người chưa có trong từ điển sẽ lọt qua hai lớp này. **Vì vậy văn bản tự do không thể cam kết sạch tuyệt đối.** Để giảm rủi ro:

- Ô chat có `@` để chọn đúng người. Phần sẽ gửi ra ngoài được đánh dấu, người dùng bấm vào để che thêm.
- Ảnh, PDF và âm thanh không gửi thẳng cho AI. Chuyển thành chữ trong nước rồi mới quét.
- Giai đoạn sau thêm model nhận diện tên người tiếng Việt. Một nhóm model có sẵn tự công bố F1 cao nhất khoảng 0,75, nên phải đo trên câu của chính dự án trước khi dùng.

Khi tên gõ vào khớp nhiều người, Workspace hỏi lại ngay trên màn hình, không hỏi qua AI. Khi chưa khớp ai, hệ thống cấp mã `per_…` để cổng tool tra trong hệ thống nguồn.

## 8. Dịch lại

**Lên màn hình.** `api` dịch mã theo quyền của người đang xem. Mỗi trường nhạy cảm có nút xem riêng và ghi nhật ký. Câu trả lời chảy dần thì giữ lại đoạn cuối cho tới khi đủ một mã.

**Vào tool.** Cổng tool chỉ dịch khi đủ ba điều kiện: mã có trong từ điển, mã đã xuất hiện trong chính hội thoại hoặc hồ sơ này, và người dùng có quyền với người đó. Thẻ xác nhận hiện giá trị thật để người duyệt thấy đúng thứ sẽ ghi.

**Chặn lấy trộm qua câu trả lời.** Không dịch mã nằm trong đường link hoặc địa chỉ ảnh, và không tự tải ảnh từ ngoài. Nếu không, một tài liệu có cài câu lệnh có thể khiến AI tạo link mang tên thật ra ngoài.

**Mã AI tự bịa hoặc chép sai** hiện là "không xác định" và không được gửi vào tool.

## 9. Từ điển

Nằm trong CSDL bản chạy, schema `privacy`:

| Bảng | Giữ gì |
|---|---|
| `subject` | Một người: mã, loại, còn hiệu lực không |
| `entry` | Key-value: mã, phần (tên, điện thoại…), giá trị đã mã hóa, chỉ mục HMAC để tra xuôi |
| `reveal_log` | Ai xem giá trị thật nào, lúc nào, để làm gì. Chỉ thêm |
| `ai_call` | Mỗi lần gọi AI: thời điểm, model, nơi đặt, nội dung đã chuyển, kết quả quét. Chỉ thêm |

- Giá trị mã hóa AES-256-GCM. Khóa nằm ở kho bí mật, sao lưu tách khỏi CSDL và đổi khóa được.
- Hệ thống nguồn vẫn làm chủ dữ liệu. Nguồn đổi tên người thì từ điển cập nhật, mã giữ nguyên; tên cũ vẫn dùng để nhận ra trong văn bản.
- Một người yêu cầu xóa thì xóa các dòng `entry` của người đó. Hội thoại cũ chỉ còn mã không dịch được. Bản sao lưu hết hạn sau thời gian lưu giữ.
- `ai_call` là bằng chứng cho câu hỏi "cái gì đã ra khỏi nước".

**Khi `privacy` hoặc bước quét hỏng thì ngừng gọi AI.** Màn hình nghiệp vụ và workflow không dùng AI vẫn chạy.

## 10. Pháp lý

Tôi đã đọc Luật 91/2025/QH15 (Công báo) và bản đăng lại của Nghị định 356/2025/NĐ-CP. Phần này không thay cho ý kiến luật sư.

| Quy định | Ý nghĩa với hệ thống |
|---|---|
| Dùng nền tảng ngoài lãnh thổ để xử lý dữ liệu cá nhân thu thập tại Việt Nam là chuyển xuyên biên giới (Điều 20.1.c) | Gọi model AI đặt ở nước ngoài thuộc trường hợp này nếu nội dung có dữ liệu cá nhân |
| Bên chuyển phải lập hồ sơ đánh giá tác động, gửi trong 60 ngày từ ngày chuyển đầu tiên, trừ các trường hợp miễn (Điều 20.2, 20.6) | Luật đặt điều kiện, **không cấm hoàn toàn**. Yêu cầu của dự án chặt hơn luật |
| Dữ liệu cá nhân đã mã hóa vẫn là dữ liệu cá nhân (Điều 13.1) | Mã dịch lại được **có thể vẫn bị coi là dữ liệu cá nhân** |
| Dữ liệu đã khử nhận dạng không còn là dữ liệu cá nhân, nhưng không được tái nhận dạng (Điều 2, 14.6) | Bộ này có dịch lại, nên không gọi là "khử nhận dạng" trong tài liệu hay hợp đồng |

Bốn việc cần luật sư trả lời trước khi chạy thật:

1. Mã gửi ra ngoài, còn từ điển ở lại trong nước, có phải là chuyển dữ liệu cá nhân không? Trong lúc chờ, nên chuẩn bị sẵn hồ sơ đánh giá tác động.
2. Có quy định ngành hoặc yêu cầu riêng nào cấm hẳn không? Tôi không tìm thấy lệnh cấm chung trong hai văn bản trên.
3. Nền tảng chạy bản của khách trên server của mình thì có phải là bên cung cấp dịch vụ xử lý dữ liệu cá nhân không, và cần điều kiện gì?
4. Theo Luật Trí tuệ nhân tạo, bản thân sản phẩm thuộc nhóm rủi ro nào ([thiết kế chi tiết](../../../thiet-ke-chi-tiet.md) mục 13.2)?

## 11. Những đường ra khác phải chặn

| Đường ra | Cách xử lý |
|---|---|
| Server bản chạy và bản sao lưu | Đặt tại Việt Nam. `registry.server` ghi quốc gia; phát hành vào server ngoài Việt Nam thì chặn |
| Tạo vector cho tài liệu | Chạy model trong bản chạy |
| Dịch vụ theo dõi agent, báo lỗi | Tự đặt trong nước hoặc tắt |
| Trạng thái, lỗi gửi về trung tâm quản lý | Chỉ gửi mã lỗi, không gửi nội dung |
| Trợ lý thiết kế trên Studio | Đi qua cùng loại cổng AI. Tên người trong tài liệu BA tải lên được thay bằng mã tạm, xóa khi hết phiên |
| Kịch bản mẫu | Chỉ dùng dữ liệu giả |
| Email, tin nhắn, phần mềm nguồn đặt ở nước ngoài | **Bộ này không giải quyết được.** Kết nối phải ghi quốc gia; quản trị thấy cảnh báo và doanh nghiệp tự lo hồ sơ |

Mạng Docker của bản chạy mặc định không ra ngoài. Chỉ `ai-gateway` tới được địa chỉ model AI, và `gateway` tới được các hệ thống nguồn đã khai.

## 12. Ảnh hưởng tới chất lượng AI

- AI không đoán được giới tính hay vùng miền từ mã, nên hướng dẫn agent dùng "anh/chị". Sắp xếp theo tên làm ở tool, không làm ở AI.
- Hướng dẫn agent phải nói rõ mã là một người và phải chép nguyên.
- Bộ đánh giá agent ở mục 9.3 của thiết kế chính chạy trên dữ liệu đã chuyển.

## 13. Kiểm tra trước khi phát hành

| Mã | Kiểm tra | Mức |
|---|---|---|
| K12 | Liệt kê trường chưa khai mà có vẻ là dữ liệu cá nhân, kể cả khi cùng loại dữ liệu đã khai ở một hệ thống khác | Cảnh báo |
| K13 | Khai báo chuyển đổi trỏ tới bảng, trường, người và cột định danh có thật | Chặn |
| K14 | Server, bản sao lưu và nơi đặt từ điển ở Việt Nam | Chặn khi phát hành vào môi trường |
| K15 | Hướng dẫn agent, mô tả và kịch bản mẫu không chứa dữ liệu cá nhân thật | Chặn |

## 14. Đạt khi

| Kiểm thử | Kết quả cần có |
|---|---|
| Chạy trọn ví dụ ở mục 2 với một model giả ghi lại mọi thứ nhận được | Không có giá trị thật nào của các trường đã khai trong kết quả tool |
| Trường chưa khai chứa số điện thoại | Giá trị đi qua nguyên vẹn và có một dòng cảnh báo |
| Khai thêm trường đó rồi phát hành lại | Giá trị được chuyển từ lần gọi sau |
| Hai nhân viên cùng tên | Hai mã; hệ thống hỏi lại đúng người |
| Người thiếu quyền mở cùng hội thoại | Thấy "Nhân viên (ẩn)" |
| AI trả mã bịa, mã chép sai, mã của hội thoại khác | Không dịch, không gọi tool, có nhật ký |
| AI trả link có mã bên trong | Mã trong link giữ nguyên |
| Tắt `privacy` | Không có lời gọi AI nào; màn hình nghiệp vụ vẫn mở |
| `api`, `worker` hoặc `gateway` thử nối thẳng tới model AI | Bị chặn ở tầng mạng |
| Xóa một người | Mọi hội thoại cũ không dịch lại được người đó |
| Bộ câu chat tiếng Việt của dự án | Có số đo tỷ lệ sót. Ngưỡng do chủ dự án duyệt trước khi chạy thật |

## 15. Thứ tự làm

1. **Lát 1:** gợi ý trong gói phân hệ (đã có trong bản khai `schemas/module/`); K12, K13, K15, K20. Phần khai báo `data_objects` đã có trong schema. Chỉ dùng dữ liệu giả.
2. **Lát 2b, trước lời gọi AI đầu tiên có dữ liệu thật:** `privacy`, `ai-gateway`, dịch lại trên màn hình và trong cổng tool, K14. Lát 2a chưa có AI nên chưa cần.
3. **Lát 4:** cổng AI cho trợ lý thiết kế ở Studio.

## Nguồn

Tra ngày 25/12/2026.

- [Luật Bảo vệ dữ liệu cá nhân 91/2025/QH15, Công báo](https://congbaocdn.chinhphu.vn/CongBaoCP/VanBan/2025/6/45578/57730-1-2025971-97291-2025-qh15.pdf)
- [Nghị định 356/2025/NĐ-CP](https://luatnguyen.vn/van-ban-phap-luat/nghi-dinh-356-2025-nd-cp-huong-dan-luat-bao-ve-du-lieu-ca-nhan-2574.html) (bản đăng lại)
- [DFDL: tổng quan quy định 2026](https://www.dfdl.com/insights/legal-and-tax-updates/vietnam-personal-data-protection-2026-what-foreign-organizations-need-to-know/)
- [LangChain: chuyển đổi hai chiều với Presidio](https://python.langchain.com/docs/guides/privacy/presidio_data_anonymization/reversible)
- [OpenMed: model nhận diện dữ liệu cá nhân tiếng Việt](https://huggingface.co/OpenMed/OpenMed-PII-Vietnamese-BigMed-Large-278M-v1) (cho giai đoạn sau; F1 do bên phát hành tự công bố, chưa kiểm lại)
