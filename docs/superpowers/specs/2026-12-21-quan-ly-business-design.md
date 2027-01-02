# Hệ thống quản lý business: khai báo xong thì có bản chạy riêng

| | |
|---|---|
| Ngày | 21/12/2026, sửa 27/12/2026 |
| Phạm vi | Lát 0: trung tâm quản lý, cấp phát bản chạy. Các phần khác xem [thiết kế chi tiết](../../../thiet-ke-chi-tiet.md) |
| Trạng thái | Đã chốt. Lát 0a xong ngày 27/12/2026. Lát 0b ([kế hoạch](../plans/2026-12-27-lat-0b-van-hanh-va-coolify.md)): phần A chạy trên máy đã xong cùng ngày, phần B trên server chờ chuẩn bị |

## Context

Bạn muốn bắt đầu bằng hệ thống quản lý: tạo từng business riêng, khai báo xong thì đẩy ra một bản chạy có cổng riêng và DB riêng.

**Kết quả cần có:** tạo một business trên giao diện, bấm phát hành, vài phút sau mở được địa chỉ riêng của nó, chạy trên DB riêng.

### Bạn đã chọn
- Bản chạy đặt được ở cả server của bạn lẫn server của khách.
- Một gói chung, hai đường triển khai. Làm đường Coolify trước, trình cài đặt cho khách làm sau.

### Mình đề xuất, bạn sửa được
- "Cổng riêng" là tên miền con riêng. Số port do hệ thống tự cấp, chỉ thấy khi chạy trên máy phát triển.
- Mỗi môi trường (thử, chạy thật) là một bản chạy riêng. Bản thử chỉ tạo khi cần.
- Temporal nằm trong từng gói, vì lịch sử workflow chứa dữ liệu nghiệp vụ.
- Thêm **lát 0** trước lát 1 của lộ trình cũ. Gói ở lát 0 chỉ là khung, lõi được lắp vào ở lát 1.

## Các cách đã cân nhắc

| Cách | Kết luận |
|---|---|
| **A. Một gói Compose; Coolify cho server của bạn, trình cài đặt cho server của khách** | **Chọn.** Không giữ quyền root của khách, cả hai nơi chạy cùng một gói |
| B. Coolify SSH vào cả server của khách | Loại. Cần root hoặc sudo không mật khẩu; trung tâm bị xâm nhập thì mọi khách bị ảnh hưởng |
| C. Kubernetes và Helm | Loại lúc này. Vận hành nặng, khách cũng phải có cụm. Xem lại khi một server không đủ |

## Thiết kế

```
TRUNG TÂM (một bản)                         BẢN CHẠY (mỗi business một bản)
web Studio ─► api ─► CSDL trung tâm         web Workspace ─► api ─► PostgreSQL riêng
               │                              lát 1 thêm: gateway, worker, Temporal
               └► worker cấp phát ─► Driver ─► Coolify | Compose tại máy | trạm trên server của khách
```

### Dữ liệu nằm ở đâu

| Nơi | Schema |
|---|---|
| Trung tâm | `identity`, `catalog`, `registry` (business, bản chạy, server, tên miền), `design` (nháp, bản phát hành, lần gửi), `audit` cho thao tác quản lý |
| Bản chạy | Lát 0 chỉ có `registry` (dòng định danh) và `design` (bản sao bản phát hành). Các schema còn lại thêm từ lát 1 |

Danh sách bảng đầy đủ ở [thiết kế chi tiết mục 12](../../../thiet-ke-chi-tiet.md).

- Trung tâm không đọc DB của bản chạy. Nó chỉ nhận tình trạng, phiên bản và lỗi.
- Bản phát hành được ký, bản chạy kiểm chữ ký rồi lưu bản sao. Trung tâm tắt thì business vẫn chạy.
- DB bản chạy bỏ `tenant_id`, thay bằng một dòng định danh. CSDL trung tâm dùng `business_id`.

### Trạng thái một bản chạy

`nháp → đang tạo → đang chạy → đang nâng cấp → tạm dừng → đã gỡ`, cùng trạng thái `lỗi` có lý do và nút thử lại. Trong code: `draft`, `provisioning`, `running`, `upgrading`, `paused`, `removed`, `error`.

Cấp phát là một workflow Temporal ở trung tâm. Các bước:
1. Giữ tên miền con.
2. Sinh bí mật.
3. Tạo dịch vụ.
4. Chờ DB sẵn sàng và chạy migration.
5. Nạp bản phát hành.
6. Kiểm tra sức khỏe.

Mỗi bước chạy lại được mà không tạo trùng.

### Driver triển khai

