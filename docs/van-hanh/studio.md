# Studio trên server

Trung tâm quản lý (trang Studio, api, worker, Temporal, database, sao lưu) là một gói Docker Compose: [deploy/studio/compose.yaml](../../deploy/studio/compose.yaml). BA vào bằng trình duyệt, không cần cài gì. Máy của người phát triển tắt thì Studio vẫn chạy.

BA dùng Studio thế nào thì xem [lat-1b.md](lat-1b.md) và [lat-1c.md](lat-1c.md). Bản chạy của khách không nằm trong gói này. Chúng do Coolify giữ, xem [coolify.md](coolify.md), hoặc nằm trên server của chính khách, xem [server-cua-khach.md](server-cua-khach.md). Gói này hỏng thì bản chạy của khách vẫn hoạt động, chỉ là chưa tạo, nâng cấp hay sao lưu theo lệnh được.

Mọi lệnh chạy **trên server**, trong thư mục cài, ví dụ `/opt/agentic-studio`. Các chỗ `<…>` thay bằng giá trị của bạn.

## Tài khoản

| Việc | Cách làm |
|---|---|
| Thêm người | Studio → Tài khoản → Thêm người. Chép đường dẫn, gửi qua chat |
| Quên mật khẩu | Studio → Tài khoản → Đường dẫn mới. Đường dẫn cũ hết tác dụng |
| Người nghỉ việc | Studio → Tài khoản → Khóa. Người đó bị thoát ngay |
| Cho một BA vào doanh nghiệp của người khác | Trang của doanh nghiệp → Người tham gia → Thêm |

Đường dẫn đặt mật khẩu dùng một lần, hết hạn sau 72 giờ. **Ai có đường dẫn là đặt được mật khẩu**, nên gửi riêng cho đúng người, không gửi vào nhóm.

BA chỉ thấy doanh nghiệp do mình tạo hoặc được thêm vào. Quản trị thấy tất cả, và là người duy nhất xóa hẳn được dữ liệu hay nâng cấp tất cả.

Gõ sai mật khẩu 5 lần thì phải đợi 15 phút. Không đợi được thì khởi động lại api: `docker compose restart studio-api`.

**Không còn quản trị nào vào được** thì tạo đường dẫn từ server. Lệnh này cũng mở khóa tài khoản và cấp quyền quản trị:

```bash
docker compose exec studio-api python -m control.users invite <email> --name "<tên>" --admin
```

`python -m control.users list` in mọi tài khoản, `disable <email>` khóa một người.

### Xác thực hai bước cho Studio

Từ 0.7.0, Studio hỏi thêm mã 6 số sau mật khẩu, **nếu** `.env` có `STUDIO_SECRET_KEY`. Trung tâm cài mới thì có sẵn. Trung tâm nâng từ bản cũ thì phần này tắt, đến khi bật.

Bật lên thì **mọi tài khoản phải cài ứng dụng xác thực ở lần đăng nhập kế tiếp**, nên báo trước cho cả đội. Trên server:

```bash
cd /opt/agentic-studio
grep -q '^STUDIO_SECRET_KEY=.' .env || echo "STUDIO_SECRET_KEY=$(openssl rand -base64 32)" >> .env
docker compose up -d --wait studio-api
```

Cất `.env` mới vào nơi giữ mật khẩu. Mất khóa này thì ai cũng phải cài lại ứng dụng xác thực, ngoài ra không mất gì.

Người mất điện thoại: cấp **Đường dẫn mới** ở trang Tài khoản. Đặt lại mật khẩu xong thì được cài lại ứng dụng.

## Cài lần đầu

Cần có: Docker Compose, Traefik đang chạy, Coolify đã chuẩn bị theo [coolify.md](coolify.md) và token của nó, tên miền của Studio trỏ về server.

```bash
install -d -m 700 /opt/agentic-studio && cd /opt/agentic-studio
umask 077
KHO=ghcr.io/scviethq/agentic-bussiness BAN=<phiên bản>
curl -fsSo compose.yaml https://raw.githubusercontent.com/scviethq/agentic-bussiness/v$BAN/deploy/studio/compose.yaml
docker run --rm $KHO/control-api:$BAN python -m control.new_env --image-prefix $KHO \
  --origin https://<tên miền của Studio> --default-server <khóa server> \
  --proxy-network <mạng> --proxy-entrypoint <entrypoint> --proxy-cert-resolver <resolver> > .env
```

**Chỉ sinh `.env` một lần.** Chạy lại là có khóa ký và mật khẩu database khác.

Ghi token Coolify vào `coolify.env`, để token không nằm trong lịch sử terminal. Dán token rồi Enter:

