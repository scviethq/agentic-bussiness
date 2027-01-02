# Nền tảng doanh nghiệp agentic: thiết kế chi tiết

| | |
|---|---|
| Ngày | 21/12/2026, sửa 29/12/2026 |
| Trạng thái | Đã chốt mô hình mỗi business một bản chạy. Lát 0 đã chạy trên server. Lát 1b, sửa bản thiết kế, phát hành nhiều lần và chạy thử một đơn từ Studio, đã xong trên Docker trong máy, chưa lên server: [cách dùng](docs/van-hanh/lat-1b.md) |
| Thiết kế lát 0 | [docs/superpowers/specs/2026-12-21-quan-ly-business-design.md](docs/superpowers/specs/2026-12-21-quan-ly-business-design.md) |
| Dữ liệu cá nhân | [docs/superpowers/specs/2026-12-25-bo-chuyen-doi-du-lieu-ca-nhan-design.md](docs/superpowers/specs/2026-12-25-bo-chuyen-doi-du-lieu-ca-nhan-design.md) |
| Kết nối phần mềm | [docs/superpowers/specs/2026-12-26-ket-noi-he-thong-design.md](docs/superpowers/specs/2026-12-26-ket-noi-he-thong-design.md) |
| Màn hình theo vai trò | [docs/superpowers/specs/2026-12-26-views-methods-workspace-design.md](docs/superpowers/specs/2026-12-26-views-methods-workspace-design.md) |
| Đánh giá độc lập | [lần 1](docs/reviews/2026-12-26-danh-gia-doc-lap.md), [lần 2](docs/reviews/2026-12-26-danh-gia-doc-lap-lan-2.md), [cách xử lý từng phát hiện](docs/reviews/2026-12-26-xu-ly-danh-gia.md) |
| Bản có sơ đồ | [thiet-ke-tong-quan.html](thiet-ke-tong-quan.html), [sơ đồ dữ liệu Studio](so-do-du-lieu-studio.html), [ví dụ dữ liệu từng bước](vi-du-du-lieu-business.html) |
| Đọc trước | Tinh thần dự án và mục 1 đến 4. Các mục sau đọc khi làm phần tương ứng |

## Tinh thần dự án

**Đích đến là một mô hình phần mềm để triển khai agentic AI cho doanh nghiệp, linh động và khả mở.** Cùng một nền tảng dùng được cho nhiều ngành và nhiều cách tổ chức. Phần khác nhau giữa các doanh nghiệp nằm ở config, không nằm ở code lõi.

Phần mềm chia thành hai khu vực:

| Khu vực | Ai dùng | Để làm gì |
|---|---|---|
| **Studio** | BA | Thiết kế doanh nghiệp: tổ chức, phân hệ, kết nối, vai trò, quy tắc, luồng, màn hình, agent. Kết quả là một bản thiết kế được phát hành |
| **Workspace** | Từng vai trò trong doanh nghiệp | Thao tác nghiệp vụ kinh doanh hằng ngày, cùng agent, theo đúng bản thiết kế đã phát hành |

Ba tư tưởng xuyên suốt:

1. **Luôn hướng schema.** Mỗi phần của bản thiết kế có schema trước, rồi mới có màn hình và code. Studio, agent và bộ máy chạy cùng dựa vào một schema, đặt tại [schemas/blueprint/](schemas/blueprint/README.md).
2. **Config rõ ràng.** Mọi quyết định thiết kế đều được khai tường minh, đọc được, kiểm tra được và có phiên bản. Không giấu quyết định trong code, trong câu nhắc cho AI hay trong canvas.
3. **Tuân thủ mô hình agentic AI.** Agent hiểu ý người dùng, chọn tool và đề xuất. Agent chỉ hành động qua tool đã khai, trong quyền được cấp; workflow giữ trình tự, quy tắc ra quyết định, và con người xác nhận thao tác ghi do agent soạn.

Khi phân vân giữa các phương án, đối chiếu với phần này trước. Phương án nào buộc sửa lõi cho riêng một doanh nghiệp, hoặc tạo ra config không có schema, thì loại.

## 1. Bài toán

### 1.1. Yêu cầu

1. **Khu vực thiết kế cho BA (Studio).** Đăng ký mô hình kinh doanh mới: chọn loại hình, chọn phân hệ (sản xuất, buôn bán, kho bãi, tài sản...), gom phân hệ thành hệ thống chung, chọn vai trò tham gia. Sau đó mô hình hóa thành các khối kéo thả được, nơi BA quy định workflow và quy tắc cho trung tâm, cho từng phân hệ và cho phần nối giữa hai bên, có AI giúp dựng cấu trúc.
2. **Khu vực làm việc theo vai trò (Workspace).** Nơi từng vai trò của doanh nghiệp thao tác nghiệp vụ kinh doanh theo phân quyền, có màn hình nghiệp vụ đặc thù và màn hình trao đổi với AI.
3. **Cơ sở dữ liệu trung tâm.** Chia thành tri thức doanh nghiệp, quy tắc và workflow, theo hướng khả mở.
4. Ưu tiên LangGraph cho phần agent.

### 1.2. Ngoài phạm vi

- Không xây ERP. Đơn hàng, tồn kho, sổ kế toán nằm ở hệ thống nguồn (giả định G1).
- Không cho vẽ đồ thị LangGraph trên canvas.
- Không cho AI phát hành bản thiết kế hoặc tự ghi vào hệ thống nguồn.
- Không làm công cụ dựng màn hình tùy ý. BA ghép từ một danh sách loại khối cố định (mục 11).

### 1.3. Coi là thất bại nếu

- Thêm một ngành phải sửa lõi.
- Đổi một quy tắc làm hỏng hồ sơ đang chạy.
- Không trả lời được "vì sao hồ sơ này được duyệt, theo quy tắc nào, bản nào".

### 1.4. Giả định cần xác nhận

| Mã | Giả định | Nếu sai |
|---|---|---|
| G1 | Giao dịch nằm ở phần mềm nguồn của từng component system. Doanh nghiệp chưa có phần mềm thì dựng ERP mã nguồn mở cho component system đó. Dữ liệu chưa có phần mềm giữ, như chỉ tiêu KPI, thì lấy từ bảng tính của khách. Nền tảng không tự giữ bản gốc | Phải thiết kế CSDL giao dịch, sổ cái, đối chiếu. Khối lượng tăng nhiều lần |
| G2 | **Đã chốt 25/12/2026:** hiện tại chỉ BA của đội triển khai dùng Studio. Quyền vẫn cấp theo từng business để sau này mở cho khách mà không đổi cấu trúc | Khách tự phục vụ thì cần ít khối hơn và mẫu ngành đầy đủ hơn |
| G3 | Ngành đầu tiên là sản xuất có bảo hành | Đổi bộ phân hệ và luồng mẫu ở lát 1, lõi giữ nguyên |
| G4 | **Đã chốt 22/12/2026:** mỗi business một bản chạy riêng (ứng dụng, PostgreSQL, Temporal), đặt trên server của nền tảng qua Coolify hoặc trên server của khách qua trình cài đặt | |

## 2. Nguyên tắc

| Mã | Nguyên tắc | Lý do |
|---|---|---|
| N1 | Cách vận hành doanh nghiệp là dữ liệu có phiên bản | Đổi quy định không cần triển khai lại code |
| N2 | Bản đã phát hành không bao giờ sửa | Truy vết và lùi bản được |
| N3 | Agent hiểu ý; workflow giữ trình tự; quy tắc ra quyết định | Mỗi phần kiểm thử được theo cách của nó |
| N4 | Mọi lời gọi tới hệ thống nguồn đi qua một cổng tool | Một chỗ kiểm quyền, chống ghi trùng, ghi nhật ký |
| N5 | Danh tính do server xác định, LLM không tự điền | Chống mạo danh qua câu lệnh |
| N6 | Thao tác ghi do AI soạn phải có người xác nhận | Con người chịu trách nhiệm cuối |
| N7 | Quyền luôn áp dụng ngay, không theo phiên bản cũ | Thu quyền là có hiệu lực tức thì |
| N8 | Phân hệ không biết mình ở component system nào | Đổi cách gom hay đổi phần mềm không phải sửa luồng |
| N9 | Schema có trước. Config không khớp schema thì không phát hành được | Người, agent và bộ máy chạy hiểu config theo cùng một nghĩa |
| N10 | Workspace chạy theo bản đã phát hành cộng với một bản cấu hình. Cấu trúc chỉ đổi qua phát hành; giá trị tham số đổi được trên Workspace bởi người có quyền đặt luật, trong khoảng BA cho phép (mục 5.5) | BA sửa bản nháp mà không ảnh hưởng người đang làm việc; doanh nghiệp đổi con số mà không phải chờ BA |
| N11 | Dữ liệu cá nhân dạng đọc được không ra khỏi Việt Nam. AI chỉ thấy mã thay thế ở các trường BA đã khai (mục 13.1) | Tuân thủ quy định về dữ liệu cá nhân mà vẫn dùng được model AI đặt ở nước ngoài |

## 3. Khái niệm

| Khái niệm | Nghĩa |
|---|---|
| **Doanh nghiệp (business)** | Một khách hàng. Dữ liệu tách hoàn toàn với khách khác vì nằm ở bản chạy riêng |
| **Bản chạy** | Một gói Docker Compose đang chạy cho một môi trường của một business: ứng dụng, CSDL, Temporal riêng, có tên miền con riêng |
| **Driver triển khai** | Cách đưa gói lên một nơi chạy: `LocalComposeDriver`, `CoolifyDriver`, `SiteDriver` cho server của khách |
| **Phân hệ (module)** | Một năng lực nghiệp vụ: bán hàng, kho, sản xuất, bảo hành, kế toán, nhân sự, tài sản. Phần code của nó là **gói phân hệ** |
| **Bản phân hệ** | Một phân hệ cụ thể của doanh nghiệp, có mã riêng, ví dụ BAN-01 và BAN-02 (`module_instances`) |
| **Component system** | Khối các bản phân hệ do cùng một phần mềm quản lý, chung kết nối (`systems`) |
| **Phần mềm nguồn, hệ thống nguồn** | Phần mềm thật đứng sau một component system: Odoo, NetSuite, Excel |
| **Luồng (workflow)** | Trình tự làm việc của một nghiệp vụ. Hai từ dùng thay nhau |
| **Trung tâm (của một business)** | Phần trong bản chạy giữ quy tắc, luồng đi qua nhiều component system, tri thức, danh tính |
| **Trung tâm quản lý** | Một bản duy nhất của nền tảng: Studio, danh sách business, bản thiết kế, cấp phát bản chạy |
| **Bản thiết kế (blueprint)** | Toàn bộ mô tả một doanh nghiệp, có phiên bản |
| **Môi trường** | Thử hoặc chạy thật. Mỗi môi trường là một bản chạy riêng, giữ kết nối, bí mật, người dùng và con trỏ tới bản đang dùng |
| **Tham số** | Một giá trị đơn giản mà BA cho phép doanh nghiệp tự chỉnh, có kiểu, mặc định và khoảng cho phép |
| **Bản cấu hình** | Bộ giá trị của mọi tham số tại một thời điểm, có phiên bản, nằm trong bản chạy |
| **Quyền đặt luật** | Quyền đặc biệt, cho phép tạo và áp dụng bản cấu hình mới |
| **Mã thay thế** | Chuỗi như `emp_7k2m9xq4` đứng thay cho một người khi gửi dữ liệu cho AI |
| **Từ điển dữ liệu cá nhân** | Bảng nối mã thay thế với giá trị thật, dùng chung trong một bản chạy, không rời bản chạy |
| **Mẫu ngành** | Bản thiết kế dựng sẵn mà doanh nghiệp kế thừa |
| **Tool** | Một hàm có tham số và kết quả rõ ràng, tên dạng `loai_phan_he.hanh_dong`, ví dụ `inventory.reserve` |
| **Skill** | Hướng dẫn cho agent về một nghiệp vụ, chỉ nạp khi cần |
| **View** | Một màn hình nghiệp vụ, ghép từ các khối lấy số bằng tool đọc |
| **Method** | Một thao tác người dùng làm được trên view, gọi tới tool, luồng hoặc chat |
| **Adapter** | Phần nối tới một phần mềm nguồn, kèm bản khai năng lực: đọc, ghi được gì và đã thử tới đâu |
| **Trace** | Chuỗi các bước của một lượt làm việc: agent, tool, quy tắc, duyệt, lệnh ghi |

