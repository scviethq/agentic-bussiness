#!/bin/sh
# Đóng gói hai image của trung tâm và đánh số phiên bản, cùng số với image của bản chạy (bundle/build.sh).
#   deploy/studio/build.sh <phiên bản> [--prefix <tiền tố>] [--platform <nền>] [--push]
# Khi phát hành, chạy sau bundle/build.sh: có control-api trên kho nghĩa là đủ cả năm image.
set -eu

cd "$(dirname "$0")/../.."
version="${1:-}"
[ $# -gt 0 ] && shift
if ! printf '%s' "$version" | LC_ALL=C grep -Eq '^[A-Za-z0-9_][A-Za-z0-9_.-]{0,127}$'; then
    echo "Thiếu hoặc sai số phiên bản, ví dụ: deploy/studio/build.sh 0.3.0" >&2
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
    for name in api web; do
        if docker buildx imagetools inspect "$prefix/control-$name:$version" >/dev/null 2>&1; then
            echo "$prefix/control-$name:$version đã có trên kho. Dùng số phiên bản mới." >&2
            exit 1
        fi
    done
fi

# $platform để trống thì phải biến mất hẳn, nên không đặt trong nháy kép.
docker build $platform --build-arg BUNDLE_VERSION="$version" -t "$prefix/control-api:$version" -f control/Dockerfile .
docker build $platform -t "$prefix/control-web:$version" -f web/studio/Dockerfile web

if [ -n "$push" ]; then
    for name in web api; do docker push "$prefix/control-$name:$version"; done
fi
