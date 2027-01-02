#!/bin/sh
# Cài một doanh nghiệp lên server này. Lệnh đầy đủ, kèm mã cài, lấy ở trang doanh nghiệp trên Studio:
#   curl -fsSL @@STUDIO@@/api/site/install.sh | sudo sh -s -- <mã cài> [--sao-luu <thư mục>] [--proxy <cổng>]
#
#   --sao-luu   nơi để bản sao lưu đầy đủ, nên là ổ mạng hoặc ổ khác. Mặc định: sao-luu cạnh bản cài
#   --proxy     đã có proxy lo HTTPS: cổng trang chạy http ở cổng này
#
# Chạy lại với mã mới để nâng trạm, đổi địa chỉ hay đổi chứng chỉ. Dữ liệu giữ nguyên.
# Chứng chỉ riêng: để cert.pem và key.pem vào /opt/agentic/chung-chi rồi chạy lại.
set -eu

home="${AGENTIC_HOME:-/opt/agentic}"
studio="${AGENTIC_STUDIO:-@@STUDIO@@}"
image="${AGENTIC_IMAGE:-@@IMAGE@@:@@VERSION@@}"
project="${AGENTIC_PROJECT:-agentic-site}"
bin="${AGENTIC_BIN:-/usr/local/bin}"

stop() { echo "$1" >&2; exit 1; }

code="${1:-}"
case "$code" in ""|-*) stop "Thiếu mã cài. Lấy lệnh cài đầy đủ trên Studio." ;; esac
shift
backups="$home/sao-luu"
proxy=""
while [ $# -gt 0 ]; do
    case "$1" in
        --sao-luu) backups="${2:?thiếu thư mục}"; shift 2 ;;
        --proxy) proxy="${2:?thiếu số cổng}"; shift 2 ;;
        *) stop "Không hiểu tham số $1" ;;
    esac
done
case "$backups" in /*) ;; *) stop "Thư mục sao lưu phải ghi đầy đủ, bắt đầu bằng /" ;; esac

command -v docker >/dev/null 2>&1 || stop "Server chưa có Docker. Cài theo https://docs.docker.com/engine/install/ rồi chạy lại."
docker info >/dev/null 2>&1 || stop "Không dùng được Docker. Chạy lại lệnh này bằng quyền root, và kiểm tra Docker đang bật."
engine=$(docker version -f '{{.Server.Version}}' | cut -d. -f1)
[ "$engine" -ge 25 ] 2>/dev/null || stop "Cần Docker từ bản 25, server đang có bản $engine."
docker compose version >/dev/null 2>&1 || stop "Server thiếu Docker Compose. Cài gói docker-compose-plugin rồi chạy lại."

memory=$(docker info -f '{{.MemTotal}}')
[ "$memory" -ge 3500000000 ] || echo "Lưu ý: server có $((memory / 1048576)) MB RAM. Nên có từ 4 GB." >&2

umask 077
mkdir -p "$home" "$backups"
home=$(cd "$home" && pwd -P)
free=$(df -Pk "$home" | awk 'NR==2 {print int($4 / 1048576)}')
[ "$free" -ge 20 ] || echo "Lưu ý: ổ đĩa chỉ còn $free GB. Nên còn từ 20 GB." >&2

docker image inspect "$image" >/dev/null 2>&1 || docker pull -q "$image" >/dev/null || stop "Không tải được $image. Server cần ra được Internet."
docker run --rm -v "$home:/site" --add-host host.docker.internal:host-gateway "$image" setup \
    --studio "$studio" --code "$code" --image "$image" --backup-dir "$backups" --project "$project" ${proxy:+--proxy "$proxy"}

cd "$home"
docker compose up -d --quiet-pull --remove-orphans --force-recreate

if mkdir -p "$bin" 2>/dev/null && [ -w "$bin" ]; then
    tty='$([ -t 0 ] && echo -it || echo -i)'
    cat >"$bin/agentic" <<END
#!/bin/sh
# agentic status | backups | restore <tên> | export | import <file>
exec docker exec $tty "\$(docker compose -f '$home/compose.yaml' ps -q agent)" agentic-site "\$@"
END
    chmod 755 "$bin/agentic"
fi

echo "Xong. Quay lại Studio: trang doanh nghiệp sẽ báo server đã kết nối, rồi bấm Phát hành."
