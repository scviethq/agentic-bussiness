# Chạy lát 0 trên máy

Tạo doanh nghiệp trên Studio, bấm Phát hành, và có một bản chạy riêng (web, api, bộ máy chạy luồng, database, sao lưu) trên chính máy này. Sau đó nâng cấp, tạm dừng, khôi phục và gỡ bản chạy đó bằng các nút trên trang của doanh nghiệp.

Sửa bản thiết kế, phát hành lại và chạy thử một đơn: xem [lat-1b.md](lat-1b.md). Chạy trên server thật thì xem [studio.md](studio.md) cho trung tâm và [coolify.md](coolify.md) cho bản chạy của khách.

Mọi lệnh dưới đây chạy từ thư mục gốc của kho.

## Cần có sẵn

Docker Desktop đang mở, `uv`, `pnpm`. Các port 55433, 7233, 8233, 8100, 5173 còn trống. Bản chạy dùng port trong khoảng 20000–20999.

## Chuẩn bị, chỉ làm một lần

```bash
uv sync
pnpm -C web/studio install
docker compose -f dev/compose.yaml up -d --wait
docker compose -f dev/compose.yaml exec -T postgres createdb -U dev control
bundle/build.sh 0.1.0
```

Lệnh cuối đóng gói phần mềm của bản chạy, phiên bản 0.1.0. Phải có gói này thì Phát hành mới chạy được.

Sinh khóa ký vào `.env.control` (git đã bỏ qua file này):

```bash
uv run python - > .env.control <<'PY'
from release_signing import generate_keypair
private, public = generate_keypair()
print(f"""DATABASE_URL=postgresql+psycopg://dev:dev@localhost:55433/control
STUDIO_ORIGIN=http://localhost:5173
SIGNING_PRIVATE_KEY={private}
SIGNING_PUBLIC_KEYS={public}
BUNDLE_VERSION=0.1.0""")
PY
chmod 600 .env.control
```

**Chỉ chạy lệnh này một lần.** Chạy lại sẽ thay khóa ký; xem mục "Đổi khóa ký".

| Biến | Ý nghĩa |
|---|---|
| `DATABASE_URL` | Database của trung tâm |
| `STUDIO_ORIGIN` | Địa chỉ mở Studio trên trình duyệt, đúng từng chữ. Khác đi thì mọi nút trên Studio đều bị từ chối |
| `BUNDLE_VERSION` | Phiên bản phần mềm dùng cho bản chạy mới và cho nút Nâng cấp. Chỉ đi tới: đặt số cũ hơn thì các bản chạy giữ nguyên |
| `SIGNING_PRIVATE_KEY` | Khóa ký bản phát hành. Ai có khóa này thì gửi được cấu hình vào mọi bản chạy |
| `SIGNING_PUBLIC_KEYS` | Các khóa công khai bản chạy tin, cách nhau bằng dấu phẩy |

## Chạy

Mở ba cửa sổ terminal. Ở hai cửa sổ đầu, nạp biến môi trường trước:

```bash
set -a; . ./.env.control; set +a
```

1. Trung tâm: `uv run alembic -c control/alembic.ini upgrade head`, rồi `uv run uvicorn --factory control.api:build_app --port 8100`
2. Worker: `uv run python -m control.worker`
3. Studio: `pnpm -C web/studio dev`

Lần đầu, tạo tài khoản quản trị cho mình rồi mở đường dẫn lệnh này in ra để đặt mật khẩu:

```bash
uv run python -m control.users invite <email của bạn> --name "<tên>" --admin
```

Từ lần sau, mở http://localhost:5173 và đăng nhập. Thêm người khác ở mục Tài khoản trên Studio. Tiến trình dựng xem ở http://localhost:8233.

Tắt cả ba cửa sổ thì các bản chạy vẫn hoạt động bình thường.

## Các nút trên trang doanh nghiệp

