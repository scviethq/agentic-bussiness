#!/bin/sh
# Sao lưu database của bản chạy vào /backups.
#   backup.sh             chạy vòng lặp mỗi BACKUP_INTERVAL_SECONDS (mặc định 86400)
#   backup.sh now [nhãn]  chạy một lần, in đường dẫn file ra stdout
#   backup.sh list        in "<tên>\t<số byte>", mới nhất trước
# Tên file: <yyyymmddTHHMMSSZ>[-<nhãn>].sql.gz. Giữ 7 bản hằng ngày và 3 bản cho mỗi nhãn, đếm riêng,
# để nâng cấp hay khôi phục nhiều lần không đẩy mất bản hằng ngày.
set -eu
set -o pipefail

DIR=/backups
STAMP='[0-9]{8}T[0-9]{6}Z'

# Các file có tên khớp mẫu $1, mới nhất trước.
files() {
    ls -1 "$DIR" | grep -E "^$1\$" | sort -r || true
}

run_once() {
    label="${1:-}"
    if [ -n "$label" ]; then keep=3; suffix="-$label"; else keep=7; suffix=""; fi
    out="$DIR/$(date -u +%Y%m%dT%H%M%SZ)$suffix.sql.gz"
    tmp="$out.part"
    # Kiểm lỗi tường minh: "set -e" bị tắt khi hàm được gọi dạng "run_once || ...",
    # nên không được dựa vào nó để chặn một bản sao lưu hỏng thay chỗ bản tốt.
    if ! pg_dump --no-owner | gzip > "$tmp"; then
        rm -f "${tmp:?}"
        return 1
    fi
    mv "$tmp" "$out" || return 1
    files "$STAMP$suffix\.sql\.gz" | tail -n +$((keep + 1)) | while read -r old; do
        rm -f "${DIR:?}/${old:?}"
    done
    echo "$out"
}

case "${1:-loop}" in
    now)
        label="${2:-}"
        if [ -n "$label" ] && ! printf '%s' "$label" | grep -Eq '^[a-z]+(-[a-z]+)*$'; then
            echo "Nhãn chỉ gồm chữ thường không dấu và dấu gạch: $label" >&2
            exit 2
        fi
        run_once "$label"
        ;;
    list)
        files "$STAMP(-[a-z]+)*\.sql\.gz" | while read -r f; do printf '%s\t%s\n' "$f" "$(stat -c %s "$DIR/$f")"; done
        ;;
    loop)
        # Tiến trình số 1 của container không tự tắt khi nhận TERM; sleep chạy nền để trap được gọi ngay.
        trap 'exit 0' TERM INT
        pause() { sleep "$1" & wait $!; }
        until pg_isready -q; do pause 2; done
        while true; do
            run_once || echo "sao lưu thất bại" >&2
            pause "${BACKUP_INTERVAL_SECONDS:-86400}"
        done
        ;;
    *)
        echo "Không hiểu lệnh $1" >&2
        exit 2
        ;;
esac