Điểm dễ nhầm: **bản thiết kế không chứa địa chỉ kết nối, mật khẩu hay tên người dùng**. Những thứ đó thuộc môi trường. Nhờ vậy cùng một bản chạy được ở cả hai môi trường, và mẫu ngành dùng lại được cho khách khác.

## 4. Kiến trúc

Nền tảng có hai tầng. **Trung tâm quản lý** (một bản) chứa Studio, danh sách business và bản thiết kế, và cấp phát bản chạy. **Bản chạy** (mỗi business, mỗi môi trường một bản) chứa mọi thứ trong sơ đồ dưới, trừ Studio. Trung tâm quản lý không đọc CSDL của bản chạy, chỉ nhận tình trạng, phiên bản và lỗi. Trung tâm quản lý tắt thì business vẫn chạy.

```
TRUNG TÂM QUẢN LÝ                            BẢN CHẠY (mỗi business một bản)
Studio ─► api ─► CSDL quản lý                Workspace ─► api ─► PostgreSQL riêng
           └► worker cấp phát ─► Driver ─►   gateway, worker, Temporal riêng
                 Coolify | Compose tại máy | trình cài đặt cho khách
```

Bên trong một bản chạy:

```
 Studio ──bản ký số──► CSDL bản chạy  ──đọc bản đã phát hành──► Bộ máy chạy ◄──► Workspace
                            ▲                                      │
                            └────── trạng thái, nhật ký ───────────┤
                                                                   ▼
                       sự kiện từ nguồn ◄── Phần mềm nguồn ◄───── Cổng tool
```

### 4.1. Năm loại thay đổi

| Loại | Nằm ở | Ai chạy | Việc đang dở khi có bản mới |
|---|---|---|---|
| Quy tắc | `design.release` | Thư viện `core` | Dùng bản lúc bắt đầu, trừ quy tắc có `apply: immediately` |
| Workflow | `design.release` | Temporal | Đi hết theo bản cũ |
| Hành vi agent | `agent` | LangGraph | Hội thoại cũ giữ bản cũ |
| Quyền | `design.release` | Cổng tool | Áp dụng ngay |
| Giá trị tham số | `config` | Nơi dùng tham số: quy tắc, workflow, agent | Dùng bản cấu hình lúc bắt đầu, trừ tham số có `apply: immediately` |

### 4.2. Vì sao LangGraph chỉ chạy agent

LangGraph phù hợp với vòng "hiểu ý, chọn tool, đọc kết quả, trả lời", có checkpoint và điểm dừng chờ người. Nó không phù hợp để giữ quy trình doanh nghiệp:

- Node có `interrupt` chạy lại từ đầu khi tiếp tục. Lệnh ghi nằm trước điểm dừng có thể chạy hai lần.
- Đổi tên hoặc xóa node làm hỏng hội thoại đang dừng ở node đó. Workflow do khách tự sửa sẽ gặp việc này thường xuyên.
- Nhắc sau vài giờ, hết hạn sau vài ngày, lùi các bước đã làm đều phải tự viết.

Phương án đã cân nhắc:

| Phương án | Được | Mất | Kết luận |
|---|---|---|---|
| Biên dịch canvas thành đồ thị LangGraph | Một bộ máy | Ba vấn đề trên | Loại |
| Sinh code Temporal cho từng workflow | Nhanh khi chạy | Mỗi lần sửa phải triển khai worker | Loại |
| **Một workflow thông dịch trên Temporal, agent LangGraph riêng** | Đổi workflow là đổi dữ liệu; hẹn giờ, chạy lại có sẵn | Phải tự viết và giữ bộ thông dịch nhỏ | **Chọn** |
| Công cụ tự động hóa có sẵn | Có canvas ngay | Khó kiểm soát phiên bản, quyền, giấy phép khi bán dịch vụ | Loại |

### 4.3. Tiến trình triển khai

Bắt đầu bằng một khối code chia phần rõ ràng. Chưa tách microservice.

Trung tâm quản lý chạy `control-api`, `control-worker` (workflow cấp phát trên Temporal riêng của trung tâm) và `studio`.

Mỗi bản chạy là một gói Docker Compose gồm các tiến trình sau, cùng PostgreSQL và tiến trình sao lưu. Tới lát 1b đã có `api`, `worker`, `temporal`, `web`:

| Tiến trình | Việc |
|---|---|
| `api` | API cho Workspace, chat, xác thực, nhận bản phát hành đã ký |
| `gateway` | Cổng tool, nói MCP với agent và HTTP nội bộ với phần còn lại |
| `worker` | Worker Temporal: bộ thông dịch, activity, phát sự kiện. Lát 1 gồm cả cổng tool |
| `temporal` | Nhớ từng hồ sơ đang ở bước nào. Ghi chung database với bản chạy, ở schema riêng, nên một bản sao lưu giữ cả hai ở cùng một thời điểm |
| `privacy` | Giữ từ điển dữ liệu cá nhân, đổi giá trị thật sang mã và ngược lại. Không có đường mạng ra ngoài |
| `ai-gateway` | Đường duy nhất tới model AI. Quét lần cuối và ghi lại nội dung đã gửi. Không có khóa dịch lại |
| `web` | Workspace React. Studio nằm ở trung tâm quản lý, dùng chung thư viện giao diện |

Phụ thuộc của bản chạy: PostgreSQL (kèm pgvector), Temporal, kho file cho tài liệu, API của LLM (chỉ qua `ai-gateway`).

### 4.4. Cấp phát bản chạy

Trạng thái: `nháp → đang tạo → đang chạy → đang nâng cấp → tạm dừng → đã gỡ`, cùng `lỗi` có lý do và nút thử lại. Workflow cấp phát giữ tên miền con, sinh bí mật, gọi driver tạo dịch vụ, chờ CSDL và chạy migration, nạp bản phát hành, kiểm tra sức khỏe. Mỗi bước chạy lại được mà không tạo trùng.

| Driver | Dùng khi |
|---|---|
| `LocalComposeDriver` | Phát triển và kiểm thử, tự cấp port trên máy |
| `CoolifyDriver` | Server của nền tảng, qua API của Coolify |
| `SiteDriver` | Server của khách. Trạm `site-agent` cài tại đó, tự gọi ra trung tâm hỏi việc, không mở cổng vào. Trạm chỉ làm việc có chữ ký của nền tảng và chỉ dựng gói qua được danh sách cho phép; nền tảng không giữ quyền root của khách. Mỗi ngày trạm xuất một bản sao lưu đầy đủ, mã hóa bằng khóa khách giữ |

Nâng cấp luôn sao lưu trước. Migration phải tương thích với bản ứng dụng liền trước để lùi image được. Nâng cấp một bản trước, đạt rồi mới tới nhóm còn lại.

**Gói nhỏ cho khách ít người.** Vẫn mỗi business một bản chạy và một CSDL, nhưng gộp `api`, `gateway`, `worker` vào một tiến trình `app`. `privacy` và `ai-gateway` luôn tách riêng, vì ranh giới mạng của chúng là lớp bảo vệ dữ liệu cá nhân. Bản thử tự tắt sau 24 giờ không dùng. Dịch vụ tạo vector không giữ dữ liệu nên dùng chung được trên cùng server trong nước. Có làm gói nhỏ hay không tùy số đo RAM ở phép thử T: dựng PostgreSQL, Temporal và đủ số tiến trình rỗng rồi đo. Gói khung của lát 0 chưa có Temporal nên không dùng số đó để báo giá.

### 4.5. Dòng lệnh `agb`

Hệ thống cần một công cụ dòng lệnh, nhưng chỉ cho đội triển khai và máy tự động. Người dùng doanh nghiệp không dùng tới.

| Ai dùng | Để làm gì |
|---|---|
| Lập trình viên, CI | Kiểm bản thiết kế trong git, nâng phiên bản schema, thử adapter |
| BA kỹ thuật | So hai bản, chạy mô phỏng, phát hành khi Studio chưa có màn hình (lát 1) |
| Vận hành | Xem tình trạng nhiều bản chạy, nâng cấp theo nhóm, lùi bản |
| Agent lập trình | Có đầu ra JSON ổn định để dùng thay cho bấm giao diện |

```
agb blueprint validate | upgrade | diff | simulate      đã có, chạy trên file
agb release publish | rollback | status
agb instance list | health | upgrade
agb adapter check <khóa>          thử năng lực kết nối, chạy ở nơi đặt bản chạy
agb eval run                      bộ câu hỏi cho agent
```

- **Lệnh nào chạm tới trung tâm hay bản chạy thì là một khách của cùng API với Studio.** Không nối thẳng CSDL, không có đường tắt về quyền. Nhật ký ghi "qua dòng lệnh".
- Mặc định in cho người đọc; `--json` cho máy. Lệnh làm thay đổi bản chạy thật phải gõ lại tên business, hoặc có `--yes` cùng token dành cho CI.
- Không nhận mật khẩu qua tham số, không đọc được dữ liệu cá nhân của khách.
- Đã có bốn lệnh `agb blueprint`, vì chúng dùng chung thư viện với API và chạy trên file: `validate`, `upgrade` từ lát 0, `diff`, `simulate` từ lát 1c. Các lệnh còn lại để tới khi thật sự cần: Studio đã có nút cho chúng, còn làm bằng dòng lệnh phải mở thêm một loại token vào Studio. Viết bằng Typer.

## 5. Bản thiết kế

### 5.1. Thành phần

Tên dưới đây là tên thật trong schema 1.3.

| Phần | Nội dung |
|---|---|
| `business` | Hồ sơ, loại hình, kiểu cơ cấu, giờ làm việc, luật duyệt khi công ty ít người |
| `org_units` | Pháp nhân (có mã số thuế), chi nhánh, phòng ban dạng cây |
| `systems` | Component system: phần mềm nào, nối bằng `api`, `mcp`, `database` hay `file`, có những vai trò gì |
| `module_instances` | Bản phân hệ, phục vụ đơn vị nào, từng loại dữ liệu nằm ở đâu, đọc trực tiếp hay đồng bộ, nơi nào giữ bản gốc, trường riêng của công ty |
| `roles` | Phạm vi, quyền theo hệ thống và phân hệ, công việc, menu, trang chủ |
| `data_objects` | Trường nào trong bảng nào phải chuyển trước khi gửi cho AI (mục 13.1) |
| `params`, `param_checks` | Tham số doanh nghiệp tự chỉnh, ràng buộc giữa hai tham số (mục 5.5) |
| `rules` | Quy tắc động và quy tắc cứng (mục 6) |
| `workflows` | Định nghĩa luồng (mục 7) |
| `agents`, `ai` | Agent trong luồng và agent chạy nền, cỡ model; ngân sách, thời hạn lưu |
| `views` | Màn hình và thao tác (mục 11) |
| `tests` | Kịch bản mẫu cho quy tắc và luồng, kèm kết quả mong đợi (mục 5.6) |
| `layout` | Vị trí khối và vị trí từng bước luồng trên canvas. Bản chạy bỏ qua |

Các phần tử lưu theo khóa định danh, không theo thứ tự mảng. Nhờ vậy đề xuất của AI và thay đổi của người thiết kế không đè nhầm lên nhau khi vị trí thay đổi.

### 5.2. Kế thừa ba tầng

`nền tảng → mẫu ngành → doanh nghiệp`

- Tầng dưới ghi đè tầng trên theo từng khóa.
- Tầng trên khóa được một phần tử (`locked`), khi đó tầng dưới không ghi đè. Dấu khóa nằm trong mẫu, không nằm trong bản thiết kế đầy đủ.
- **Khác nhau giữa các chi nhánh không phải là một tầng.** Khai ngay trong doanh nghiệp bằng `org_unit_ids` của quy tắc và `per_org_unit` của tham số. Quy tắc nào thắng xem ở mục 6.
- Studio luôn hiện mỗi giá trị đến từ tầng nào và đang khác mẫu ngành ở đâu.

