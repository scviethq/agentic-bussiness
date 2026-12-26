#!/bin/sh
# Thay ${BUSINESS_NAME} (đã thoát ký tự HTML) vào trang chính khi container khởi động.
set -eu
escaped=$(printf '%s' "${BUSINESS_NAME:-}" | sed -e 's/&/\&amp;/g' -e 's/</\&lt;/g' -e 's/>/\&gt;/g' -e 's/"/\&quot;/g')
BUSINESS_NAME="$escaped" envsubst '${BUSINESS_NAME}' < /usr/share/nginx/index.html.template > /usr/share/nginx/html/index.html
