# Chạy lát 0a trên máy

Lát 0a làm được một việc: tạo doanh nghiệp trên Studio, bấm Phát hành, và có một bản chạy riêng (web, api, database, sao lưu) trên chính máy này. Chưa có nâng cấp, tạm dừng, gỡ và khôi phục từ Studio; những việc đó ở lát 0b.

Mọi lệnh dưới đây chạy từ thư mục gốc của kho.

## Cần có sẵn

Docker Desktop đang mở, `uv`, `pnpm`. Các port 55433, 7233, 8233, 8100, 5173 còn trống. Bản chạy dùng port trong khoảng 20000–20999.

## Chuẩn bị, chỉ làm một lần

```bash
uv sync
pnpm -C web/studio install
docker compose -f dev/compose.yaml up -d --wait
docker compose -f dev/compose.yaml exec -T postgres createdb -U dev control
```

Sinh khóa ký và token quản trị vào `.env.control` (git đã bỏ qua file này). Đổi email thành email của bạn:

```bash
uv run python - > .env.control <<'PY'
import secrets
from release_signing import generate_keypair
private, public = generate_keypair()
print(f"""DATABASE_URL=postgresql+psycopg://dev:dev@localhost:55433/control
CONTROL_ADMIN_TOKEN={secrets.token_urlsafe(24)}
BOOTSTRAP_ADMIN_EMAIL=ban@cong-ty-ban.vn
SIGNING_PRIVATE_KEY={private}
SIGNING_PUBLIC_KEYS={public}""")
PY
chmod 600 .env.control
```

**Chỉ chạy lệnh này một lần.** Chạy lại sẽ thay khóa ký; xem mục "Đổi khóa ký".

| Biến | Ý nghĩa |
|---|---|
| `DATABASE_URL` | Database của trung tâm |
| `CONTROL_ADMIN_TOKEN` | Mật khẩu để vào Studio. Để trống thì api không khởi động |
| `BOOTSTRAP_ADMIN_EMAIL` | Tên người thao tác ghi trong nhật ký |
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

Mở http://localhost:5173 và nhập `CONTROL_ADMIN_TOKEN`. Tiến trình dựng xem ở http://localhost:8233.

Tắt cả ba cửa sổ thì các bản chạy vẫn hoạt động bình thường.

## Khi có lỗi

| Thấy gì | Làm gì |
|---|---|
| Trạng thái "Lỗi", lý do có `Cannot connect to the Docker daemon` | Mở Docker Desktop, bấm Thử lại |
| Trạng thái "Lỗi", lý do có `Ports are not available` | Bấm Thử lại, hệ thống cấp port khác |
| "Đang tạo" mãi không xong | Kiểm worker còn chạy không, và Temporal ở port 7233. Bật lại là tự chạy tiếp, trong khoảng hai phút |
| Trang bản chạy không mở được | `docker logs biz-<tên miền con>-live-api-1` |

## Sao lưu

Mỗi bản chạy tự sao lưu mỗi ngày, giữ 7 bản mới nhất. Lần sao lưu hỏng thì ghi "sao lưu thất bại" vào log và không đụng tới bản cũ. Sao lưu ngay:

```bash
docker exec biz-<tên miền con>-live-backup-1 backup.sh now
```

Bản sao lưu nằm cùng máy với database. Máy hỏng là mất cả hai, nên chưa dùng cho dữ liệu thật.

## Dọn một bản chạy

Thay `di-thu` bằng tên miền con cần dọn.

```bash
uv run python -c "
from pathlib import Path
from control.drivers.local_compose import LocalComposeDriver
LocalComposeDriver(Path('bundle'), Path('.runtime/instances')).destroy('biz-di-thu-live', remove_data=False)"
```

- `remove_data=False`: gỡ container, giữ dữ liệu.
- `remove_data=True`: **xóa hẳn cả database lẫn bản sao lưu**, không lấy lại được.

Studio chưa biết việc này nên vẫn hiện "Đang chạy".

**Đừng xóa `.runtime/instances/<dự án>/.env`.** Mật khẩu database chỉ có ở đó. Mất file này thì dữ liệu còn cũng không mở được.

## Đổi khóa ký

1. Sinh cặp khóa mới. Thêm khóa công khai mới vào `SIGNING_PUBLIC_KEYS`, giữ khóa cũ.
2. Đổi `SIGNING_PRIVATE_KEY` sang khóa mới, khởi động lại trung tâm và worker.
3. Chỉ bỏ khóa công khai cũ khi mọi bản chạy đã nhận danh sách khóa mới. Bản chạy chỉ nhận danh sách này lúc được dựng, nên ở lát 0a cứ giữ khóa cũ.

## RAM của một bản chạy

Đo ngày 27/12/2026 trên máy Mac bằng `docker stats`, một bản chạy, sau 300 lần gọi `/api/health`:

| Dịch vụ | Đang dùng | Giới hạn |
|---|---|---|
| db | 35 MB | 512 MB |
| api | 73 MB | 256 MB |
| web | 9 MB | 64 MB |
| backup | 1 MB | 64 MB |
| **Tổng** | **khoảng 118 MB** | **896 MB** |

**Không dùng số này để báo giá.** Nó chưa có Temporal và năm tiến trình của lát 1, và database gần như trống. Số để tính giá lấy ở phép thử T.

## Chạy test

```bash
uv run pytest -q                       # nhanh, cần dev/compose.yaml đang chạy
uv run pytest -m "docker or slow" -q   # dựng Docker thật, khoảng 4 phút
uv run pytest tests/e2e -m e2e -q      # cả đường, khoảng 2 phút
pnpm -C web/studio test --run
```