Một giao diện chung: `create`, `upgrade`, `stop`, `destroy`, `status`, `backup`, `restore`. Lát 0a chỉ làm `create`, `status`, `destroy`; phần còn lại ở lát 0b.

| Driver | Dùng khi | Lát |
|---|---|---|
| `LocalComposeDriver` | Phát triển trên máy Mac và chạy kiểm thử, tự cấp port | 0a |
| `CoolifyDriver` | Server của bạn, qua `POST /services` với `docker_compose_raw` | 0b |
| `SiteDriver` và trạm `site-agent` | Server của khách. Trạm tự gọi ra trung tâm hỏi việc, không mở cổng vào. Xem [hướng dẫn](../../van-hanh/server-cua-khach.md) | 6a |

### Quy tắc an toàn
- PostgreSQL không mở port ra ngoài. Mỗi bản chạy có mạng, volume và mật khẩu riêng.
- Mật khẩu DB do driver tự sinh ở nơi đặt bản chạy, không đi qua trung tâm. Token Coolify nằm ở biến môi trường của worker.
- Gỡ business phải gõ lại tên. Hệ thống sao lưu trước, giữ volume và file mật khẩu của nó 30 ngày. Mất file mật khẩu thì volume còn cũng không mở được.
- Gói tự có tiến trình sao lưu để cả hai đường giống nhau. Nâng cấp luôn sao lưu trước. Migration phải tương thích với bản ứng dụng liền trước để lùi image được.

### Công nghệ
Python 3.12, FastAPI, React, TypeScript, Vite, PostgreSQL, Temporal. Thêm Coolify (Apache 2.0, đã kiểm tra), Docker Compose, SQLAlchemy và Alembic.

### Ngoài phạm vi lát 0
Khảo sát 6 bước, canvas, quy tắc, workflow nghiệp vụ, agent, thanh toán, trình cài đặt cho khách, tự động co giãn.

## Các bước thực hiện

1. **Khởi tạo và ghi thiết kế.** Xong.
2. **Sửa các tài liệu cũ cho khớp.** Xong.
3. **Lập kế hoạch chi tiết.** Xong, ở [kế hoạch lát 0](../plans/2026-12-22-lat-0-cap-phat.md).
4. **Gói khung** `bundle/`: `compose.yaml`, web và api tối thiểu, PostgreSQL, sao lưu, `/api/health`.
5. **Trung tâm** `control/`: CSDL, API quản lý business, `LocalComposeDriver`, workflow cấp phát.
6. **Studio tối thiểu** `web/studio/`: danh sách, tạo business (tên, tên miền con, email quản trị, loại hình, phân hệ), trang chi tiết có tiến độ và lỗi.
7. **`CoolifyDriver`.** Thử từng lời gọi API trên Coolify thật trước khi viết, vì mới xác nhận được `POST /services` qua tài liệu.
8. **Nâng cấp, tạm dừng, gỡ, khôi phục.**

Bước 4 đến 6 là lát 0a, đã xong ngày 27/12/2026. Bước 7 và 8 là lát 0b, vì từ lát 2a đã có dữ liệu thật của khách nên phải nâng cấp và khôi phục được trước đó. **Bước 7 cần bạn chuẩn bị:** một server Linux đã cài Coolify, một token API và một tên miền có bản ghi wildcard.

## Kiểm tra

| Kiểm tra | Đạt khi |
|---|---|
| Tạo hai business trên Studio | Hai địa chỉ, hai DB, hai mạng khác nhau |
| Ghi dữ liệu ở A, thử nối sang DB của B | Không thấy dữ liệu, không nối được |
| Tắt worker giữa lúc tạo rồi bật lại | Chạy tiếp, không có dịch vụ trùng |
| Tắt trung tâm | Cả hai business vẫn mở được |
| Nâng cấp A bằng image lỗi | A lùi về bản cũ, B không ảnh hưởng |
| Khôi phục A từ bản sao lưu | Dữ liệu khớp |
| Chạy cùng bộ kiểm thử với cả hai driver | Cùng kết quả |

## Rủi ro

| Rủi ro | Cách xử lý |
|---|---|
| Nhiều business làm server hết RAM, nhất là khi có Temporal | Đo RAM một gói có đủ Temporal ở phép thử T và đo lại đầu lát 1, đặt giới hạn cho từng container rồi tính số business mỗi server |
| API Coolify thay đổi | Cố định phiên bản Coolify, mọi lời gọi nằm trong một driver |
| Nâng cấp nhiều business cùng lúc bị lỗi | Nâng cấp một bản trước, đạt rồi mới tới nhóm còn lại |

## Bổ sung 22/12/2026

