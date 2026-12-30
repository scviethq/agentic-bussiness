#!/bin/sh
# Đóng gói ba image của một bản chạy và đánh số phiên bản.
#   bundle/build.sh <phiên bản> [--prefix <tiền tố>] [--platform <nền>] [--push]
# Phiên bản đã đẩy lên kho thì không đóng gói lại: cùng một số luôn là cùng một nội dung, nhờ vậy lùi bản được.
set -eu

cd "$(dirname "$0")/.."
version="${1:-}"
[ $# -gt 0 ] && shift
if ! printf '%s' "$version" | LC_ALL=C grep -Eq '^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$'; then
    echo "Thiếu hoặc sai số phiên bản, ví dụ: bundle/build.sh 0.2.0" >&2
    exit 2
fi
prefix=agentic
platform=""
push=""
while [ $# -gt 0 ]; do
    case "$1" in
        --prefix) prefix="$2"; shift 2 ;;
        --platform) platform="--platform=$2"; shift 2 ;;
        --push) push=1; shift ;;
        *) echo "Không hiểu tham số $1" >&2; exit 2 ;;
    esac
done

if [ -n "$push" ]; then
    for name in api web backup; do
        if docker buildx imagetools inspect "$prefix/instance-$name:$version" >/dev/null 2>&1; then
            echo "$prefix/instance-$name:$version đã có trên kho. Dùng số phiên bản mới." >&2
            exit 1
        fi
    done
fi

# $platform để trống thì phải biến mất hẳn, nên không đặt trong nháy kép.
docker build $platform --build-arg BUNDLE_VERSION="$version" -t "$prefix/instance-api:$version" -f bundle/api/Dockerfile .
docker build $platform -t "$prefix/instance-web:$version" -f bundle/web/Dockerfile .
docker build $platform -t "$prefix/instance-backup:$version" bundle/backup

if [ -n "$push" ]; then
    # api đẩy sau cùng: thấy api trên kho nghĩa là đủ cả ba.
    for name in web backup api; do docker push "$prefix/instance-$name:$version"; done
fi
