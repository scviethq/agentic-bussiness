# Workspace theo vai trò: views, methods và nhật ký agent

| | |
|---|---|
| Ngày | 26/12/2026 |
| Trạng thái | Đã duyệt hướng làm ngày 26/12/2026 (mục 13). Schema 1.3 đã có phần này, chưa có code |
| Mockup | [Canvas](https://claude.ai/artifact/4quoCtF1gPLvVYi1nsVv2u): "4d. Màn hình theo vai trò" và bốn màn hình Workspace |
| Ví dụ dữ liệu | [minh-phat.json](../../../schemas/blueprint/v1/examples/minh-phat.json), phần `views` và `roles.*.menu` |

## 1. Yêu cầu

- Mỗi vai trò có menu nghiệp vụ riêng: kế toán xem báo cáo và so khớp; sale xem lịch thăm, KPI, lên đơn nhanh, tra tồn; kế hoạch sản xuất xếp lịch trên Gantt.
- Phần chung cho mọi vai trò: chat với AI, trang chủ dạng dashboard, và nhật ký cho thấy agent đã làm gì, lấy số từ hệ thống nào.
- Hai khái niệm mới, `views` và `methods`, **chỉ nói về cách giao tiếp với người dùng**. Luồng và tool bên dưới không đổi.

**Coi là thất bại nếu:** một nút trên màn hình làm được việc mà quyền không cho; hoặc thêm một ngành phải viết lại Workspace.

## 2. Hai khái niệm

| | Trả lời câu hỏi | Ví dụ |
|---|---|---|
| **View** | Người dùng *nhìn thấy* gì, dạng nào, số lấy từ tool đọc nào | Lịch sản xuất: một Gantt và một biểu đồ cột |
| **Method** | Người dùng *làm* được gì trên view đó, bấm vào đâu, gọi tới đâu | Kéo một lệnh sang máy khác, gọi `manufacturing.reschedule_job` |

```
Vai trò ──menu──► View ──khối──► tool đọc ─┐
                   │                        ├─► cổng tool ─► phần mềm nguồn
                   └──method──► tool ghi ───┤     (quyền, quy tắc cứng,
                            └─► luồng ──────┘      chống trùng, nhật ký)
```

Mọi mũi tên đều đi qua cổng tool đã có. View và method chỉ nằm ở phía trước nó.

## 3. Các cách đã cân nhắc

| Cách | Được | Mất | Kết luận |
|---|---|---|---|
| **A. Danh sách loại khối cố định, BA ghép và chọn cho từng vai trò** | Khai bằng dữ liệu, kiểm được, thêm ngành không sửa lõi | Không vẽ được mọi thứ | **Chọn** |
| B. Công cụ kéo thả màn hình tự do | Tùy biến tối đa | Thành một sản phẩm riêng, khó kiểm, khó nâng cấp. [Thiết kế chi tiết](../../../thiet-ke-chi-tiet.md) mục 1.2 đã loại | Loại |
| C. Viết tay màn hình cho từng vai trò | Đẹp nhất | Mỗi khách một bộ code | Chỉ dùng cho khối `custom` |

## 4. Cấu trúc dữ liệu

```yaml
views:
  view_schedule:
    label: Lịch sản xuất
    module_instance_id: mi_sx1
    filters:
      week: {label: Tuần, type: date_range, default: this_week}
    blocks:
      plan:
        kind: gantt
        source: {tool: manufacturing.list_jobs, with: {period: $filters.week}}
        show: {row: machine_name, title: job_code, start: planned_start, end: planned_end, due: due_date}
      load:
        kind: chart
        source: {tool: manufacturing.machine_load, with: {period: $filters.week}}
        show: {shape: column, x: day, series: {hours: {label: Giờ đã xếp}}, limit_line: capacity_hours}
    methods:
      move:
        label: Dời lệnh
        on: {block: plan, event: drag}
        run: {tool: manufacturing.reschedule_job}
        with: {job_id: $row.id, machine_id: $event.row, planned_start: $event.start}
        confirm: Dời lệnh này sang máy và giờ mới?

roles:
  role_planner:
    menu:
      view_schedule: {group: Sản xuất, order: 0}
      view_stock_lookup: {group: Kho, order: 2}
    home:
      load: {view_id: view_schedule, block: load, order: 0, size: half}
```

- **View thuộc phân hệ, menu thuộc vai trò.** Màn hình "Tra tồn kho" khai một lần, ba vai trò cùng dùng. Vai trò nào không cần một nút thì ghi vào `hide_methods`.
- **`home` lấy lại khối của view.** Thẻ trên trang chủ và khối trong màn hình luôn cùng một số.
- **Không có biểu thức.** Chỉ có đường dẫn: `$filters`, `$row`, `$left`, `$right`, `$event`. Phép tính nằm trong tool.

### Loại khối

| Khối | Dùng cho | Ví dụ |
|---|---|---|
| `metric` | Một con số, có chỉ tiêu | KPI doanh số, tổng nợ quá hạn |
| `table` | Bảng, nhóm, cộng tổng; `search_first` cho tra nhanh | Công nợ, tra tồn kho |
| `chart` | Cột, cột chồng, thanh, đường; có vạch giới hạn | Doanh thu theo tháng, tải máy |
| `compare` | Đặt hai nguồn cạnh nhau, đánh dấu dòng lệch | Sao kê và phiếu thu |
| `calendar` | Lịch tuần, tháng | Lịch thăm đại lý |
| `gantt` | Việc theo thời gian và theo máy, người | Lịch sản xuất |
| `board` | Cột dọc theo trạng thái | Bảng lệnh sản xuất |
| `form` | Nhập nhanh. Ô nhập sinh từ tham số của tool | Lên đơn nhanh |
| `record` | Một hồ sơ | Chi tiết đơn |
| `custom` | Khối viết bằng code trong gói phân hệ | Khi chín loại trên không đủ |

### Method gọi tới đâu

| Đích | Việc xảy ra |
|---|---|
| `tool` | Gọi một tool qua cổng. Không gắn được tool chỉ dành cho luồng, và tool ghi đã phải qua quy tắc duyệt trong một luồng (K26) |
| `workflow_id` | Bắt đầu một luồng. "Gửi đơn" ở Lên đơn nhanh dùng cách này, nên chiết khấu cao vẫn phải chờ duyệt |
| `ask_agent` | Mở chat, mang theo ngữ cảnh đang xem |
| `open_view_id` | Sang màn hình khác, ví dụ từ lịch thăm sang lên đơn |
| `export` | Tải bảng tính từ một khối |

## 5. Vì sao không tạo thêm lỗ hổng quyền

1. **Trình duyệt không gửi tên tool.** Nó chỉ gửi "khối `plan` của `view_schedule`, tuần 52". Máy chủ tra bản đã phát hành để biết phải gọi tool nào.
2. **Cổng tool kiểm lại quyền ở mọi lời gọi.** Giấu nút chỉ để màn hình gọn.
3. **Nút hiện ra khi đủ ba điều kiện:** view có khai, vai trò không giấu, và quyền cho phép.
4. **Người bấm nút là người xác nhận.** Còn khi agent điền sẵn biểu mẫu, người dùng thấy dữ liệu thật sẽ gửi rồi mới bấm, đúng N6.
5. **Quy tắc vẫn chạy đủ.** Quy tắc cứng chạy ở cổng tool nên nút nào cũng gặp. Quy tắc động chỉ được hỏi trong luồng, nên nút nào cần nó thì phải bắt đầu luồng; K26 chặn nếu BA gắn nhầm.
6. **Dữ liệu cá nhân:** người xem thấy tên thật theo quyền của họ. Khi bấm "Hỏi AI", dữ liệu đi qua bộ chuyển đổi như mọi lời gọi khác.

API của Workspace chỉ cần bốn đường:

```
GET  /api/me/menu
POST /api/views/{view}/blocks/{block}/data        {filters}        → {rows, as_of, source, trace_id}
POST /api/views/{view}/methods/{method}           {row, event, idempotency_key} → {result | needs_confirm | needs_approval, trace_id}
GET  /api/traces/{trace_id}
```

- `needs_confirm`: màn hình hỏi lại, người dùng đồng ý thì gửi lần hai cùng khóa.
- `needs_approval`: quy tắc cứng đòi người khác duyệt. Trả kèm mã hồ sơ duyệt và người đang giữ; nút đổi thành "Chờ duyệt". Duyệt xong hệ thống tự chạy tiếp, người bấm không phải gửi lại ([thiết kế chi tiết](../../../thiet-ke-chi-tiet.md) mục 6).

**Cùng một màn hình, hai cách mở.** Mở từ menu thì nút gửi chạy thao tác của màn hình. Mở từ "Việc của tôi", tức là một bước của luồng đang chờ, thì nút gửi chỉ trả dữ liệu về luồng đó. Các ô trên biểu mẫu phải đủ cho `output` của bước (K03).

## 6. Phần chung cho mọi vai trò

Luôn có, BA không phải khai: **Trang chủ, Hộp duyệt, Việc của tôi, Chat với AI, Nhật ký agent.** Riêng thẻ trên trang chủ thì khai ở `home`.

**Chat** gắn với màn hình đang mở. Câu trả lời mang tên "Trợ lý AI", nội dung AI điền sẵn có nhãn "AI soạn". Mỗi câu trả lời có số liệu đều kèm nguồn và giờ lấy số.

## 7. Nhật ký agent

Người dùng hỏi "số này ở đâu ra?" thì phải trả lời được ngay. Mỗi lượt làm việc có một `trace_id` đi suốt từ câu hỏi tới tool, quy tắc, duyệt và lệnh ghi.

Ví dụ câu hỏi "Đại lý nào quá hạn nhiều nhất?":

| # | Bước | Hệ thống | Kết quả |
|---|---|---|---|
| 1 | Nhận câu hỏi, thay tên riêng bằng mã | Bản chạy | 1 tên được thay |
| 2 | Agent chọn "xem công nợ" | AI | |
| 3 | Lấy danh sách công nợ | KT-01 | 42 dòng, số liệu lúc 08:05 |
| 4 | Đổi tên khách sang mã trước khi gửi AI | Bản chạy | 42 tên |
| 5 | Agent viết câu trả lời | AI | |
| 6 | Dịch mã về tên thật cho người xem | Bản chạy | |

```
runtime.trace       id, started_at, actor_user_id, channel(chat|view|workflow|schedule), subject_ref
runtime.trace_step  trace_id, no, parent_no, kind, title_key, module_instance_id, tool, status,
                    rows, as_of, started_at, duration_ms, cost_vnd, tool_call_id, ai_call_id, rule_id, release_version
```

- `kind`: `ask`, `convert`, `agent`, `tool_read`, `tool_write`, `rule`, `human`, `approval`, `event`, `error`.
- **Ghi việc đã làm, không ghi "suy nghĩ" của model.** Suy nghĩ của model không phải bằng chứng.
- Nhật ký lưu mã thay thế, dịch lúc xem, theo quyền của người xem.
- Ai xem được: người dùng xem lượt của mình; trưởng đơn vị xem hồ sơ thuộc đơn vị mình; quản trị thấy bước và thời gian, không thấy nội dung.
- Ba mức hiện: một dòng dưới câu trả lời ("Đã dùng KT-01, 2 giây"), bấm để mở các bước, và trang đầy đủ.
- Cùng một thành phần dùng ở chat, ở chi tiết hồ sơ và ở nút "Vì sao?" cạnh kết quả của quy tắc.

Tên bước bám theo quy ước của OpenTelemetry cho agent khi xuất ra công cụ theo dõi. Quy ước này còn ở trạng thái "Development", nên bảng của mình không phụ thuộc vào nó.

## 8. Ba bộ màn hình đầu

Lát 2a làm bộ nhân viên kinh doanh ở dạng chỉ xem. Lên đơn, thêm và dời lịch, chat làm ở lát 2b.

| Vai trò | Màn hình | Cần nguồn cho được |
|---|---|---|
| Kế toán trưởng | Báo cáo tài chính, So khớp tiền về, Công nợ đại lý | Sổ cái, sao kê, phiếu thu, công nợ. **MISA chưa chắc đọc được**, có đường nạp Excel |
| Nhân viên kinh doanh | Lịch thăm đại lý, Lên đơn nhanh, Tra tồn kho, KPI của tôi | Khách, lịch thăm, đơn, tồn, chỉ tiêu từ Odoo, NetSuite hoặc Excel, xem [bảng ở mục 5b](2026-12-26-ket-noi-he-thong-design.md) |
| Kế hoạch sản xuất | Lịch sản xuất, Bảng lệnh sản xuất, Tra tồn kho | Lệnh, máy, công suất. Thường là phần mềm tự viết hoặc Excel |

### Xếp lịch sản xuất (APS)

Chia hai phần, vì khối lượng rất khác nhau:

1. **Xem và kéo tay trên Gantt**, có cảnh báo trễ hạn và quá tải. Làm cùng đợt Workspace.
2. **Bộ xếp lịch tự động.** Là một tool dùng bộ giải tối ưu (đề xuất OR-Tools CP-SAT, giấy phép Apache 2.0). **AI không tự xếp lịch;** AI gọi bộ giải và giải thích vì sao lệnh nào bị trễ. Kết quả là đề xuất, người kế hoạch duyệt rồi mới ghi. Làm ở lát riêng, sau khi có dữ liệu thật về máy và công đoạn.

## 9. Công nghệ

| Việc | Chọn | Giấy phép | Ghi chú |
|---|---|---|---|
| Bảng, so khớp | TanStack Table | MIT | Đã chọn từ trước |
| Biểu đồ | Apache ECharts | Apache 2.0 | |
| Lịch | FullCalendar bản chuẩn | MIT | Phần lịch theo tài nguyên là bản trả phí, không dùng |
| Gantt | SVAR React Gantt bản mở | MIT | Kéo thả có ở bản mở; tự xếp lịch và quản lý tài nguyên thuộc bản PRO |
| Cột dọc kéo thả | dnd-kit | MIT | |
| Biểu mẫu | RJSF | Đã chọn từ trước | Sinh từ tham số của tool |

Mỗi loại khối là một component trong thư viện chung, nhận cùng dạng dữ liệu `{rows, as_of, source}`. Đổi thư viện vẽ không phải sửa bản thiết kế. Gantt nên thử một ngày với 300 lệnh trước khi chốt, vì hàng theo máy với nhiều lệnh trên một hàng là chỗ bản mở dễ thiếu.

## 10. BA khai trên Studio

Màn hình "4d. Màn hình theo vai trò":

1. Chọn vai trò bên trái.
2. Studio gợi ý màn hình từ mẫu trong gói phân hệ, theo quyền vai trò đã có.
3. Bật, tắt, đổi nhóm và thứ tự trên menu.
4. Với từng màn hình, chọn thao tác nào được hiện.
5. Xem trước menu và màn hình bằng dữ liệu giả.

BA không phải vẽ khối từ đầu. Phần lớn công việc là chọn và bỏ bớt.

## 11. Kiểm tra

| Mã | Kiểm tra | Mức |
|---|---|---|
| K18 | Khối lấy số từ tool đọc; mọi trường dùng để hiện đều có trong kết quả tool; thẻ trang chủ và biểu mẫu trỏ tới khối, thao tác có thật | Chặn |
| K19 | Vai trò thấy màn hình thì đọc được mọi nguồn của nó; nút không gắn vào tool chỉ dành cho luồng | Chặn |
| K19b | Vai trò có nút mà không có quyền gọi tool đó | Cảnh báo, nút sẽ ẩn |
| K26 | Nút gọi thẳng tool ghi mà trong luồng tool đó phải qua quy tắc động | Chặn, trừ khi ghi `direct_reason` |

`schemas/check.py` đã chạy thử các mã này trên hai ví dụ và các ca sai.

## 12. Đạt khi

| Kiểm thử | Kết quả cần có |
|---|---|
| Ba vai trò đăng nhập cùng bản chạy | Ba menu khác nhau, cùng phần chung |
| Thêm một màn hình cho vai trò rồi phát hành | Hiện ra mà không sửa code |
| Gọi thẳng API với một method không có trong menu | Cổng tool chặn theo quyền, có dòng nhật ký |
| Kéo lệnh sản xuất vào giờ máy bận | Tool trả lý do, thanh trở về chỗ cũ |
| Bấm đúp nút tạo đơn | Một đơn |
| Nhân viên gửi đơn chiết khấu 40% | Không có đơn nào trong Odoo cho tới khi Giám đốc duyệt |
| Sale admin kiểm đơn mở từ Việc của tôi rồi bấm gửi | Một đơn, do luồng tạo |
| Hỏi AI một con số | Bấm vào thấy tool, hệ thống, giờ lấy số |
| Người thiếu quyền mở nhật ký của lượt đó | Không thấy tên thật |

## 13. Đã chốt ngày 26/12/2026

1. Nền tảng không tự giữ lịch thăm và chỉ tiêu KPI. Chúng nằm ở Odoo, phần mềm khác hoặc Excel, nền tảng chỉ nối vào.
2. Làm bộ màn hình **nhân viên kinh doanh** trước.
3. Khách đầu tiên dùng Odoo và NetSuite.

Trạng thái "đã thăm" là trường tùy chọn: công ty nào có thì khai, không có thì lịch hiện "đã qua giờ".