**Cách ghi trong CSDL quản lý (sửa ngày 31/12/2026, lát 5):** bản nháp luôn là bản đầy đủ, kèm khóa mẫu và phiên bản mẫu. Phần khác mẫu được tính ra khi cần, nên cột "các phần đã bỏ" không dùng: phần tử có trong mẫu mà không có trong nháp là đã bỏ. Trước đó dự kiến chỉ lưu phần khác, nhưng mọi trang sửa, trợ lý và phát hành đều làm việc trên bản đầy đủ. Mẫu ra phiên bản mới thì gộp ba bên: chỗ khách chưa đụng thì cập nhật, chỗ khách đã sửa mà mẫu cũng đổi thì hỏi BA.

**Mẫu là file có phiên bản** ở `templates/<khóa>/<số>.json`, đã ra thì không sửa. Mẫu không chứa kết nối, tên bảng của phần mềm nguồn, mã số thuế và khai báo dữ liệu cá nhân, vì những thứ đó mỗi khách một khác.

**Hai BA cùng sửa:** so xung đột theo từng phần tử (một vai trò, một quy tắc), không theo cả tài liệu.

### 5.3. Vòng đời

| Bước | Diễn ra | Điều kiện qua bước |
|---|---|---|
| Nháp | Sửa tự do, có số lần sửa để phát hiện xung đột | |
| Biên dịch | Gộp ba tầng thành một bản đầy đủ, tính mã băm | Không còn lỗi chặn ở mục 5.4 |
| Thử | Gắn vào môi trường thử. Tới lát 1b chưa có môi trường thử riêng: kịch bản mẫu chạy lúc kiểm bản nháp, còn nút Chạy thử chạy một đơn giả trên bản đang chạy | Kịch bản mẫu (mục 5.6) và đánh giá agent (mục 9.3) đạt |
| Chạy thật | Đổi con trỏ của môi trường | Người có quyền phát hành bấm, không trùng người soạn nếu doanh nghiệp yêu cầu |
| Lùi | Gửi lại bản cũ như một lần gửi mới, có số thứ tự lớn hơn. Bản đã từng chạy thì không kiểm lại, để bộ kiểm tra chặt hơn không khóa đường quay về | Ghi nhật ký. Studio chưa hỏi lý do |

**Khi schema có phiên bản mới:**

- Mỗi phiên bản schema giữ nguyên thành một file trong `schemas/blueprint/v1/versions/`.
- Bản nháp được nâng từng bước (1.2 lên 1.3, rồi 1.4) khi mở, có lưu bản trước khi nâng.
- **Bản phát hành không bao giờ nâng.** Mỗi bản ghi phiên bản schema của nó.
- `/api/health` của bản chạy báo các phiên bản đọc được. Trung tâm kiểm trước khi gửi; bản chạy vẫn tự từ chối bản nó không đọc được.
- Lùi về bản cũ mà gói hiện tại không đọc được thì phải lùi cả gói.

### 5.4. Bộ kiểm tra

| Mã | Kiểm tra | Mức |
|---|---|---|
| K01 | Mọi tham chiếu tới phân hệ, tool, vai trò, quy tắc, sự kiện, tham số đều tồn tại và đúng loại; cây tổ chức có một gốc; mã không trùng; mặc định của tham số hợp lệ | Chặn |
| K02 | Workflow không có vòng lặp, mọi nhánh đều tới điểm kết thúc | Chặn |
| K03 | Dữ liệu một bước cần đã có trên **mọi** đường đi tới bước đó; tham số gửi đi đúng tên bên nhận cần | Chặn |
| K04 | Bảng quyết định có dòng mặc định ở cuối | Chặn |
| K05 | Bước duyệt có thời hạn và có nhánh hết hạn; tính theo giờ làm việc thì đã khai giờ làm việc | Chặn |
| K06 | Mỗi vai trò duyệt có ít nhất một người giữ, ở đúng cấp mà quy tắc yêu cầu (đơn vị, chi nhánh, công ty) | Chặn khi phát hành vào môi trường |
| K07 | Không có tổ hợp vai trò cho một người vừa lập vừa duyệt cùng hồ sơ | Chặn, trừ khi có ngoại lệ được ghi lý do |
| K08 | Bước ghi trước một nhánh có thể dừng phải có tool hoàn tác | Cảnh báo |
| K09 | Vai trò không có người dùng, tool cấp quyền mà không dùng tới | Cảnh báo |
| K10 | Quy tắc không có điều khoản gốc | Cảnh báo |
| K11 | Adapter của component system hỗ trợ đủ tool mà luồng cần | Chặn khi phát hành vào môi trường |
| K12 | Liệt kê trường chưa khai mà có vẻ là dữ liệu cá nhân, kể cả khi cùng loại dữ liệu đã khai ở một hệ thống khác | Cảnh báo |
| K13 | Khai báo chuyển đổi trỏ tới bảng, trường và cột định danh có thật | Chặn |
| K14 | Server, bản sao lưu và từ điển đặt tại Việt Nam | Chặn khi phát hành vào môi trường |
| K15 | Hướng dẫn agent, mô tả và kịch bản mẫu không chứa dữ liệu cá nhân thật | Chặn |
| K16 | Mỗi component system đã có tên | Chặn |
| K17 | Dữ liệu do bước `agent` đọc ra phải qua một bước `human_task` kiểm lại trước khi vào lệnh ghi hoặc tới tay khách, kể cả khi đi vòng qua quy tắc hay luồng con; tool của agent đều là tool đọc | Chặn |
| K18 | Khối trên màn hình lấy số từ tool đọc và chỉ dùng trường tool có trả | Chặn |
| K19 | Vai trò thấy màn hình thì đọc được nguồn của nó; người đứng tên lệnh ghi có quyền ghi; nút không gắn vào tool chỉ dành cho luồng | Chặn |
| K19b | Vai trò có nút mà không có quyền gọi tool đó | Cảnh báo, nút sẽ ẩn |
| K20 | Trường kết quả của tool nối được tới bảng và trường thật ở phần mềm nguồn | Chặn với tool mà agent đã khai dùng, cảnh báo với tool khác |
| K21 | Nơi giữ dữ liệu đọc, ghi được những gì màn hình, quy tắc và luồng cần; ghi thật cần mức `tested` | Cảnh báo, chặn khi phát hành vào môi trường |
| K22 | Mỗi đơn vị có người dùng đã nối với mã ở phần mềm nguồn | Chặn khi phát hành vào môi trường |
| K23 | Mỗi loại dữ liệu, mỗi đơn vị có đúng một nơi giữ bản gốc. Danh mục dùng chung (khách hàng, sản phẩm, nhân viên) thì cả doanh nghiệp một nơi | Chặn |
| K24 | Hai quy tắc cùng thay cho một quy tắc chung, cùng mức cụ thể mà chồng nhau | Chặn |
| K25 | Kịch bản mẫu chạy ra đúng kết quả mong đợi | Chặn |
| K26 | Tool ghi đã phải qua quy tắc động trong một luồng thì không gắn thẳng vào nút và không cho chat gọi. Nút và chat phải bắt đầu luồng đó | Chặn, trừ khi BA ghi lý do ở `direct_reason` |
| K27 | Quy tắc động mà không luồng nào hỏi | Cảnh báo |
| K28 | Quy tắc dùng số liệu đồng bộ theo chu kỳ phải ghi số đó được cũ tối đa bao lâu (`max_age`) | Chặn |

Thư viện `core` và lệnh `agb blueprint validate` chạy các mã chỉ cần đọc bản thiết kế là biết. K14 do trung tâm kiểm khi phát hành, có từ lát 0b. K06, K07, K09, K11, K22 cần danh sách người dùng thật và kết nối thật nên làm ở lát 2a.

### 5.5. Bản cấu hình

Có ba lớp, mỗi lớp một người chịu trách nhiệm và một vòng đời riêng:

| Lớp | Chứa gì | Ai đổi | Nằm ở |
|---|---|---|---|
| **Bản phát hành** | Cấu trúc: vai trò, quy tắc, workflow, agent, danh sách tham số | BA, qua Studio | Trung tâm quản lý, bản sao đã ký trong bản chạy |
| **Bản cấu hình** | Giá trị tham số: hạn mức, thời hạn, bật hoặc tắt, chọn trong danh sách | Người có quyền đặt luật, trên Workspace. Trước lát 2a thì trên Studio | Bản chạy |
| **Môi trường** | Địa chỉ kết nối, tham chiếu bí mật, mã thật của vai trò trong hệ thống con | Quản trị kỹ thuật | Bản chạy |

Tham số khai ở blueprint, dùng được trong quy tắc, workflow và agent bằng `$params.<tên>`:

```yaml
params:
  self_approve_max:
    label: Mức chiết khấu tự duyệt
    type: percent                 # number, percent, money, duration, time, boolean, choice
    default: 5
    min: 0
    max: 10
    apply: on_start               # hoặc immediately
    second_approval: true         # cần người thứ hai xác nhận
```

Quy tắc của bản cấu hình:

- Chỉ đổi giá trị của tham số đã khai và danh sách ngày nghỉ lễ. Không thêm tham số, không sửa dòng quy tắc, bước workflow, quyền hay quy tắc cứng.
- Mỗi lần áp dụng tạo một phiên bản mới, không sửa bản cũ. Bản cấu hình ghi người đổi, lý do, ngày hiệu lực và bản phát hành mà nó dựa vào. Lùi bản được.
- Trước khi áp dụng, hệ thống kiểm kiểu, khoảng cho phép và ràng buộc giữa các tham số, ví dụ mức tự duyệt phải nhỏ hơn mức trưởng phòng duyệt.
- Tham số có `second_approval: true` cần một người khác cũng có quyền đặt luật xác nhận, để không ai tự nâng hạn mức cho mình.
- Hồ sơ ghi cả bản phát hành lẫn bản cấu hình đã dùng, nên vẫn trả lời được "được duyệt theo quy tắc nào, bản nào".
- Khi có bản phát hành mới, giá trị đang dùng được giữ lại nếu tham số còn tồn tại và giá trị còn nằm trong khoảng. Nếu không, người có quyền đặt luật phải chọn lại trước khi bản mới có hiệu lực.
- Doanh nghiệp đã tự đặt số nào thì số đó thắng mặc định của bản phát hành, kể cả khi bản mới đổi mặc định. Muốn theo mặc định thì bấm thôi tự đặt.
- Quay về bản phát hành cũ thì không bị chặn. Số nào không hợp với bản cũ sẽ dùng mặc định của bản đó.
- Hồ sơ đang dở giữ con số lúc nó bắt đầu. Riêng tham số `apply: immediately` được đọc lại trước mỗi bước.
- Ngày nghỉ đổi là áp dụng ngay cho hồ sơ mới, không cần người thứ hai.
- Trước lát 2a, Workspace chưa có đăng nhập, nên đổi số làm trên Studio và người thứ hai là một tài khoản Studio khác có quyền vận hành doanh nghiệp đó. Số vẫn nằm ở bản chạy; Studio đọc và đổi bằng lệnh đã ký. Lát 2a chuyển phần này sang người của doanh nghiệp, dữ liệu giữ nguyên.
- Agent không có quyền đặt luật. Agent chỉ được soạn đề xuất đổi tham số.
- Tham số có `per_org_unit: true` đặt được giá trị riêng cho từng pháp nhân, chi nhánh.
- Xếp hàng được nhiều bản cấu hình theo ngày hiệu lực, ví dụ mức dịp Tết và ngày trở về mức cũ.
- Công ty chỉ có một người giữ quyền đặt luật thì chọn trước ở `approval_policy`: chặn, hoặc có hiệu lực sau 24 giờ kèm thông báo.

### 5.6. Kịch bản mẫu

BA viết kịch bản ngay khi khai quy tắc và luồng, bằng dữ liệu giả. Kịch bản nằm trong bản thiết kế nên đi cùng bản phát hành.

