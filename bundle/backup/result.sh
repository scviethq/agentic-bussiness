#!/bin/sh
# Chạy một lệnh và để lại kết quả ở /results/<tên>: result.sh <tên> <lệnh> [tham số...]
# File có ba dòng: mã thoát, stdout, stderr (hai dòng sau mã hóa base64). Dịch vụ web trả file này ra ngoài cho ai biết tên,
# nên tên phải là 64 ký tự hex ngẫu nhiên, và lệnh không được in dữ liệu của khách.
set -u

name="${1:-}"
if ! printf '%s' "$name" | grep -Eq '^[0-9a-f]{64}$'; then
    echo "Tên kết quả phải là 64 ký tự hex" >&2
    exit 2
fi
shift

find /results -type f -mmin +60 -delete
out=$(mktemp) err=$(mktemp)
"$@" >"$out" 2>"$err"
code=$?
cat "$out"
cat "$err" >&2
umask 022
tmp="/results/.$name"
{
    echo "$code"
    head -c 65536 "$out" | base64 | tr -d '\n'; echo
    tail -c 2000 "$err" | base64 | tr -d '\n'; echo
} >"$tmp"
mv "$tmp" "/results/$name"
rm -f "$out" "$err"
exit $code