| Nút | Hiện khi | Việc xảy ra |
|---|---|---|
| Phát hành (ở phần Bản thiết kế) | Nháp, Đang chạy, Lỗi | Lần đầu dựng cả bản chạy. Các lần sau chỉ gửi bản thiết kế mới, không ai bị ngắt |
| Nâng cấp | Đang chạy, có bản mới | Sao lưu, đổi phần mềm, kiểm tra. Hỏng thì tự lùi về bản cũ |
| Tạm dừng | Đang chạy | Sao lưu rồi tắt. Khách không vào được cho tới khi bấm Chạy lại |
| Chạy lại | Tạm dừng | Bật lại với dữ liệu cũ. Địa chỉ có thể đổi nếu port cũ đã bị chương trình khác lấy |
| Khôi phục | Đang chạy, Lỗi | Chọn một bản sao lưu. Hệ thống sao lưu hiện tại trước, rồi mới thay dữ liệu. Đơn nhập sau bản đó thì mất, nhưng chứng từ đã ghi sang phần mềm nguồn vẫn còn: [việc phải làm](lat-1b.md#khôi-phục-khi-có-hồ-sơ-dở) |
| Gỡ | Nháp, Đang chạy, Tạm dừng, Lỗi | Sao lưu rồi gỡ phần mềm. Dữ liệu được giữ 30 ngày |
| Dựng lại | Đã gỡ | Chạy lại với dữ liệu cũ và bản phát hành cuối |
| Xóa hẳn (chỉ quản trị) | Đã gỡ, quá 30 ngày | Xóa cả dữ liệu lẫn bản sao lưu, **không lấy lại được** |

- Khôi phục, Gỡ và Xóa hẳn đều phải gõ lại tên doanh nghiệp.
- Mỗi bản chạy chỉ làm một việc một lúc. Trong lúc đó các nút đều tắt.
- Sao lưu hỏng thì việc dừng lại, bản chạy giữ nguyên, lý do hiện trên trang.
- Hết 30 ngày hệ thống không tự xóa. Phải có người bấm Xóa hẳn.
- Tên miền con của doanh nghiệp đã gỡ không cấp cho ai khác.

## Đưa một phiên bản mới lên

1. Đóng gói: `bundle/build.sh 0.2.0`. Một số phiên bản đã dùng thì không đóng gói lại; sửa thêm thì tăng số.
2. Sửa thành `BUNDLE_VERSION=0.2.0` trong `.env.control`, nạp lại biến môi trường rồi khởi động lại trung tâm.
3. Bấm Nâng cấp ở một doanh nghiệp, hoặc Nâng cấp tất cả ở trang danh sách (chỉ quản trị).

Nâng cấp tất cả làm lần lượt từng bản. Bản đầu danh sách là bản thử trước. Bản nào không nâng được thì cả đợt dừng ở đó, các bản sau giữ nguyên.

Lùi bản chỉ lùi phần mềm, không lùi dữ liệu, nên dữ liệu khách nhập trong lúc nâng cấp không mất. Đổi lại, thay đổi database trong một phiên bản phải để phiên bản liền trước còn chạy được.

**Migration đã đóng gói rồi thì không sửa, không bỏ**, kể cả khi phiên bản đó nâng cấp không được: database của khách có thể đã chạy qua nó. Muốn sửa thì thêm migration mới. Hệ thống từ chối và lùi lại nếu phiên bản mới thiếu một migration database đã chạy qua.

Giữ image của phiên bản đang chạy và phiên bản liền trước. Xóa mất thì không lùi được.

## Khi có lỗi

| Thấy gì | Làm gì |
|---|---|
| "Lỗi", lý do có `Chưa có image` | Chạy lệnh `bundle/build.sh` ghi trong lý do, bấm Thử lại |
| "Lỗi", lý do có `Cannot connect to the Docker daemon` | Mở Docker Desktop, bấm Thử lại |
| "Lỗi", lý do có `Ports are not available` | Bấm Thử lại, hệ thống cấp port khác |
| "Đang chạy", kèm lý do "đã lùi về…" | Bản chạy vẫn dùng được ở bản cũ. Sửa lỗi ghi trong lý do, đóng gói số phiên bản mới, nâng cấp lại |
| "Lỗi" sau khi nâng cấp, lý do có "lùi về… cũng không được" | Bấm Thử lại: hệ thống dựng lại bản cũ, dữ liệu còn nguyên. Vẫn lỗi thì bấm Khôi phục và chọn bản sao lưu ghi trong lý do |
| "Lỗi" sau khi khôi phục | Bấm Thử lại. Vẫn lỗi thì khôi phục về bản sao lưu ghi trong lý do |
| "Đang…" mãi không xong | Kiểm worker còn chạy không, và Temporal ở port 7233. Bật lại là tự chạy tiếp, trong khoảng hai phút |
| Trang bản chạy không mở được | `docker logs biz-<tên miền con>-live-api-1` |

## Sao lưu

Mỗi bản chạy tự sao lưu mỗi ngày và giữ 7 bản mới nhất. Bản sao lưu trước khi nâng cấp, tạm dừng, gỡ, khôi phục được đếm riêng: mỗi loại giữ 3 bản. Lần sao lưu hỏng thì ghi "sao lưu thất bại" vào log và không đụng tới bản cũ. Xem danh sách bằng nút Khôi phục. Sao lưu ngay:

```bash
docker exec biz-<tên miền con>-live-backup-1 backup.sh now
```

**Bản sao lưu nằm cùng máy với database. Máy hỏng là mất cả hai, nên chưa dùng cho dữ liệu thật.** Phải có bản sao ở nơi khác tại Việt Nam trước lát 2a.

**Đừng xóa `.runtime/instances/<dự án>/.env`.** Mật khẩu database chỉ có ở đó. Mất file này thì dữ liệu còn cũng không mở được.

## Server

Bản chạy đặt ở server nào do bảng `registry.server` quyết định. Mặc định có sẵn "Máy này". Xem và thêm server:

```bash
uv run python -m control.servers list
uv run python -m control.servers add <khóa> --name "<tên>" --driver local --country VN
```

Server đặt ngoài Việt Nam thì không phát hành được, vì dữ liệu cá nhân của khách phải ở trong nước.

## Đổi khóa ký

1. Sinh cặp khóa mới. Thêm khóa công khai mới vào `SIGNING_PUBLIC_KEYS`, giữ khóa cũ.
2. Đổi `SIGNING_PRIVATE_KEY` sang khóa mới, khởi động lại trung tâm và worker.
3. Ở từng doanh nghiệp, bấm Tạm dừng rồi Chạy lại. Bản chạy chỉ nhận danh sách khóa lúc được dựng; chưa làm bước này thì phát hành và chạy thử đều bị từ chối.
4. Mọi bản chạy đã qua bước 3 thì mới bỏ khóa công khai cũ.

## RAM của một bản chạy

Đo ngày 27/12/2026 trên máy Mac bằng `docker stats`, một bản chạy, sau 300 lần gọi `/api/health`:

| Dịch vụ | Đang dùng | Giới hạn |
|---|---|---|
| db | 35 MB | 512 MB |
| api | 73 MB | 256 MB |
| web | 9 MB | 64 MB |
| backup | 1 MB | 64 MB |
| **Tổng** | **khoảng 118 MB** | **896 MB** |

Đây là bản 0.3.0. Từ 0.4.0 có thêm bộ máy chạy luồng, tổng khoảng 370 MB: xem [lat-1b.md](lat-1b.md#bản-chạy-có-thêm-gì-từ-040).

**Không dùng số này để báo giá.** Database gần như trống. Số để tính giá lấy ở phép thử T.

## Chạy test

```bash
uv run pytest -q -n 6                                                  # nhanh, cần dev/compose.yaml đang chạy
bundle/build.sh test && deploy/studio/build.sh test                    # image cho dòng dưới
uv run pytest -q -n 5 --dist loadgroup -m "docker or slow or e2e"      # dựng Docker thật, khoảng 4 phút
pnpm -C web/studio test --run
```