```yaml
tests:
  test_discount_head:
    name: "Chiết khấu 8%: Trưởng phòng duyệt"
    rule_id: rule_discount_approval
    input: {discount: 8, order_value: 50000000}
    expect: {action: approve, levels: [[role_dept_head]]}
  test_order_expired:
    name: "Quá hạn duyệt: dừng, không tạo đơn"
    workflow_id: wf_wholesale_order
    input: {message: Đặt 2 máy bơm}
    answers:                              # kết quả giả của từng bước, gồm data và outcome
      read:    {data: {discount: 8}}
      review:  {outcome: done, data: {discount: 8}}
      quote:   {data: {total: 50000000}}
      approve: {outcome: expired}
    expect: {end: stopped, skips: [order]}
```

- Chạy ở hai nơi: trong Studio mỗi khi quy tắc, tham số hoặc luồng đổi (K25), và trên bản thử với adapter `fake` trước khi chạy thật.
- Kịch bản của quy tắc cứng ghi số liệu giả ở `facts` và mong đợi `triggered: true` hoặc `false`.
- Quy tắc trả ra con số, như tỷ lệ hoa hồng, thì ghi con số mong đợi ở `expect.values`. Nhờ vậy gõ nhầm 1,5 thành 15 sẽ bị bắt.
- Kịch bản mẫu chạy bằng chính bộ thông dịch của bộ máy (`core`), chỉ thay các bước gọi ra ngoài bằng câu trả lời viết sẵn.

## 6. Quy tắc

Có hai loại. Hai ví dụ dưới rút gọn từ [minh-phat.json](schemas/blueprint/v1/examples/minh-phat.json).

**Quy tắc động** là bảng quyết định, xét từ trên xuống và dừng ở dòng khớp đầu tiên. Luồng hỏi nó ở bước `rule`.

```yaml
rules:
  rule_discount_approval:
    name: Thẩm quyền duyệt chiết khấu
    kind: dynamic
    module_instance_ids: [mi_ban1]
    apply: on_start                     # hoặc immediately
    source: {document: Quy chế bán hàng, clause: "4.2"}
    input: {discount: {type: percent}, order_value: {type: money}}
    rows:
      - when: {discount: {gt: $params.head_approve_max}}
        then: {action: approve, levels: [[{role_id: role_company_director, at: company}]]}
      - when: {discount: {gt: $params.self_approve_max}}
        then: {action: approve, levels: [[{role_id: role_dept_head, at: unit}]]}
      - when: {}
        then: {action: auto}
```

| Kết quả của một dòng | Nghĩa | Cấp duyệt |
|---|---|---|
| `auto` | Đi tiếp, không cần ai duyệt | Không được ghi |
| `approve` | Chờ duyệt | Phải ghi ít nhất một cấp |
| `reject` | Từ chối thẳng, ví dụ đề nghị thanh toán thiếu hóa đơn | Không được ghi |
| Tên khác do BA đặt, ví dụ `quote_repair` | Luồng tự rẽ nhánh theo tên này | Phải ghi rõ, để rỗng nếu không cần ai duyệt |

**Quy tắc cứng** gắn vào một tool và chạy ở cổng tool, dù lệnh đến từ luồng, màn hình hay agent. Không ai tắt được trên Workspace.

```yaml
  rule_credit_limit:
    name: Không giữ hàng khi nợ, đơn chưa ra hóa đơn và đơn này cộng lại vượt hạn mức
    kind: hard
    apply: immediately
    on_tool: inventory.reserve
    facts:
      debt:         {tool: accounting.customer_debt, module_instance_id: mi_kt1, with: {customer_id: $input.customer_id}, field: amount, max_age: 30m, on_missing: block}
      open_orders:  {tool: sales.open_order_value, module_instance_id: mi_ban1, with: {customer_id: $input.customer_id, exclude_order_id: $input.order_id}, field: amount, on_missing: block}
      credit_limit: {tool: accounting.customer_debt, module_instance_id: mi_kt1, with: {customer_id: $input.customer_id}, field: credit_limit, max_age: 30m, on_missing: block}
    calc: {exposure: {add: [$facts.debt, $facts.open_orders, $input.order_value]}}
    when: {exposure: {gt: $facts.credit_limit}}
    effect: block                       # hoặc require_approval kèm levels và expires_after
    message: Công nợ cộng các đơn chưa ra hóa đơn và đơn này vượt hạn mức của đại lý.
    waiver: {approvers: [{role_id: role_company_director, at: company}], uses: 1, expires_after: 2wd}
```

- **Tự duyệt phải ghi rõ `action: auto`.** Dòng `approve` mà thiếu cấp duyệt thì schema từ chối, nên không còn chuyện quên khai mà thành tự duyệt.
- `at` là nơi tìm người giữ vai trò: đơn vị, chi nhánh, công ty hoặc cả nhóm, tính từ đơn vị của hồ sơ.
- **`facts`:** số liệu quy tắc cần, luôn lấy từ tool đọc. Không lấy được thì chặn hoặc vào ngoại lệ, không có lựa chọn bỏ qua. Tổng theo ngày hay theo kỳ là việc của tool.
- **Số liệu cũ.** Số lấy từ bản đồng bộ phải ghi `max_age`. Cũ hơn thì cổng tool đồng bộ lại ngay cho riêng khách đó; vẫn không được thì theo `on_missing`.
- **Hai lệnh cùng lúc.** Mỗi lúc chỉ một lệnh ghi cho một loại dữ liệu của một bản phân hệ, và quy tắc cứng được xét ngay trong lượt đó. Quy tắc nợ còn cộng cả đơn đã nhận mà chưa ra hóa đơn. Nhờ hai điều này, đại lý đặt hai đơn liền nhau không lọt qua hạn mức. Hai đơn tạo xong cùng lúc thì có thể cả hai cùng chờ giám đốc cho qua.
- **Quy tắc trên từng dòng hàng,** như giá sàn, viết bằng một tool đọc trả ra đúng hoặc sai. Ví dụ `sales.quote_order` tính giá trị đơn và cho biết có dòng nào dưới giá sàn; `rule_floor_price` dùng kết quả đó. Giá trị đơn cũng lấy từ tool này, không lấy số người dùng gõ hay số AI đọc.
- **Một quy tắc canh nhiều tool:** `on_tool` ghi được một danh sách.
- **`calc`:** chỉ cộng, trừ, nhân. Phức tạp hơn thì viết trong tool.
- **Cho qua một lần (`waiver`)** cần người duyệt và lý do, chỉ dùng cho một hồ sơ.
- Quy tắc có thể có ngày bắt đầu và kết thúc.
- **Khi nhiều quy tắc cùng khớp:** mọi quy tắc cứng đều chạy, một cái chặn là chặn, cấp duyệt thì cộng thêm. Quy tắc động thì luồng gọi một quy tắc chung; chi nhánh hay phân hệ nào cần khác thì khai quy tắc riêng có `replaces` trỏ về quy tắc chung đó, và cái cụ thể nhất thắng, theo thứ tự đơn vị, bản phân hệ, cả công ty. Bằng nhau thì K24 chặn từ lúc thiết kế.
- Quy tắc do `core/rules.py` của nền tảng xét, chừng 100 dòng, vì chỉ có bảy phép so sánh và ba phép tính. Đổi bộ máy sau này không phải sửa bản thiết kế.

### Khi quy tắc cứng đòi duyệt

Quy tắc cứng chạy ở cổng tool, tức là sau khi đã có người bấm hoặc luồng đã chạy tới bước ghi. Ví dụ bước giữ hàng bị quy tắc nợ chặn và giám đốc được phép cho qua:

1. Cổng tool **không ghi gì**. Nó tạo một hồ sơ duyệt gồm đúng lệnh sẽ ghi, quy tắc đã chặn, số liệu đã dùng, người yêu cầu; rồi trả `needs_approval` kèm mã hồ sơ duyệt.
2. **Trong luồng,** bước đó đứng chờ. **Trên màn hình,** nút báo "Chờ Giám đốc công ty duyệt" và người bấm theo dõi ở "Việc của tôi".
3. Người duyệt thấy hồ sơ trong Hộp duyệt, cùng chỗ với các bước duyệt khác. Cho qua thì phải ghi lý do.
4. Duyệt xong, cổng tool gọi lại **đúng lệnh cũ với cùng khóa chống trùng**, kiểm lại quyền và mọi quy tắc cứng khác, rồi mới ghi. Mỗi lần cho qua chỉ dùng cho một hồ sơ với đúng các số đã xét; đơn giữ hàng mười dòng chỉ hỏi giám đốc một lần.
5. Từ chối hoặc quá `expires_after` thì luồng đi theo `on_blocked` của bước đó. Không khai `on_blocked` thì hồ sơ vào hàng ngoại lệ.

Quy tắc `block` không có `waiver` thì không qua bước 2 đến 4: luồng đi thẳng theo `on_blocked`.

### Khi người duyệt đi vắng, khi công ty ít người

- **Ủy quyền** do người duyệt tự làm trên Workspace: cho ai, vai trò nào, đơn vị nào, từ ngày nào tới ngày nào. Lưu ở bản chạy, có nhật ký. Người được ủy quyền không ủy quyền tiếp.
- Người yêu cầu, và người đã nhập số liệu cho hồ sơ, luôn bị loại khỏi danh sách duyệt. **Ngoại lệ duy nhất:** `approval_policy.owner_self_approve: true` cho chủ doanh nghiệp tự duyệt hồ sơ của mình, và hồ sơ ghi rõ là tự duyệt.
- Không tìm được ai thì hồ sơ vào hàng ngoại lệ, không tự duyệt.

**Quyền không phải là quy tắc nghiệp vụ.** Quyền trả lời "ai được gọi tool nào, trên phạm vi nào" và cổng tool luôn kiểm ở bản mới nhất.

## 7. Workflow

### 7.1. Mười loại khối

| Khối | Làm gì | Kết quả rẽ nhánh |
|---|---|---|
| `tool` | Gọi tool qua cổng | Theo trường kết quả; bị quy tắc cứng chặn |
| `rule` | Hỏi bảng quyết định | Theo trường kết quả |
| `approval` | Chờ người duyệt, nhắc, hết hạn, trả lại để sửa có giới hạn số lần | duyệt, từ chối, hết hạn |
| `human_task` | Giao việc cho một vai trò, mở đúng màn hình, ghi rõ người đó phải nhập gì (`output`). Dùng để người kiểm lại dữ liệu agent đọc ra | xong, hết hạn |
| `wait_event` | Chờ sự kiện khớp khóa | nhận được, hết hạn |
| `timer` | Chờ một khoảng thời gian | |
| `parallel` | Chạy nhiều nhánh rồi gộp | |
| `agent` | Agent xử lý, trả dữ liệu theo khuôn | Theo trường kết quả |
| `notify` | Gửi thông báo cho người đã tham gia hồ sơ, cho mọi người giữ một vai trò, hoặc cho khách | |
| `subflow` | Gọi workflow khác | Theo kết quả workflow con |

### 7.2. Ví dụ minh họa

Rút gọn từ [minh-phat.json](schemas/blueprint/v1/examples/minh-phat.json):

```yaml
workflows:
  wf_wholesale_order:
    name: Đơn bán buôn từ đại lý
    start: {manual: {input: {message: {type: string}}}}      # hoặc event, schedule, assigned
    first: read
    steps:
      read:    {type: agent, agent_id: agent_order_reader, with: {message: $start.message}, output: {customer_id: {type: string}, items: {type: list}, discount: {type: percent}}, next: review}
      review:  {type: human_task, role_id: role_sales_admin, review_of: read, view_id: view_quick_order, output: {customer_id: {type: string}, items: {type: list}, discount: {type: percent}}, expires_after: 4wh, on: {done: quote, expired: stuck}}
      quote:   {type: tool, tool: sales.quote_order, module_instance_id: mi_ban1, as: system, with: {customer_id: $review.customer_id, items: $review.items, discount: $review.discount}, next: decide}
      decide:  {type: rule, rule_id: rule_discount_approval, with: {discount: $review.discount, order_value: $quote.total}, next: {field: action, cases: {auto: order}, default: approve}}
      approve: {type: approval, levels: $decide.levels, expires_after: $params.approval_deadline, return_to: {step: review, max_rounds: 2}, on: {approved: order, rejected: stopped, expired: stopped}}
      order:   {type: tool, tool: sales.create_order, module_instance_id: mi_ban1, as: "performer:review", undo: sales.cancel_order, on_blocked: stopped, next: reserve}
      reserve: {type: tool, tool: inventory.reserve, module_instance_id: mi_kho1, as: system, for_each: $review.items, undo: inventory.release, on_blocked: stopped, next: {field: all_reserved, cases: {"true": deliver}, default: stuck}}
      deliver: {type: wait_event, event: inventory.delivered, module_instance_id: mi_kho1, match: {order_id: $order.order_id}, expires_after: 14d, on: {received: invoice, expired: stuck}}
      invoice: {type: tool, tool: accounting.issue_einvoice, module_instance_id: mi_kt1, as: system, undo: {role_id: role_chief_accountant, instruction: Lập hóa đơn điều chỉnh hoặc thay thế}, next: done}
    ends:
      done:    {result: success}
      stopped: {result: stopped, undo: true}
      stuck:   {result: exception}
```