- **Doanh nghiệp nhiều công ty chạy trên một bản chạy.** Các công ty là các nhánh trong cây tổ chức (cây, nhóm hoặc thành phần riêng), kết nối được với nhau. Thiết kế chi tiết phần này làm sau.
- **Khởi tạo business là khảo sát 6 bước** (chốt 22/12/2026), làm ở lát 3. Lát 0 dùng form một trang (Task 7 của kế hoạch) để có business mà thử cấp phát; form này bỏ khi có khảo sát. Các bước hiện trên một thanh tiến trình nằm ngang:
  1. Hình thức kinh doanh: **chọn được nhiều mảng**. Gợi ý phân hệ là hợp của các mảng đã chọn.
  2. Quy mô và cơ cấu.
  3. Phân hệ.
  4. Cơ cấu tổ chức.
  5. Vai trò.
  6. Xem lại và chốt.

  Khảo sát **không gom phân hệ.** Khi chốt, mọi phân hệ nằm chung **một component system**, tên để trống và phải đặt trước khi phát hành (K16). Người dùng tự tách bằng kéo thả trên bản đồ; hệ thống không gợi ý và không tự đoán cách chia.
- **Component system** là một khối gồm các phân hệ do cùng một hệ thống quản lý. Khối chỉ mang tên đại diện do người dùng đặt; số 1, 2, 3 là thứ tự tạo khối. Phần mềm thật (NetSuite, Odoo, KiotViet, Excel…) và cách nối (`api`, `mcp`, `database`, `file`) chọn ở bước 3, Kết nối.
- **Kết quả của khảo sát là bản đồ doanh nghiệp dạng canvas,** chưa phải bản chạy. Bản đồ gồm khối cơ cấu tổ chức, khối Trung tâm và các khối component system. Trên bản đồ, người dùng thêm được component system mới và kéo thả phân hệ giữa các khối, vì một nền tảng có thể quản lý nhiều phân hệ (ví dụ Odoo quản lý cả kế toán). Các bước sau của Studio đi tiếp từ bản đồ này: 3. Kết nối, 4a. Phân công vai trò, 4b. Quy tắc và tham số, 4c. Luồng nghiệp vụ, 4d. Màn hình theo vai trò, 5. Kiểm tra và phát hành. Địa chỉ và tài khoản kết nối nhập tại bản chạy (sửa 25/12/2026).
- **Nền tảng không quản lý như ERP.** Nó định nghĩa workflow, schema giao tiếp và kết nối nhiều hệ thống, gần với mô hình iPaaS. Các component system không nối thẳng với nhau; mọi luồng đi qua Trung tâm.
- Mockup: https://claude.ai/artifact/4quoCtF1gPLvVYi1nsVv2u (mọi bước của Studio và bốn màn hình Workspace).
- **Phân hệ nhân bản được, mỗi bản có mã riêng** (22/12/2026).
  - **Mã** gồm tiền tố của loại phân hệ và số thứ tự hai chữ số: `CRM`, `BAN`, `MUA`, `KHO`, `SX`, `BHS`, `DA`, `KT`, `NS`, `TS`, ví dụ `BAN-01`, `BAN-02`. Mã do hệ thống cấp, không trùng trong một business.
  - **Tên gọi** tùy chọn do người dùng đặt, ví dụ "Bán lẻ", "Bán buôn".
  - Các bản cùng loại nằm được ở các component system khác nhau, và trao đổi dữ liệu được với nhau qua tool, sự kiện hoặc luồng. Nơi lấy từng loại dữ liệu khai ở bước 3, Kết nối.
  - Chỉ xoá được bản sao. Bản cuối cùng của một loại chỉ bỏ được ở bước Phân hệ của khảo sát.
  - **Ảnh hưởng tới lõi:** luồng và cổng tool gọi tới **bản** phân hệ bằng `module_instance_id`, ví dụ `inventory.reserve` trên `KHO-02`. Cổng tool tra từ bản phân hệ ra component system và adapter (`thiet-ke-chi-tiet.md` mục 7.3, 8.3).

## Bổ sung 25/12/2026

- **Đã chốt cấu trúc dữ liệu của trung tâm quản lý**, xem `thiet-ke-chi-tiet.md` mục 12. Bảng "Dữ liệu nằm ở đâu" ở trên có thêm `identity` và `catalog`.
- **Studio hiện chỉ dành cho BA của đội triển khai.** Quyền cấp theo từng business.
- **Server của bản chạy và bản sao lưu đặt tại Việt Nam**, vì dữ liệu cá nhân không được ra nước ngoài. Xem [thiết kế bộ chuyển đổi dữ liệu cá nhân](2026-12-25-bo-chuyen-doi-du-lieu-ca-nhan-design.md).