```bash
read -rs TOKEN && echo "COOLIFY_TOKEN_<KHÓA SERVER VIẾT HOA>=$TOKEN" > coolify.env; unset TOKEN
```

Rồi chạy, khai server, bỏ server "Máy này" có sẵn, và tạo quản trị đầu tiên:

```bash
docker compose up -d --wait
docker compose exec studio-api python -m control.servers add <khóa server> --name "<tên hiển thị>" --driver coolify \
  --country VN --base-domain <tên miền của bản chạy> --image-prefix $KHO --coolify-url http://coolify:8080 \
  --coolify-server-uuid <mã server> --coolify-project-uuid <mã dự án> --coolify-environment production \
  --proxy-network <mạng> --proxy-entrypoint <entrypoint> --proxy-cert-resolver <resolver>
docker compose exec studio-api python -m control.servers remove local
docker compose exec studio-api python -m control.users invite <email> --name "<tên>" --admin
```

### Hai file phải giữ thêm một bản ở nơi khác

`.env` và `coolify.env`, cất vào nơi giữ mật khẩu. **Mất khóa ký trong `.env` thì không gửi được bản phát hành mới tới các doanh nghiệp đang chạy.** Ai có khóa này và vào được server thì gửi được cấu hình vào mọi bản chạy.

## Nâng cấp trung tâm

1. Đẩy tag phiên bản mới lên GitHub, chờ đóng gói xong. Trung tâm và bản chạy luôn cùng một số phiên bản.
2. Sửa `STUDIO_VERSION` trong `.env`. Phiên bản mới có đổi `compose.yaml` thì tải lại file đó như lúc cài.
3. `docker compose up -d --wait`. Studio mất khoảng nửa phút không mở được. Việc đang chạy dở tự làm tiếp.
4. Trên Studio, nút Nâng cấp của các doanh nghiệp sẽ bật lên. Bản chạy của khách không tự đổi.

Từ 0.4.0, mỗi bản chạy cần khoảng 370 MB thay vì 120 MB. Xem RAM còn trống của server trước khi bấm Nâng cấp tất cả.