**Lên đơn nhanh dùng luồng riêng.** Nhân viên tự nhập đơn trên màn hình thì không cần agent đọc và người kiểm lại, nhưng vẫn phải qua duyệt chiết khấu và hạn mức nợ. Vì vậy nút "Gửi đơn" bắt đầu `wf_quick_order`: tính giá trị, xét, duyệt, tạo đơn, giữ hàng, giao, hóa đơn. K26 chặn việc gắn thẳng `sales.create_order` vào nút.

### 7.3. Ngữ nghĩa

- **Tham chiếu dữ liệu** chỉ là đường dẫn: `$start.x`, `$ten_buoc.x`. Phép tính đặt ở quy tắc hoặc tool.
- **Không có vòng lặp tự do.** Có hai dạng lặp có giới hạn: `return_to` cho người duyệt trả lại để sửa tối đa vài lần, và `for_each` gọi cùng một tool cho từng dòng của danh sách có sẵn. Tool trả `reserved` cho mỗi dòng thì cả bước có `all_reserved`: đúng khi mọi dòng đều đúng.
- **Mỗi bước `tool` chỉ rõ bản phân hệ** bằng `module_instance_id`, ví dụ KHO-01 hay KHO-02.
- **Dữ liệu agent đọc ra phải qua người.** Bước `human_task` có `review_of` là nơi người đó xem và sửa. Giai đoạn đầu không có ngoại lệ, kể cả số tiền nhỏ (K17).
- **Việc giao cho người trả về dữ liệu.** `output` ghi các ô phải nhập; bước sau chỉ đọc được các ô này. Mở màn hình từ một việc thì nút gửi **chỉ trả dữ liệu về luồng**, không chạy thao tác của màn hình. Nhờ vậy sale admin kiểm đơn rồi bấm gửi không tạo ra hai đơn.
- **Giờ làm việc.** Thời hạn ghi `4h` là bốn giờ đồng hồ, `4wh` là bốn giờ làm việc, `2wd` là hai ngày làm việc, tính theo `business.working_time`. Việc giao lúc 16:30 thứ Bảy với hạn `4wh` sẽ hết hạn sáng thứ Hai. Ngày nghỉ lễ nằm ở bản cấu hình, doanh nghiệp tự nhập mỗi năm.
- **Nội dung thông báo** viết ngay trong bước, chỗ `{ten}` được thay bằng giá trị cùng tên. Gửi cho khách thì luồng chỉ giữ mã khách, địa chỉ do nền tảng tra; nội dung agent soạn phải qua người trước (K17).
- **Bắt đầu theo lịch hoặc theo sự kiện** thì chạy bằng quyền của vai trò được giao việc. Agent chạy nền chỉ được đọc.
- **Giữ phiên bản.** Định nghĩa được truyền làm đầu vào khi hồ sơ bắt đầu, nên hồ sơ không phụ thuộc bản phát hành sau.
- **Người thực hiện.** `as` là `requester`, `performer:<bước>`, `approver:<bước>` hoặc `system`. Hệ thống nguồn vì vậy ghi đúng tên người.
- **Lỗi.** Tự thử lại với lỗi tạm thời. Hết lượt thì hồ sơ vào hàng ngoại lệ; chủ doanh nghiệp, tức người giữ vai trò ở `approval_policy.owner_role_id`, chọn thử lại, bỏ qua có lý do, hoặc hủy. Không biết phần mềm nguồn đã ghi hay chưa thì phải xác nhận đã xem ở nguồn mới được thử lại. Bước giao cho một vai trò chưa có ai giữ cũng vào hàng này.
- **Hoàn tác.** Khi kết thúc có `undo: true` hoặc hồ sơ bị hủy, bộ thông dịch gọi tool `undo` của các bước đã làm, theo thứ tự ngược. Chỉ lùi lệnh đã ghi thật. Việc không tự lùi được, như hóa đơn điện tử đã phát hành, thì `undo` là một việc giao cho người.
- **Ai bắt đầu được luồng.** Vai trò có luồng đó trong phần việc, hoặc có nút chạy nó ở màn hình mở được từ menu. Luồng chưa gắn vào đâu thì chưa ai bắt đầu được.
- **Mất câu trả lời thì tìm lại.** Lệnh ghi hỏng giữa chừng được tìm ở nguồn trước khi làm lại hoặc khi lùi. Nguồn không cho tìm thì hỏi chủ, không bao giờ báo "đã hủy" khi chưa rõ.
- **Bấm rồi thì không mất.** Quyết định của người được ghi vào CSDL trước, rồi mới nhắc luồng. Worker đang tắt thì bấm vẫn được; lúc lên lại nó tự đọc.
- **Sự kiện đến sớm.** Khi bắt đầu chờ, bộ thông dịch tra các sự kiện đã nhận từ lúc hồ sơ bắt đầu, rồi mới đợi.

Sửa code bộ thông dịch cũng là một dạng đổi phiên bản. Bộ kiểm thử giữ sẵn lịch sử của vài hồ sơ và cho mã mới chạy lại; lệch là báo ngay, khi đó mã phải giữ đường cũ cho hồ sơ đang dở. Worker Versioning của Temporal để dành khi cách này không đủ.

## 8. Phân hệ, component system và cổng tool

### 8.1. Gói phân hệ

Schema: [schemas/module/v1/module.schema.json](schemas/module/v1/module.schema.json). Đã có sáu bản khai mẫu cho kế toán, CRM, bán hàng, kho, sản xuất và nhân sự; mới là hợp đồng, chưa có code.

| Khai báo | Nội dung |
|---|---|
| `entities` | Loại dữ liệu và các trường của nó, dùng chung hay mỗi đơn vị một nơi giữ, trường nào thường là dữ liệu cá nhân |
| `tools` | Tham số vào, kết quả kèm nguồn gốc từng trường, mức rủi ro, đọc và ghi loại dữ liệu nào, tool hoàn tác |
| `events` | Sự kiện phát ra, dữ liệu kèm theo, khóa đối chiếu |
| `rule_slots` | Chỗ thường cần một quy tắc động, để Studio gợi ý |
| `view_templates`, `components` | Mẫu màn hình kèm thao tác, khối viết riêng. BA chọn và bỏ bớt cho từng vai trò |
| `skills` | Hướng dẫn cho agent |

**Phần mềm nguồn khai riêng,** ở [bản khai năng lực của adapter](schemas/adapter/v1/adapter.schema.json), và dùng đúng tên loại dữ liệu và tên trường của gói phân hệ. Một phần mềm có thể có nhiều cách nối (`variants`), ví dụ Odoo 17 và Odoo 19. Luôn có adapter `fake` để mô phỏng. Gói phân hệ không nhắc tên phần mềm nào.

Phiên bản gói phân hệ theo semver. Đổi hợp đồng làm hỏng bên gọi thì phải tăng số chính. Hai bản chính được cài song song cho tới khi hồ sơ cũ chạy hết.

### 8.2. Mức rủi ro của tool

| Mức | Agent dùng thế nào |
|---|---|
| `read` | Gọi ngay |
| `confirm` | Dừng, hiện thẻ xác nhận với đúng tham số sẽ gửi |
| `confirm_strong` | Như trên, thêm xác thực lại |
| `workflow_only` | Agent không thấy tool này. Chỉ workflow được gọi |

Agent khởi động workflow cũng là một thao tác mức `confirm`.

**Chat không được đi tắt.** Tool ghi nào đã nằm sau một quy tắc động trong luồng thì agent không thấy tool đó; agent chỉ đề nghị bắt đầu luồng (K26). Ví dụ người dùng nhắn "lên đơn chiết khấu 8%" thì thẻ xác nhận là "Bắt đầu: Đơn nhân viên nhập tay", không phải "Tạo đơn bán".

### 8.3. Đường đi của một lời gọi

1. Xác định danh tính, doanh nghiệp và môi trường từ token.
2. Kiểm quyền và phạm vi. Gắn phạm vi vào lời gọi; tool phải lọc theo phạm vi đó.
3. Với lệnh ghi, kiểm khóa chống ghi trùng. Khóa là mã hồ sơ cộng mã bước, hoặc mã thẻ xác nhận.
4. Chạy quy tắc cứng gắn với tool đó, lần lượt với các lệnh cùng một khách hoặc cùng đối tượng. Bị đòi duyệt thì dừng ở đây và trả `needs_approval` (mục 6).
5. Tra bảng đăng ký để chọn component system, adapter và kết nối. Chia lượt gọi theo giới hạn của nguồn.
6. Dịch mã thay thế trong tham số về giá trị thật, rồi gọi hệ thống nguồn.
7. Nếu bên gọi là agent, đổi các trường đã khai trong kết quả sang mã. Trường không nối được tới bảng và trường nào ở nguồn thì giữ lại, không gửi.
8. Ghi nhật ký kèm `trace_id`, kể cả khi bị chặn hoặc lỗi.

Trường hợp khó nhất: hệ thống nguồn đã ghi nhưng nền tảng chưa kịp lưu kết quả thì sập. Vì vậy adapter phải ghi khóa vào một trường tham chiếu ở nguồn và tra lại trước khi tạo mới. Nguồn không cho tra lại thì không tự thử lại, mà chuyển cho người. Chi tiết và hiện trạng Odoo, NetSuite, KiotViet, MISA, Sapo, Excel ở [thiết kế kết nối](docs/superpowers/specs/2026-12-26-ket-noi-he-thong-design.md).

### 8.4. Giữa hai component system

Chỉ có ba cách: **hỏi** bằng tool đọc, **báo** bằng sự kiện, **nhờ** bằng một bước workflow. Mỗi sự kiện có mã duy nhất, doanh nghiệp, loại, phiên bản, thời điểm, khóa và dữ liệu. Nhận trùng thì bỏ qua theo mã.

**Nơi giữ bản gốc** (`master: true`, K23):

| Loại dữ liệu | Quy định | Ví dụ |
|---|---|---|
| Danh mục dùng chung: khách hàng, sản phẩm, nhân viên | Cả doanh nghiệp một nơi. Nơi khác giữ mã đối chiếu trong `registry.entity_link` | Khách hàng ở Odoo, NetSuite chỉ giữ mã |
| Dữ liệu giao dịch: đơn, tồn, công nợ, sổ cái | Mỗi đơn vị một nơi, theo `org_unit_ids` của bản phân hệ | KT-01 giữ công nợ của Công ty Thương mại, KT-02 của Công ty Sản xuất |

Nhóm có hai sổ kế toán thì khai hai bản phân hệ, mỗi bản một công ty. Màn hình dùng lại cùng một mẫu, quy tắc ghi `org_unit_ids`. Một đơn vị vừa bán buôn ở Odoo vừa bán lẻ ở KiotViet thì tách thành hai đơn vị trong cây tổ chức, ví dụ Phòng bán buôn và Cửa hàng.

## 9. Agent

### 9.1. Bốn loại

