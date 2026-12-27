#!/bin/sh
# Khôi phục database của bản chạy từ một file trong /backups: restore.sh <tên file>
# Nạp vào một database phụ, kiểm xong mới đổi tên thay chỗ database đang dùng.
# Mã thoát: 0 xong; 2 từ chối, database đang dùng chưa bị đụng; mã khác: hỏng sau khi đã đổi.
set -u
set -o pipefail

name="${1:-}"
file="/backups/$name"

# Lỗi của PostgreSQL trích cả dữ liệu trong dòng hỏng, mà lý do hỏng đi vào nhật ký ở trung tâm: chỉ in mã lỗi.
sql() { psql -X -q -v ON_ERROR_STOP=1 -v VERBOSITY=sqlstate "$@"; }
admin() { sql -d postgres "$@"; }

locked=""
refuse() {
    echo "Không khôi phục: $1" >&2
    [ -n "$locked" ] && admin -c 'DROP DATABASE IF EXISTS app_restore WITH (FORCE)' >/dev/null 2>&1
    exit 2
}

printf '%s' "$name" | grep -Eq '^[0-9]{8}T[0-9]{6}Z(-[a-z]+)*\.sql\.gz$' || refuse "tên file không hợp lệ"
[ -f "$file" ] || refuse "không có file $name"
gunzip -t "$file" 2>/dev/null || refuse "file $name bị hỏng hoặc bị cắt cụt"

# Hai lần khôi phục dùng chung tên database phụ: lần sau chờ lần trước xong.
exec 9>/tmp/restore.lock
flock 9
locked=1

admin -c 'DROP DATABASE IF EXISTS app_restore WITH (FORCE)' -c 'DROP DATABASE IF EXISTS app_old WITH (FORCE)' \
      -c 'CREATE DATABASE app_restore' || refuse "không tạo được database phụ"
gunzip -c "$file" | sql -1 -d app_restore >/dev/null || refuse "nội dung file $name có lỗi"
owner=$(sql -tA -d app_restore -c 'SELECT id FROM registry.instance_identity') || refuse "file $name không phải của một bản chạy"
[ "$owner" = "$INSTANCE_ID" ] || refuse "file $name thuộc bản chạy khác"

# api đang giữ kết nối và tự nối lại ngay, nên có thể phải ngắt vài lần mới đổi tên được.
try=1
until admin -c "SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname IN ('app', 'app_restore')" >/dev/null &&
      admin -1 -c 'ALTER DATABASE app RENAME TO app_old' -c 'ALTER DATABASE app_restore RENAME TO app'; do
    [ $try -ge 5 ] && refuse "database đang bận, chưa thay được"
    try=$((try + 1))
    sleep 1
done
admin -c 'DROP DATABASE app_old WITH (FORCE)' || exit 1
