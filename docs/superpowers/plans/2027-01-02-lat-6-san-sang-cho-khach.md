# Lát 6: sẵn sàng cho khách

**Mục tiêu:** cài được một doanh nghiệp lên server riêng của khách. Server đó không mở cổng nào ra Internet, tự lấy bản mới và tự khôi phục được từ bản sao lưu.

**Nguồn:** [thiết kế chi tiết, mục 16](../../../thiet-ke-chi-tiet.md), [quản lý business](../specs/2026-12-21-quan-ly-business-design.md).

| Phần | Nội dung | Phiên bản |
|---|---|---|
| **6a** | Cài lên server của khách, nâng cấp, sao lưu đầy đủ ra thư mục khách chọn, dựng lại trên máy mới | 0.19.0 |
| **6b** | Người của doanh nghiệp đăng nhập bằng tài khoản công ty (Google Workspace, Microsoft Entra, bên khác theo chuẩn OIDC) | 0.20.0 |
| **6c** | Theo dõi vận hành các bản chạy; quyết định về kho bí mật | 0.21.0 |

Kế hoạch chi tiết bên dưới là của 6a. 6b và 6c viết tiếp vào file này khi bắt đầu.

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