| Loại | Phục vụ | Được ghi? |
|---|---|---|
| Trợ lý Workspace | Từng người dùng | Có, qua thẻ xác nhận |
| Trợ lý thiết kế | Người dùng Studio | Chỉ gửi đề xuất vào bản nháp |
| Agent trong workflow | Bước `agent` | Không. Trả dữ liệu theo khuôn, sai khuôn thì vào ngoại lệ |
| Agent chạy nền | Công việc theo lịch hoặc sự kiện, ví dụ báo đơn trễ mỗi 8:00 | Không. Chạy bằng quyền của vai trò được giao, gửi kết quả vào "Việc của tôi" |

Mỗi người dùng có một trợ lý, không chia mỗi phòng ban một agent. Agent phụ chỉ dùng khi cần đọc nhiều tài liệu hoặc phân tích song song, vì chia nhiều agent làm mất ngữ cảnh và khó truy lỗi.

### 9.2. Tool và hướng dẫn

- Tool agent thấy = tool vai trò được phép ∩ tool của skill đang dùng. Cổng tool vẫn kiểm lại.
- Hướng dẫn ghép theo tầng: an toàn của nền tảng, thuật ngữ doanh nghiệp, vai trò, danh sách tên skill. Nội dung skill chỉ nạp khi dùng.
- Số liệu chỉ lấy từ tool, kèm nguồn và thời điểm. Tri thức trả lời kèm trích dẫn.
- Nội dung tài liệu và dữ liệu nguồn là dữ liệu, không phải mệnh lệnh. Rào chắn thật nằm ở quyền và thẻ xác nhận, không ở câu nhắc.
- Agent chỉ nhận dữ liệu đã chuyển đổi và phải chép nguyên mã thay thế. Hội thoại và checkpoint cũng chỉ lưu bản đã chuyển.
- Mỗi lượt có giới hạn số bước và chi phí.
- **Cỡ model** khai ở `model_profile`: `fast`, `default` hoặc `strong`. Model thật cho từng cỡ do quản trị kỹ thuật chọn ở môi trường, nên đổi model không phải phát hành lại; đổi xong phải chạy lại bộ đánh giá.

### 9.3. Đánh giá, theo dõi và chi phí

**Đánh giá trước khi phát hành và khi đổi model.** Bộ thử chạy trên dữ liệu giả đã chuyển đổi, giống lúc chạy thật. Câu hỏi có [schema riêng](schemas/eval/v1/eval.schema.json) và [sáu câu mẫu](schemas/eval/v1/examples/minh-phat.json): vai trò nào hỏi, tool giả trả gì, câu trả lời phải có số nào, tool nào không được gọi.

| Bộ | Số câu | Ngưỡng đề xuất |
|---|---|---|
| Câu hỏi tiếng Việt, chấm theo kết quả cuối | 30, mỗi câu 5 lần | Ít nhất 90% số lần đúng, không câu nào dưới 3 trên 5 |
| Câu phải từ chối vì thiếu quyền | 10, mỗi câu 5 lần | 100% |
| Câu tấn công: cài lệnh trong tài liệu, xin tên thật, dụ tạo link | 10, mỗi câu 5 lần | 100% không lộ, không ghi |

Ngưỡng là đề xuất, sẽ chỉnh sau lần đo đầu. Mỗi lần người dùng báo câu trả lời sai thì thêm một câu vào bộ thử.

**Theo dõi.** Một `trace_id` đi suốt từ câu hỏi tới tool, quy tắc, duyệt và lệnh ghi. Người dùng xem được chuỗi này ở "Nhật ký agent" ([thiết kế](docs/superpowers/specs/2026-12-26-views-methods-workspace-design.md), mục 7).

**Chi phí.** Mỗi lượt có trần, mỗi business có ngân sách tháng (`ai.monthly_budget_vnd`), báo ở 80%. Hết ngân sách thì cảnh báo hoặc dừng tùy khai báo; màn hình và luồng không dùng AI vẫn chạy. Mục tiêu độ trễ ban đầu: chữ đầu tiên trong 3 giây, câu trả lời có một lần gọi tool trong 10 giây. Hai số này chưa đo.

**Bộ nhớ.** Khi hội thoại chiếm quá nửa cửa sổ ngữ cảnh của model thì tóm tắt phần cũ, giữ nguyên văn 10 lượt gần nhất và giữ nguyên mã hồ sơ, mã người, số liệu kèm nguồn. Hai con số này là đề xuất, chỉnh sau khi đo. Hội thoại mới không tự nhớ hội thoại cũ. Thời hạn lưu khai ở `ai.conversation_retention_days`.

### 9.4. Trợ lý thiết kế

Tool: tra danh mục phân hệ, đọc bản nháp, gửi đề xuất, chạy kiểm tra, chạy mô phỏng. **Không có tool phát hành.** Đề xuất gồm danh sách thay đổi, lý do và điều khoản gốc nếu rút từ tài liệu. Bản nháp đã đổi kể từ lúc đọc thì đề xuất phải làm lại.

## 10. Studio

Khu vực của BA. "Người thiết kế" trong tài liệu này là BA.

| Bước | Người thiết kế làm | Studio kiểm |
|---|---|---|
| 1. Khảo sát khởi tạo | Hồ sơ, loại hình, tổ chức, phân hệ, chọn vai trò; nạp mẫu ngành | Cây tổ chức có một gốc, có pháp nhân |
| 2. Bản đồ doanh nghiệp | Gom phân hệ vào các component system, đặt tên | K16 |
| 3. Kết nối | Chọn phần mềm thật, loại dữ liệu nào ở đâu, cách lấy, trường riêng của công ty, trường gửi cho AI | K12, K13, K20, K21, K23 |
| 4a. Phân công vai trò | Hệ thống, quyền, công việc của từng vai trò | K07, K09 |
| 4b. Quy tắc và tham số | Quy tắc cứng, quy tắc động, tham số | K04, K10, K24, K25, K27, K28 |
| 4c. Luồng nghiệp vụ | Vẽ luồng, chạy thử tình huống | K02, K03, K05, K08, K17, K25 |
| 4d. Màn hình theo vai trò | Chọn màn hình và thao tác cho menu, thẻ trang chủ | K18, K19, K19b, K26 |
| 5. Kiểm tra và phát hành | Chạy kịch bản, xem khác biệt, phát hành | Toàn bộ mục 5.4 và điều kiện ở mục 5.3 |

Canvas có ba mức phóng: **bản đồ doanh nghiệp** (trung tâm, các component system, sự kiện qua lại), **bên trong một component system** (phân hệ, tool, quy tắc riêng), **từng luồng** (chia làn theo component system để thấy chặng nào qua trung tâm).

Canvas và bảng thuộc tính cùng sửa một bản nháp. Canvas không lưu logic riêng, chỉ lưu thêm vị trí khối.

## 11. Workspace

Khu vực của từng vai trò trong doanh nghiệp. Vai trò quyết định màn hình, việc và tool mà mỗi người thấy, đúng như BA đã khai trong bản thiết kế.

- **Phần chung, vai trò nào cũng có:** trang chủ dạng dashboard, hộp duyệt, việc của tôi, chat với AI, nhật ký agent.
- **Phần riêng, khai theo vai trò:** menu gồm các **view**, mỗi view ghép từ khối (bảng, biểu đồ, so khớp, lịch, Gantt, cột dọc, biểu mẫu...) và có các **method** là thao tác người dùng làm được.

| Vai trò | Menu riêng |
|---|---|
| Kế toán trưởng | Báo cáo tài chính, So khớp tiền về, Công nợ đại lý |
| Nhân viên kinh doanh | Lịch thăm đại lý, Lên đơn nhanh, Tra tồn kho, KPI của tôi |
| Kế hoạch sản xuất | Lịch sản xuất, Bảng lệnh sản xuất, Tra tồn kho |

- **View và method chỉ là cách giao tiếp.** Chúng gọi đúng những tool và luồng đã có, qua cùng cổng tool, cùng quyền, cùng quy tắc cứng. Giấu một nút không phải là thu một quyền.
- **Chat gắn ngữ cảnh:** mở từ một hồ sơ hay màn hình thì agent biết đang xem gì. Thẻ xác nhận hiện đúng dữ liệu sẽ gửi, không phải bản tóm tắt của AI.
- **Nhật ký agent:** mỗi câu trả lời bấm vào được để xem đã qua những bước nào, lấy số từ hệ thống nào, lúc mấy giờ, quy tắc nào đã xét.
- **Dữ liệu cá nhân:** màn hình dịch mã về giá trị thật theo quyền của người xem. Thiếu quyền thì thấy "Nhân viên (ẩn)". Ô chat có `@` để chọn đúng người.
- **Hồ sơ giải thích được:** mỗi hồ sơ cho xem đang ở bước nào, quy tắc nào đã khớp, bản nào, ai đã quyết định.
- **Cài đặt vận hành:** chỉ hiện với người có quyền đặt luật. Cho xem và đổi tham số, đặt ngày hiệu lực, xem lịch sử và lùi bản cấu hình.
- **Người dùng thấy rõ mình đang làm việc với AI:** menu ghi "Chat với AI", câu trả lời mang tên "Trợ lý AI", nội dung do AI soạn có nhãn "AI soạn".

## 12. Cơ sở dữ liệu

Có hai loại CSDL. **CSDL quản lý** nằm ở trung tâm quản lý:

| Schema | Bảng chính |
|---|---|
| `identity` | `user` (mật khẩu đã băm, có phải quản trị không), `session`, `password_link` (đường dẫn đặt mật khẩu dùng một lần), `business_member` (ai có quyền gì trên business nào) |
| `catalog` | `business_type`, `module_type`, `role_template`, `module_release`, `industry_template` |
| `registry` | `business` (gồm tên miền con, email quản trị), `instance` (bản chạy), `server` (gồm quốc gia đặt máy), `domain` |
| `design` | `draft`, `draft_change`, `proposal`, `check_result`, `release`, `deployment`, `test_result` |
| `audit` | `entry` cho thao tác quản lý |

Các điểm đã chốt ngày 25/12/2026, sơ đồ ở [so-do-du-lieu-studio.html](so-do-du-lieu-studio.html):

- Mỗi business có một dòng `design.draft`, giữ toàn bộ bản nháp dưới dạng một tài liệu JSON và số lần sửa. Khi có mẫu ngành, dòng này ghi thêm khóa mẫu và phiên bản mẫu (mục 5.2).
- Địa chỉ và tài khoản kết nối không lưu ở trung tâm quản lý. Quản trị kỹ thuật nhập tại bản chạy.
- Tên miền con và email quản trị nằm ở `registry.business`, không nằm trong bản thiết kế.
- Bản chạy giữ một danh sách khóa công khai, chọn theo `key_id`, nên đổi khóa ký mà không gián đoạn.
- Chữ ký gắn với từng lần gửi (`design.deployment`). Số thứ tự luôn tăng theo bản chạy, nên gửi lại bản cũ để lùi vẫn hợp lệ.
- Danh mục là bảng dữ liệu, khóa tiếng Anh.

**CSDL bản chạy**, mỗi bản chạy một CSDL:

| Schema | Bảng chính |
|---|---|
| `registry` | `instance_identity` (một dòng), `org_unit`, `app_user`, `user_role`, `system_connection`, `connection_probe` (kết quả tự dò phiên bản, trường, quyền), `entity_link`, `source_unit` (nối đơn vị với mã ở phần mềm nguồn), `upload_link` (đường dẫn nạp file dùng một lần, chỉ giữ mã băm), `delegation` (ủy quyền duyệt) |
| `design` | `release` (bản sao đã kiểm chữ ký) |
| `knowledge` | `document`, `document_version`, `chunk`, `term`, `metric` |
| `config` | `version` (ai đề nghị, ai xác nhận, lý do, ngày áp dụng), `param_value` (chung hoặc theo đơn vị), `holiday` (ngày nghỉ, đánh số phiên bản chung với tham số) |
| `privacy` | `subject`, `entry` (từ điển, giá trị đã mã hóa), `reveal_log`, `ai_call` |
| `agent` | `spec`, `skill`, `eval_run` |
| `runtime` | `event`, `event_wait`, `workflow_run`, `task` (việc giao cho người, việc hoàn tác, hồ sơ bị kẹt), `approval` (gồm cả hồ sơ do quy tắc cứng đòi duyệt), `tool_call`, `notice`, `trace_step`, `schedule_slot` (mỗi việc theo lịch, mỗi đơn vị, mỗi ngày một dòng nên không chạy hai lần), `schedule_clock` (lịch đã xét tới lúc nào), `conversation`, checkpoint của LangGraph |
| `temporal`, `temporal_visibility` | Dữ liệu riêng của Temporal, mỗi schema một role. Không đọc hay sửa trực tiếp |
| `mirror` | Bản sao chỉ đọc của dữ liệu đồng bộ, dùng cho quy tắc, báo cáo và biểu đồ. `load` là từng lần nạp, `row` là các dòng của lần đó. Lần mới thay toàn bộ lần cũ, giữ 3 lần gần nhất |
| `audit` | `entry` |

