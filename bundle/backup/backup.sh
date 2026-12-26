#!/bin/sh
# Sao lưu database của bản chạy vào /backups, giữ 7 bản mới nhất.
#   backup.sh       chạy vòng lặp mỗi BACKUP_INTERVAL_SECONDS (mặc định 86400)
#   backup.sh now   chạy một lần, in đường dẫn file ra stdout
set -eu
set -o pipefail

KEEP=7
DIR=/backups

run_once() {
    out="$DIR/$(date -u +%Y%m%dT%H%M%SZ).sql.gz"
    tmp="$out.part"
    # Kiểm lỗi tường minh: "set -e" bị tắt khi hàm được gọi dạng "run_once || ...",
    # nên không được dựa vào nó để chặn một bản sao lưu hỏng thay chỗ bản tốt.
    if ! pg_dump --no-owner | gzip > "$tmp"; then
        rm -f "$tmp"
        return 1
    fi
    mv "$tmp" "$out" || return 1
    ls -1 "$DIR"/*.sql.gz 2>/dev/null | sort -r | tail -n +$((KEEP + 1)) | xargs -r rm -f
    echo "$out"
}

if [ "${1:-}" = "now" ]; then
    run_once
    exit 0
fi

until pg_isready -q; do sleep 2; done
while true; do
    run_once || echo "sao lưu thất bại" >&2
    sleep "${BACKUP_INTERVAL_SECONDS:-86400}"
done
