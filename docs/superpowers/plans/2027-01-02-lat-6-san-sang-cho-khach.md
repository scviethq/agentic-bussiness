# Lát 6: sẵn sàng cho khách

**Mục tiêu:** cài được một doanh nghiệp lên server riêng của khách. Server đó không mở cổng nào ra Internet, tự lấy bản mới và tự khôi phục được từ bản sao lưu.

**Nguồn:** [thiết kế chi tiết, mục 16](../../../thiet-ke-chi-tiet.md), [quản lý business](../specs/2026-12-21-quan-ly-business-design.md).

| Phần | Nội dung | Phiên bản |
|---|---|---|
| **6a** | Cài lên server của khách, nâng cấp, sao lưu đầy đủ ra thư mục khách chọn, dựng lại trên máy mới | 0.19.0 |
| **6b** | Người của doanh nghiệp đăng nhập bằng tài khoản công ty (Google Workspace, Microsoft Entra, bên khác theo chuẩn OIDC) | 0.19.0, cùng bản với 6a |
| **6c** | Theo dõi vận hành các bản chạy; quyết định về kho bí mật | 0.20.0 |

Kế hoạch 6a ở ngay dưới, 6b ở [phần sau](#cách-làm-6b), 6c ở [cuối file](#cách-làm-6c).

## Cách làm 6a

```
server của khách                                        Studio
┌─────────────────────────────────────────────┐
│ trạm ── hỏi "có việc gì không", qua HTTPS ──────────► /api/site/…
│  │  ◄── việc đã ký bằng khóa phát hành ───────────── worker ghi việc vào sổ
│  └─ docker compose ─► bản chạy (gói như cũ)  │
│ cổng trang (Caddy) ─► Workspace              │◄── nhân viên, trong mạng công ty
└─────────────────────────────────────────────┘
```

- **Trạm** là một container nhỏ trên server của khách. Nó luôn là bên gọi ra, nên khách không phải mở cổng vào.
- Studio coi server của khách là một loại server nữa, cạnh `local` và `coolify`. Workflow tạo, nâng cấp, lùi bản, khôi phục giữ nguyên.
- Lời gọi tới bản chạy (sức khỏe, gửi bản phát hành, gửi lệnh) cũng đi nhờ trạm.

## Quyết định

1. **Trạm chỉ làm việc có chữ ký của worker.** Khóa ký không nằm ở api, nên chiếm được trang Studio hay CSDL vẫn không ra lệnh được cho server của khách. Mỗi việc ghi rõ server, có hạn 5 phút, và chỉ làm một lần.
2. **Trạm kiểm gói Compose trước khi chạy.** Chỉ nhận đúng các image của nền tảng, PostgreSQL và Temporal. Không nhận quyền đặc biệt, thư mục của máy, socket Docker hay mở cổng. Lý do: trạm cầm socket Docker, tức là có quyền như root.
3. **Mỗi server của khách một doanh nghiệp.** Địa chỉ trang do khách đặt trong mạng của họ.
4. **Lệnh cài có mã dùng một lần, hạn 24 giờ.** Studio chỉ giữ mã băm của mã cài và của khóa trạm.
5. **Chứng chỉ HTTPS có ba cách:** file của khách, tự cấp trong mạng nội bộ, hoặc để proxy của khách lo.
6. **Server mất kết nối thì báo ngay, không chờ.** Worker chỉ có bốn chỗ cho việc nặng; chờ một khách đang tắt máy sẽ chặn khách khác.
7. **Bản sao lưu đầy đủ** gồm CSDL, khóa của bản chạy và cấu hình, mã hóa bằng khóa khôi phục. Khóa này chỉ khách giữ, in ra một lần lúc cài. Mỗi ngày trạm ghi một file vào thư mục khách chọn, giữ 7 file.
8. **Khôi phục không cần Studio:** lệnh chạy ngay trên server của khách.
9. **Trạm không tự nâng chính nó.** Chạy lại lệnh cài là nâng trạm. Phần mềm của doanh nghiệp thì nâng từ Studio như cũ.

## Việc 1. Tách phần chạy Docker Compose thành thư viện

`libs/deploy` (`deploy_driver`): `base`, `local_compose`, `versions` chuyển từ `control`. Hành vi không đổi, test cũ qua hết.

## Việc 2. Sổ việc và loại server mới ở Studio

- Migration `0009_site`: `registry.server` nhận `driver = 'site'`, thêm `address`, `join_hash`, `join_expires_at`, `token_hash`, `seen_at`, `agent` (jsonb: phiên bản trạm, ổ đĩa, RAM). Bảng `registry.errand` (`id`, `server_key`, `signed`, `created_at`, `taken_at`, `beat_at`, `done_at`, `result`).
- `drivers/site.py`: `Desk.ask(kind, args, beat, timeout)`, `SiteDriver(DeployDriver)`, `SiteTransport(httpx.BaseTransport)`.
- `site_api.py`: `GET /api/site/install.sh`, `POST /api/site/join`, `POST /api/site/next` (chờ tới 25 giây), `POST /api/site/errands/{id}/beat`, `POST /api/site/errands/{id}/result`.
- Việc đã xong thì xóa khỏi sổ ngay khi worker đọc kết quả; việc bỏ dở xóa sau một ngày.

| Test | Chứng minh |
|---|---|
| Việc không ai nhận trong 60 giây | Báo "Server của khách không trả lời", việc bị rút khỏi sổ |
| Trạm nhận rồi mất liên lạc 5 phút | Báo mất kết nối giữa chừng |
| Kết quả hỏng loại `RestoreRefused`, `Untouched` | Worker nhận đúng loại lỗi đó |
| Trạm của server A xin hoặc trả việc của server B | 404 |
| Mã cài dùng lần hai, hoặc quá hạn | 403 |

## Việc 3. Trạm

`services/site-agent` (`site_agent`): vòng hỏi việc, kiểm chữ ký, kiểm gói, chạy việc, báo nhịp, trả kết quả. Lệnh: `join`, `run`, `status`, `backups`, `restore`, `export`, `import`.

| Test | Chứng minh |
|---|---|
| Sai khóa, sai server, quá 5 phút, gửi lại lần hai | Trạm từ chối, không chạm Docker |
| Gói có `privileged`, thư mục máy, `ports`, image lạ | Trạm từ chối và nói dòng nào |
| Mọi gói đã phát hành trong `bundle/` | Qua được phần kiểm |
| Trả kết quả lúc mất mạng | Thử lại tới khi gửi được |

## Việc 4. Màn hình Studio

Form tạo doanh nghiệp chọn nơi chạy. Trang doanh nghiệp có khung "Server của khách": lệnh cài, trạng thái kết nối, phiên bản trạm, ổ đĩa. Chưa cài hoặc đang mất kết nối thì các nút thao tác báo lý do ngay.

## Việc 5. Chạy thật trên Docker và tài liệu

- Một test đi cả đường qua trạm thật: tạo trên Studio, cài bằng lệnh, phát hành, nâng cấp hỏng rồi lùi, nâng cấp, khôi phục, xuất bản sao lưu đầy đủ, xóa sạch, dựng lại từ file, tạm dừng và chạy lại. Test này thay cho việc chạy `DriverContract` qua trạm.
- Hướng dẫn cho bộ phận kỹ thuật của khách: `docs/van-hanh/server-cua-khach.md`.

## Ngoài phạm vi 6a

Nhiều doanh nghiệp trên một server của khách, server không phải amd64, tự nâng trạm, Kubernetes.

---

## Cách làm 6b

Người của doanh nghiệp bấm **Đăng nhập bằng tài khoản công ty** ở Workspace, sang trang của Google, Microsoft hay hệ thống riêng của công ty, rồi quay lại là đã vào. Tài khoản Studio của đội BA không đổi.

```
trình duyệt ─► /api/sso/start ─► trang đăng nhập của công ty ─► /api/sso/callback ─► Workspace
                                                                   │
                                          api đổi mã lấy giấy tờ, kiểm chữ ký, tìm đúng tài khoản đã thêm
```

Chuẩn dùng là OpenID Connect, luồng mã ủy quyền có PKCE. Mỗi doanh nghiệp tự đăng ký ứng dụng ở bên của mình, nên nền tảng không cầm chung một khóa cho mọi khách.

## Quyết định 6b

1. **Không tự tạo tài khoản.** Quản trị phải thêm người trước, như hiện nay. Người lạ có email công ty vẫn không vào được, vì chưa ai giao vai trò cho họ.
2. **Lần đầu khớp bằng email, từ lần sau khớp bằng mã người dùng ở bên kia.** Nhờ vậy đổi email không mất tài khoản. Email cũ cấp cho người mới thì bị từ chối, tới khi quản trị bấm **Bỏ nối**.
3. **Chỉ tin email đã được bên kia xác nhận.**
   - Google: đòi `email_verified` và đúng tên miền công ty (`hd`). Ai cũng tạo được tài khoản Google cá nhân bằng một email ngoài Gmail, nên chỉ xem email là chưa đủ.
   - Microsoft: chỉ nhận một tenant, lấy `preferred_username`. Ô `email` của Microsoft có thể bị người dùng sửa nên không dùng. `preferred_username` cũng đổi được, nhưng chỉ do quản trị của tenant, và chỉ dùng cho lần khớp đầu.
   - Bên khác: từ chối khi `email_verified` là false.
4. **Quản trị vẫn phải nhập mã 6 số.** Workspace không biết chắc bên kia đã bắt xác thực hai bước chưa.
5. **Phiên vào bằng tài khoản công ty sống tối đa 12 giờ** (phiên mật khẩu: 7 ngày). Người nghỉ việc bị khóa ở công ty thì hôm sau không vào được nữa.
6. **Bắt buộc dùng tài khoản công ty** là một nút riêng, chỉ bật được khi đã có người đăng nhập thành công bằng cách này. Bật rồi thì mật khẩu chỉ còn dùng cho quản trị, để còn đường vào khi bên kia hỏng, và cho tài khoản thử.
7. **Khóa của ứng dụng** mã hóa như khóa kết nối, không xem lại được. Đổi bên, tenant hay mã ứng dụng thì mọi người được nối lại từ đầu.
8. **Không lưu token của bên kia.** Dùng xong là bỏ; Workspace không đọc thư, lịch hay danh bạ của ai.

## Việc 6b

| Việc | File |
|---|---|
| Migration `0011_sso`: bảng `registry.sso` (một dòng), `registry.sso_link` (người, mã ở bên kia), cột `login_session.sso` | `bundle/api/migrations` |
| Nói chuyện với bên kia: đọc cấu hình, tạo đường dẫn, đổi mã, kiểm giấy tờ | `libs/login/src/login/oidc.py` |
| Đường vào `/api/sso/*` và trang cấu hình của quản trị | `bundle/api/src/instance_api/sso_api.py` |
| Nút ở trang đăng nhập, trang **Đăng nhập công ty**, nút **Bỏ nối** | `web/workspace` |
| Hướng dẫn đăng ký ứng dụng ở Google và Microsoft | `docs/van-hanh/dang-nhap-cong-ty.md` |

| Test | Chứng minh |
|---|---|
| Sai chữ ký, sai bên phát, sai ứng dụng, quá hạn, sai `nonce`, thuật toán `none` hoặc `HS256` | Không vào được |
| Sai `state`, thiếu cookie, mở callback ở trình duyệt khác | Không vào được |
| Google cá nhân mang email công ty; Microsoft của tenant khác | Không vào được |
| Email chưa được thêm, tài khoản bị khóa, tài khoản thử | Không vào được, trang nói rõ phải hỏi ai |
| Email cũ cấp cho người mới | Không vào được tới khi bỏ nối |
| Quản trị vào bằng tài khoản công ty | Vẫn bị hỏi mã 6 số |
| Bật bắt buộc | Nhân viên gõ đúng mật khẩu vẫn bị từ chối; quản trị vẫn vào được |
| Bên kia trỏ vào mạng nội bộ trên server dùng chung | Bị chặn |
| Cả đường trên trình duyệt với một máy chủ OIDC giả | Vào tới trang chính |

## Ngoài phạm vi 6b

Tự tạo tài khoản theo nhóm ở công ty, SAML, SCIM, đăng xuất đồng loạt, tài khoản công ty cho Studio.

---

## Cách làm 6c

Hôm nay BA chỉ biết một doanh nghiệp hỏng khi có người gọi. Phần này để Studio tự hỏi từng doanh nghiệp năm phút một lần và nói ra chỗ cần xử lý.

- **Bản chạy tự xét mình.** Lệnh đã ký `watch.state` trả về danh sách vấn đề, mỗi cái một mã và vài con số. Không có tên khách, số tiền đơn hàng hay nội dung hồ sơ.
- **Worker của Studio đi hỏi**, vì chỉ worker có khóa ký. Kết quả lưu ở `registry.watch`, mỗi bản chạy một dòng.
- **Trang Vận hành** trên Studio: việc cần xử lý ở trên, mọi doanh nghiệp ở dưới. BA thấy doanh nghiệp của mình, quản trị thấy tất cả.
- **Báo ra ngoài**, nếu có khai `ALERT_WEBHOOK_URL`: một tin khi có vấn đề mới và một tin khi đã hết.

| Vấn đề | Khi nào |
|---|---|
| Không trả lời | Ba lần hỏi liền không được. Một lần thì có thể chỉ là đang khởi động lại |
| Bộ máy chạy luồng dừng | Worker của bản chạy không còn nhịp |
| Hồ sơ dừng vì lỗi | Có hồ sơ đang chờ người xử lý lỗi |
| Lịch không chạy | Có lần chạy theo lịch trễ quá 30 phút |
| Kết nối hỏng | Lần kiểm tra gần nhất của một phần mềm nguồn không đọc được |
| Sao lưu cũ | Bản sao lưu hằng ngày gần nhất quá 26 giờ |
| Sắp hết ổ đĩa | Server của khách còn dưới 5 GB |
| Ngân sách AI | Đã quá 80% |
| Đăng nhập công ty hỏng | Khóa ứng dụng không mở được, hoặc lần đăng nhập gần nhất bị bên kia từ chối vì khóa |

## Quyết định 6c

1. **Không dựng Prometheus, Grafana.** Hai thứ này cần thêm khoảng 500 MB RAM và một người biết đọc biểu đồ. Người dùng ở đây là BA, cần câu "doanh nghiệp nào hỏng gì, làm gì". Xem lại khi có trên 50 doanh nghiệp.
2. **Chưa dùng kho bí mật chuyên dụng (OpenBao, Vault).** Mỗi doanh nghiệp đã có khóa riêng, nằm ngoài CSDL và ngoài bản sao lưu. Một kho chung phải có người mở khóa mỗi lần server khởi động lại, và thành một điểm mà hỏng thì mọi doanh nghiệp dừng. Thứ còn thiếu là **đổi khóa**, nên làm phần đó: lệnh đổi khóa của một bản chạy, mã hóa lại mọi bí mật bằng khóa mới.
3. **Xem lại quyết định 2** khi khách đòi dùng kho sẵn có của họ, hoặc khi cần ghi nhật ký từng lần đọc bí mật.