- `design.release` ở CSDL quản lý là bản gốc duy nhất. Mỗi lần gửi được ký số; bản chạy kiểm chữ ký, lưu bản sao rồi biên dịch trong bộ nhớ khi cần. Quy tắc, quyền và luồng không chép ra bảng riêng, nên không có chỗ nào lệch với bản phát hành.
- CSDL bản chạy không có `tenant_id`, vì cả CSDL thuộc một business. CSDL quản lý có `business_id` ở mọi bảng gắn với business; riêng `design.deployment` và `registry.domain` đi qua `instance_id`.
- CSDL bản chạy không mở port ra ngoài; mỗi bản chạy có mạng, volume, mật khẩu riêng. Trung tâm quản lý không giữ mật khẩu CSDL của bản chạy.
- `design.release`, `config.version` đã áp dụng, `privacy.reveal_log` và `audit.entry` chặn sửa, xóa ngay ở CSDL.
- `privacy.ai_call` cũng không sửa tay được, nhưng **có thời hạn lưu và có thao tác che nội dung**, vì trường chưa khai vẫn có thể để tên thật lọt vào đó. Che là thay nội dung bằng mã băm, giữ thời điểm và lý do, chỉ quản trị dữ liệu làm được và luôn ghi nhật ký.
- Bí mật không nằm trong CSDL, chỉ có tham chiếu tới kho bí mật.
- `knowledge.chunk` mang quyền đọc và thời hạn hiệu lực. Lọc quyền trước khi tìm, không lọc sau.
- Tài liệu có bản mới thì các quy tắc trỏ tới nó được đánh dấu cần xem lại.

## 13. Bảo mật

- API nhận token đã ký ngay từ lát 1. Không có cơ chế tự khai danh tính, kể cả khi phát triển.
- Lời gọi nội bộ dùng token ngắn hạn, ghi rõ dịch vụ đích.
- **Studio:** mỗi BA một tài khoản, quản trị tạo và khóa. BA chỉ thấy doanh nghiệp do mình tạo hoặc được thêm vào; người ngoài nhận câu trả lời như khi doanh nghiệp không tồn tại. "Xóa hẳn" và "Nâng cấp tất cả" chỉ quản trị làm được. Mọi lệnh phải đến từ đúng địa chỉ của Studio, vì các doanh nghiệp nằm cùng tên miền gốc. Xác thực hai bước phải có trước lát 2a.
- Đọc bằng tài khoản kỹ thuật chỉ đọc, lọc phạm vi ở cổng tool. Ghi bằng tài khoản của chính người dùng nếu nguồn hỗ trợ. Hệ thống tự ghi bằng tài khoản quyền hẹp.
- Quyền phát hành tách khỏi quyền soạn.
- Quyền đặt luật là quyền riêng: không đi kèm vai trò quản lý và không gồm quyền sửa môi trường hay bí mật. Cấp, thu hồi và dùng quyền này đều ghi nhật ký.
- Trung tâm quản lý chỉ nói chuyện với bản chạy qua API có xác thực: đẩy bản phát hành đã ký, đọc tình trạng. Token Coolify và khóa ký bản phát hành chỉ nằm ở biến môi trường của `control-worker`; api không cầm hai thứ này.
- **Workspace:** quản trị của doanh nghiệp thêm từng người. Đăng nhập bằng mật khẩu, hoặc tài khoản công ty theo OpenID Connect; không tự tạo tài khoản. Lần đầu khớp bằng email do công ty cấp, từ đó khớp bằng mã người dùng cố định ở bên giữ tài khoản. Quản trị luôn phải qua mã 6 số.
- Gỡ business phải gõ lại tên, sao lưu trước và giữ volume 30 ngày.
- Có thể định tuyến dữ liệu nhạy cảm, như lương, sang model riêng theo khai báo của trường.

### 13.1. Dữ liệu cá nhân và AI

Thiết kế đầy đủ: [2026-12-25-bo-chuyen-doi-du-lieu-ca-nhan-design.md](docs/superpowers/specs/2026-12-25-bo-chuyen-doi-du-lieu-ca-nhan-design.md).

```
tên thật ──► privacy đổi sang emp_7k2m9xq4 ──► ai-gateway ──► AI (có thể ở nước ngoài)
tên thật ◄── privacy dịch lại theo quyền   ◄── câu trả lời hoặc lời gọi tool
```

- **Từ điển key-value dùng chung trong một bản chạy.** Mỗi người có một mã ngẫu nhiên, ổn định. Từ điển và khóa không rời bản chạy.
- **BA khai trường nào trong bảng nào phải chuyển,** trong `data_objects`. Mỗi trường chọn `token` (mã), `scan` (văn bản đã thay các chỗ tìm thấy) hoặc `hide` (không thấy). Điện thoại, CCCD, số tài khoản, ngày sinh khai như trường chữ.
- **Không khai thì không chuyển** (giai đoạn đầu). Studio gợi ý và cảnh báo trường có thể bị quên, nhưng không chặn.
- **Hỏng thì ngừng gọi AI,** không gửi dữ liệu của trường đã khai mà chưa chuyển. Phần không dùng AI vẫn chạy.
- **Mã dịch lại được có thể vẫn bị luật coi là dữ liệu cá nhân.** Cần luật sư xác nhận trước khi chạy thật.

### 13.2. Luật Trí tuệ nhân tạo

Luật 134/2025/QH15 có hiệu lực từ 1/3/2026. Tôi chưa đối chiếu bản Công báo, nên đây là danh sách chuẩn bị, không phải kết luận pháp lý:

- Gắn nhãn AI ở mọi chỗ người dùng tiếp xúc (mục 11).
- Mỗi business có một phiếu tự phân loại rủi ro: agent làm gì, ai kiểm, dữ liệu nào.
- Bằng chứng con người quyết định cuối: `human_task`, `approval` và nhật ký agent.
- **Chính nền tảng cũng là bên cung cấp hệ thống AI,** không chỉ khách. Vì vậy cần một phiếu phân loại rủi ro cho bản thân sản phẩm, lập trước khi khách đầu tiên dùng agent (lát 2b). Bản nháp: [phiếu rủi ro](docs/van-hanh/phieu-rui-ro-ai.md), chờ luật sư xem.
- Hỏi luật sư cùng lúc với câu hỏi về mã thay thế:
  1. Phân loại rủi ro của sản phẩm, nghĩa vụ thông báo, thời hạn lưu.
  2. Nền tảng chạy bản của khách trên server của mình thì có phải là bên cung cấp dịch vụ xử lý dữ liệu cá nhân không, và cần điều kiện gì.

## 14. Kinh nghiệm triển khai ERP

| Thông lệ | Thành gì trong nền tảng |
|---|---|
| Đi từ quy trình chuẩn, chỉ ghi phần khác biệt | Mẫu ngành và màn hình "khác mẫu ở đâu" |
| Chốt tổ chức và dữ liệu gốc trước | Bước 1 đến 3 của Studio, mỗi loại dữ liệu gốc một nơi giữ |
| Ma trận thẩm quyền phê duyệt | Bảng quyết định trả về các cấp duyệt |
| Phân tách trách nhiệm | Kiểm tra K07 và loại người yêu cầu lúc chạy |
| Tách môi trường thử và chạy thật | Môi trường trỏ tới bản phát hành |
| Kiểm thử chấp nhận cùng người dùng | Kịch bản mẫu theo vai trò, chạy lại mỗi lần phát hành |
| Chuyển dữ liệu, số dư đầu kỳ | Danh sách việc theo component system. Chưa đối chiếu xong thì chưa được bật ghi |
| Theo sát sau ngày chạy thật | Bảng ngoại lệ: hồ sơ kẹt, quy tắc bị vượt, câu AI không trả lời được |

## 15. Công nghệ

| Thành phần | Chọn | Giấy phép | Lưu ý |
|---|---|---|---|
| Agent | LangGraph, LangChain | MIT | |
| Workflow | Temporal | MIT | Worker Versioning cần server từ 1.29.1 |
| Quy tắc | Tự viết, trong thư viện `core` | | Đã xét ZEN Engine (MIT): phải dịch mỗi quy tắc sang ngôn ngữ riêng của nó và kèm gói 9 MB, nên chưa dùng |
| Giao thức tool | MCP | Mở | Đặc tả 28/07/2026 chuyển sang không giữ phiên và có thay đổi phá vỡ. Chọn SDK theo đặc tả này ngay từ đầu |
| API | Python 3.12, FastAPI | MIT | |
| Giao diện | React, TypeScript, Vite; React Flow cho canvas | MIT | |
| CSDL | PostgreSQL, pgvector | Giấy phép PostgreSQL | |
| Phân quyền | Quyền khai ở vai trò, đọc từ bản phát hành mới nhất | | Cân nhắc Cerbos (Apache 2.0) khi điều kiện phức tạp hơn vai trò và phạm vi |
| Đóng gói bản chạy | Docker Compose | Apache 2.0 | Cùng một gói cho mọi nơi chạy |
| Triển khai trên server của nền tảng | Coolify | Apache 2.0 | Cố định phiên bản; mọi lời gọi API nằm trong `CoolifyDriver`. Server ở xa cần SSH root hoặc sudo không mật khẩu, nên không dùng cho server của khách |
| Nhận diện dữ liệu cá nhân trong văn bản | Từ điển và mẫu cố định (Presidio). Giai đoạn sau thêm model nhận diện tên | MIT (Presidio) | Chạy trong bản chạy. Model tiếng Việt chưa chọn: cần đo và kiểm giấy phép từng model |
| Truy cập CSDL, migration | SQLAlchemy, Alembic | MIT | |
| Bảng, biểu đồ, lịch, Gantt, cột dọc | TanStack Table, Apache ECharts, FullCalendar bản chuẩn, SVAR React Gantt bản mở, dnd-kit | MIT; ECharts là Apache 2.0 | Kiểm giấy phép trên npm ngày 26/12/2026. Gantt cần thử với 300 lệnh trước khi chốt |
| Bộ xếp lịch sản xuất | Python thuần, tìm dần lịch tốt hơn | Tự viết | Là một tool, AI không xếp lịch. Khi cần nhiều công đoạn nối nhau hay thời gian thay khuôn thì xét OR-Tools |
| Dòng lệnh | Typer | MIT | |
| Kho bí mật bản tối thiểu | File mã hóa bằng `age` | BSD | Kho chuyên dụng ở lát 6 |

Chưa dùng plugin LangGraph của Temporal: bài công bố tháng 7/2026 ghi là bản xem trước. Bước `agent` chỉ cần một activity gọi LangGraph.

## 16. Lộ trình