Lên 0.20.0 nên tải lại `compose.yaml` để nhận được tin báo ra ngoài, xem [theo-doi.md](theo-doi.md#nhận-tin-ra-ngoài). Không tải lại thì trang Vận hành vẫn đủ.

Lên 0.19.0 phải tải lại `compose.yaml`: api cần thêm khóa công khai để đưa cho server của khách. Không tải lại thì không cài được server của khách.

Lên 0.18.0 nên tải lại `compose.yaml` để đổi được model của OpenAI và Gemini; không tải lại thì vẫn chạy với model mặc định.

Lên 0.16.0 phải tải lại `compose.yaml`: có thêm dịch vụ `studio-ai`, tốn tối đa 192 MB RAM.

Trước khi lên 0.5.0, xem [lat-1c.md](lat-1c.md#trước-khi-nâng-lên-050): Docker trên server phải từ bản 25.

**Lùi lại:** ghi số cũ vào `STUDIO_VERSION` rồi chạy lại bước 3. Database giữ nguyên ở bản mới, và bản liền trước vẫn chạy được trên đó.

## Trợ lý thiết kế và khóa AI

`studio-ai` là dịch vụ duy nhất của Studio gọi ra nhà cung cấp AI và là nơi duy nhất giữ khóa. Chưa có khóa thì AI giả trả lời, không gọi ra ngoài.

- **Chọn bên trả lời:** Anthropic, OpenAI hoặc Google Gemini (từ 0.18.0). Mỗi bên giữ một khóa riêng, đổi qua lại không phải dán lại. Khóa vừa lưu là bên được dùng ngay.
- **Nhập, đổi, bỏ khóa:** đăng nhập bằng tài khoản quản trị, vào **Tài khoản**, phần **Trợ lý thiết kế**, chọn một bên rồi dán khóa. Khóa được thử ngay khi lưu và không xem lại được. Bỏ khóa của bên đang dùng thì AI giả trả lời, không tự chuyển sang bên khác. Khóa không nằm trong bản sao lưu, dựng lại server thì nhập lại.
- **Mức tiền:** 20.000 đồng một câu, 1.000.000 đồng một tháng cho cả Studio. Đổi bằng biến `ASSIST_MAX_COST_VND` và `ASSIST_MONTH_VND` trong `.env`. Tiền là số ước lượng, một câu có thể vượt mức một lượt hỏi.
- **Gemini phải dùng khóa của tài khoản trả tiền.** Với khóa miễn phí, Google được dùng nội dung gửi tới để cải tiến sản phẩm của họ.
- **Đổi model:** biến `AI_MODEL_STRONG` (Anthropic), `AI_OPENAI_STRONG`, `AI_GEMINI_STRONG` trong `.env`, dạng `model:mức-suy-nghĩ`. Mặc định là `claude-opus-5-6:high`, `gpt-6.2-sol:high`, `gemini-4-carbon:high`.
- **Khóa này khác khóa của từng doanh nghiệp.** Khóa của doanh nghiệp nhập ở Workspace của họ, hiện chỉ nhận Anthropic.
- Có khóa thì câu hỏi của BA và nội dung bản thiết kế được gửi ra nước ngoài. Điện thoại, số căn cước, email được che; tên người thì không.

## Doanh nghiệp trên server của khách

Từ 0.19.0. Lúc tạo doanh nghiệp chọn **Server của khách**, rồi lấy lệnh cài ở trang doanh nghiệp và gửi cho bộ phận kỹ thuật của họ kèm [hướng dẫn](server-cua-khach.md).

- Lệnh cài dùng một lần, trong 24 giờ. Lấy lệnh mới thì lệnh cũ hết tác dụng.
- Server mất kết nối thì các nút thao tác bị từ chối và báo lý do. Nhân viên của khách vẫn làm việc được.
- Xem ở khung **Server của khách**: lần kết nối gần nhất, phiên bản trạm, ổ đĩa, RAM, lần sao lưu đầy đủ gần nhất và lỗi nếu có.
- Studio hỏng thì khách không bị ảnh hưởng. **Mất khóa ký trong `.env` thì phải cài lại từng server của khách.**

## Sao lưu và khôi phục

Database của trung tâm được sao lưu mỗi ngày, giữ 7 bản. Trong đó có danh sách doanh nghiệp, bản nháp, bản phát hành, tài khoản và nhật ký. Dữ liệu của khách nằm ở bản sao lưu của từng bản chạy.

```bash
docker compose exec studio-backup backup.sh now     # sao lưu ngay
docker compose exec studio-backup backup.sh list    # các bản đang có
```

**Bản sao lưu nằm cùng server với database. Server hỏng là mất cả hai.** Phải có bản sao ở nơi khác tại Việt Nam trước lát 2a.

Khôi phục, thay `<file>` bằng một tên trong danh sách:

```bash
docker compose stop studio-web studio-api studio-worker
docker compose exec studio-backup backup.sh now truoc-khi-khoi-phuc
docker compose exec studio-backup createdb control_moi
docker compose exec studio-backup sh -c 'gunzip -c /backups/<file> | psql -q -1 -v ON_ERROR_STOP=1 -d control_moi'
docker compose exec studio-backup psql -d postgres \
  -c 'ALTER DATABASE control RENAME TO control_cu' -c 'ALTER DATABASE control_moi RENAME TO control'
docker compose up -d --wait
```

Mở Studio kiểm lại. Đúng rồi thì mới xóa bản cũ: `docker compose exec studio-backup dropdb control_cu`.

Doanh nghiệp tạo sau thời điểm sao lưu sẽ không còn trong danh sách, dù bản chạy của nó vẫn còn trên Coolify.

## Đổi token Coolify

Tạo token mới trên Coolify, ghi lại `coolify.env` như lúc cài (có nhiều server thì chỉ sửa đúng dòng của server đó), rồi `docker compose up -d --wait studio-worker`. Xong mới xóa token cũ.

## Xem log

```bash
docker compose ps
docker compose logs --tail 100 studio-api        # đăng nhập, lỗi trên trang
docker compose logs --tail 100 studio-worker     # tạo, nâng cấp, gỡ bản chạy
```

| Thấy gì | Làm gì |
|---|---|
| Studio báo "Lệnh không đến từ trang Studio" | `STUDIO_ORIGIN` trong `.env` khác địa chỉ trên trình duyệt |
| "Đang…" mãi không xong | `docker compose ps`: `studio-worker` và `studio-temporal` phải đang chạy. `docker compose up -d --wait` rồi chờ khoảng hai phút |
| "Worker chưa có biến môi trường COOLIFY_TOKEN_…" | Thiếu dòng đó trong `coolify.env`. Thêm vào, chạy lại worker, bấm Thử lại |
| Trang trả 502 | api đang khởi động, hoặc hỏng: xem log `studio-api` |

## RAM

Đo ngày 29/12/2026 trên server thật, lúc rảnh: database 143 MB, worker 108 MB, api 106 MB, Temporal 98 MB, web 10 MB, sao lưu dưới 1 MB. **Tổng khoảng 466 MB**, mức trần cộng lại khoảng 1,9 GB. Bản thân Coolify cần thêm khoảng 460 MB.