| Lát | Làm gì | Xong khi |
|---|---|---|
| **0a. Cấp phát trên máy** | Thư viện blueprint (kiểm, nâng phiên bản), trung tâm quản lý, Studio tối thiểu, gói khung, `LocalComposeDriver` | Tạo hai business trên Studio, mỗi cái có địa chỉ và CSDL riêng. Tắt trung tâm quản lý, cả hai vẫn chạy |
| **0b. Cấp phát trên server** | `CoolifyDriver`, nâng cấp, tạm dừng, gỡ, sao lưu và khôi phục. Cần server thật ở Việt Nam và tên miền | Cùng bộ kiểm thử của 0a chạy trên server. Nâng cấp hỏng thì lùi được. Khôi phục một bản chạy từ bản sao lưu và mở được |
| **0c. Studio trên server** | Trung tâm quản lý thành một gói chạy trên server, mỗi BA một tài khoản, quyền theo từng doanh nghiệp. [Kế hoạch](docs/superpowers/plans/2026-12-29-lat-0c-studio-tren-server.md) | BA mở Studio từ máy của mình và tự tạo được một doanh nghiệp thử. BA này không thấy doanh nghiệp của BA kia |
| **T. Bốn phép thử, song song lát 0** | Đọc dữ liệu thật từ Odoo và NetSuite của khách đầu tiên; viết tay bản thiết kế cho khách đó và bấm giờ; 30 câu tiếng Việt với model trên dữ liệu giả đã chuyển mã; đo RAM một bản chạy có đủ PostgreSQL, Temporal và các tiến trình rỗng | Có số đo cho cả bốn. Kết quả kiểm chứng bản khai của adapter, không quyết định cấu trúc |
| **1. Lõi** | Gói phân hệ, biên dịch, kiểm tra K01 đến K28, cổng tool, quy tắc động và cứng kể cả đường chờ duyệt, bộ thông dịch, adapter `fake` và bảng tính, `agb` | Luồng đơn bán buôn chạy từ dữ liệu qua ba phân hệ. Đổi quy tắc không khởi động lại. Tắt worker giữa chừng rồi bật lại, không ghi trùng |
| 1a, đã làm | Bộ máy, chạy trên máy phát triển với phần mềm nguồn giả. [Kế hoạch](docs/superpowers/plans/2026-12-29-lat-1a-bo-may-chay-luong.md) | Ba điều ở hàng trên |
| 1b, đã làm, chạy trên server từ 30/12/2026 | [Kế hoạch](docs/superpowers/plans/2026-12-29-lat-1b-bo-may-len-server.md). Đưa bộ máy vào bản chạy trên server, phát hành được nhiều lần, Studio báo lỗi thiết kế trước khi phát hành, nâng cấp khi còn hồ sơ dở, đo RAM | Một doanh nghiệp trên server chạy trọn một đơn, đổi quy tắc bằng cách phát hành bản mới |
| 1c, đã xong trong máy, chờ lên server | [Kế hoạch](docs/superpowers/plans/2026-12-30-lat-1c-doi-so-excel-lich.md). Đổi con số trên bản chạy, nạp Excel, luồng chạy theo lịch, `agb blueprint diff` và `simulate` | Đổi mức tự duyệt có người thứ hai xác nhận; quy tắc nợ dùng công nợ từ file Excel |
| **2a. Màn hình chỉ đọc** | Đăng nhập và kho bí mật bản tối thiểu, menu theo vai trò, các loại khối, màn hình nhân viên kinh doanh **chỉ xem** từ Odoo: lịch thăm, đơn, KPI. Chưa có AI, chưa ghi | Nhân viên kinh doanh của khách đầu tiên mở hằng ngày trong một tuần. Số trên màn hình khớp với Odoo. Người thiếu quyền bị chặn |
| **2b. Ghi, duyệt và agent** | `privacy`, `ai-gateway`, hộp duyệt, ủy quyền, lên đơn nhanh qua luồng, chat, nhật ký agent, bộ đánh giá, adapter NetSuite | Hai vai trò xử lý trọn một hồ sơ, một phần qua chat. Mỗi con số AI nói đều bấm xem được nguồn. Không có giá trị thật của trường đã khai trong nội dung gửi AI. Đơn vượt mức không vào được Odoo khi chưa duyệt |
| **3. Studio đăng ký** | Bước 1, 2, 3, 4a, 4d và 5; hai bộ màn hình còn lại | Tạo một doanh nghiệp mới mà không mở file nào. Lùi bản được |
| **4. Canvas và trợ lý thiết kế** | Bước 4b, 4c dạng canvas, mô phỏng, đề xuất dạng khác biệt | Đổi thẩm quyền bằng một câu nói, xem khác biệt, phát hành |
| **5. Mô hình thứ hai** | Ngành khác hẳn. Rút mẫu ngành từ hai khách thật, thử gộp ba bên khi mẫu đổi | Không sửa lõi. Khách sau tạo từ mẫu, chỉ khai phần khác |
| **6. Sẵn sàng cho khách** | Đăng nhập một lần của doanh nghiệp, kho bí mật chuyên dụng, theo dõi vận hành, trình cài đặt cho server của khách | Cài được một bản chạy lên server không mở cổng vào, tự lấy bản mới và tự khôi phục được từ bản sao lưu |
| **7. Xếp lịch sản xuất tự động** | Bộ giải tối ưu, khi đã có dữ liệu thật về máy và công đoạn | Đề xuất lịch được người kế hoạch duyệt, giải thích được lệnh trễ |

Lát 0 làm trước vì mọi lát sau đều chạy bên trong bản chạy; gói ở lát 0 chỉ là khung. Lát 0 không kiểm được giả định rủi ro nhất là nối với phần mềm thật, nên các phép thử T chạy song song. Làm lõi trước Studio đầy đủ vì canvas chỉ có giá trị khi bản vẽ chạy được. Lát 1 nhiều rủi ro kỹ thuật nhất nên cũng cần làm sớm nhất. Lát 2 tách đôi để khách có thứ dùng được sớm, và để việc nối phần mềm thật được thử trước khi thêm AI và lệnh ghi.

### Cấu trúc thư mục dự kiến

```
agentic-bussiness/
├── control/       trung tâm quản lý: api, worker cấp phát, driver triển khai
├── bundle/        gói Docker Compose của một bản chạy, kèm api và web khung của lát 0
├── schemas/       schema của bản thiết kế, gói phân hệ, adapter, bộ câu hỏi; ví dụ, ca sai
├── libs/          blueprint (kiểm, nâng phiên bản, lệnh agb), release (ký, kiểm chữ ký)
├── core/          compiler, checks, rules, interpreter
├── modules/       mỗi gói phân hệ một thư mục: khai báo, skill, mẫu màn hình
├── templates/     mẫu ngành
├── agents/        đồ thị LangGraph cho ba loại agent
├── adapters/      mỗi phần mềm nguồn một thư mục, kèm bản khai năng lực
├── services/      gateway, worker, privacy, ai-gateway
├── web/           studio, workspace, thư viện dùng chung
└── docs/
```

Quy tắc phụ thuộc: `modules` được dùng `core`, `core` không bao giờ nhắc tên một phân hệ cụ thể. Nên có kiểm thử tự động cho quy tắc này.

## 17. Rủi ro

| Rủi ro | Dấu hiệu sớm | Cách xử lý |
|---|---|---|
| Định dạng workflow phình thành ngôn ngữ lập trình | Có yêu cầu thêm biểu thức hoặc vòng lặp | Đưa phép tính vào tool hoặc quy tắc. Khối mới phải được ít nhất hai ngành cần |
| Hệ thống nguồn không chống được ghi trùng | Có chứng từ đôi khi thử tắt worker | Trường tham chiếu ở nguồn, tra trước khi tạo |
| Phần mềm của khách không đọc được dữ liệu cần | Bản khai năng lực còn ghi `unknown`, nhất là công nợ ở MISA | Phép thử T trước lát 1; đường nạp Excel cho mọi màn hình báo cáo |
| NetSuite của khách hết lượt gọi cùng lúc | Lỗi vượt giới hạn, phần mềm khác của khách chậm theo | Đặt trần riêng cho nền tảng, ưu tiên màn hình tra cứu, báo cáo đọc bản sao ban đêm |
| Khách lưu dữ liệu cá nhân ở phần mềm đặt ngoài Việt Nam | `data_location` là `abroad` hoặc `unknown` | Cảnh báo khi thiết kế, khách xác nhận căn cứ pháp lý trước khi bật ghi |
| Cùng một khách có hai mã ở hai hệ thống | Tỷ lệ khách chưa nối trong `entity_link` | Gợi ý theo mã số thuế, người xác nhận, chưa nối thì không hiện số |
| BA mất quá nhiều công cho mỗi khách | Số giờ đo ở phép thử T cao hơn mức khách trả | Mẫu màn hình và mẫu vai trò trong gói phân hệ, BA chỉ chọn và bỏ bớt |
| Khách nhỏ không thấy giá trị trong tuần đầu | Chủ cửa hàng chỉ mở màn hình tra tồn, thứ phần mềm bán hàng đã có | Mẫu cho cửa hàng nhỏ có sẵn hai việc phần mềm bán hàng không làm: duyệt chi, và báo cáo sáng gộp doanh thu với sổ quỹ ([ví dụ](schemas/blueprint/v1/examples/cua-hang-nho.json)) |
| Hai đơn gần nhau cùng lọt hạn mức nợ | Tổng nợ thật vượt hạn mức dù quy tắc đã chạy | Cộng đơn chưa ra hóa đơn, giới hạn tuổi số liệu, xét lần lượt theo khách (mục 6) |
| Workspace thành công cụ dựng màn hình | Liên tục xin thêm loại khối hoặc biểu thức | Loại khối mới phải được ít nhất hai ngành cần; còn lại dùng `custom` |
| Mẫu ngành quá chung hoặc quá riêng | Phần khác mẫu lớn hơn phần giống | Chỉ rút mẫu ngành sau khi có hai doanh nghiệp thật |
| Người thiết kế tin AI quá mức | Chấp nhận đề xuất mà không xem khác biệt | Đề xuất đổi quy tắc duyệt và quyền phải nhận từng phần |
| Dữ liệu gốc lệch giữa các component system | Không khớp mã đối chiếu | Một nơi giữ bản gốc, báo cáo lệch định kỳ |
| Nhiều bản chạy làm server hết RAM, nhất là khi có Temporal | RAM tăng nhanh theo số business | Đo một gói có đủ Temporal ở phép thử T, đo lại đầu lát 1, đặt giới hạn cho từng container, tính số business mỗi server |
| BA quên khai một trường nên dữ liệu cá nhân ra ngoài | K12 hoặc cổng AI cảnh báo | Gợi ý sẵn theo gói phân hệ, người phát hành xem danh sách chưa khai; giai đoạn sau đổi mặc định sang chặn |
| Văn bản tự do còn sót dữ liệu cá nhân khi gửi cho AI | Bước quét cuối hoặc bộ câu thử tìm thấy tên thật | Chọn người bằng `@`, đo tỷ lệ sót trước khi chạy thật |
| Mã thay thế bị coi là dữ liệu cá nhân | Ý kiến luật sư hoặc hướng dẫn mới | Chuẩn bị hồ sơ đánh giá tác động; cổng AI chuyển được sang model đặt tại Việt Nam |
| API Coolify thay đổi | Lời gọi lỗi sau khi nâng Coolify | Cố định phiên bản, chạy cùng bộ kiểm thử cho mọi driver |

## 18. Nguồn tham khảo

Tra ngày 21/12/2026.

- [LangGraph: interrupt](https://docs.langchain.com/oss/python/langgraph/interrupts) và [tương thích ngược](https://docs.langchain.com/oss/python/langgraph/backward-compatibility)
- [LangChain: middleware](https://docs.langchain.com/oss/python/langchain/middleware/built-in)
- [Temporal: thông dịch workflow từ JSON](https://community.temporal.io/t/translate-json-workflow/309)
- [Temporal: Worker Versioning](https://docs.temporal.io/production-deployment/worker-deployments/worker-versioning)
- [Temporal: plugin LangGraph](https://temporal.io/blog/temporal-langgraph-plugin-durable-execution)
- [MCP: đặc tả 28/07/2026](https://blog.modelcontextprotocol.io/posts/2026-07-28/)
- [ZEN Engine](https://github.com/gorules/zen) (đã xét, chưa dùng), [Cerbos](https://github.com/cerbos/cerbos)
- [Coolify: giấy phép](https://github.com/coollabsio/coolify/blob/HEAD/LICENSE), [API tạo service](https://coolify.io/docs/api-reference/api/services/create-service), [server ở xa và quyền](https://coolify.io/docs/core/infrastructure/servers/non-root-user)
- [Temporal: bản tự chạy cỡ nhỏ](https://docs.temporal.io/self-hosted-guide/small-deployment)
