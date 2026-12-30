"""In ra file .env cho deploy/studio, chỉ dùng cho lần cài đầu: chạy lại là có mật khẩu và khóa ký khác.

docker run --rm <kho>/control-api:<phiên bản> python -m control.new_env --origin https://… … > .env
Token của Coolify không nằm ở đây mà ở coolify.env, chỉ worker đọc.
"""
import argparse
import os
import secrets
import sys
from urllib.parse import urlsplit

from login import Box
from pydantic import ValidationError
from release_signing import generate_keypair

from control.settings import Settings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="control.new_env", allow_abbrev=False)
    parser.add_argument("--origin", required=True, help="Địa chỉ mở Studio, ví dụ https://studio.example.vn")
    parser.add_argument("--default-server", required=True, help="Khóa của server dùng cho doanh nghiệp mới")
    parser.add_argument("--proxy-network", required=True, help="Mạng Docker mà Traefik đang nghe")
    parser.add_argument("--proxy-entrypoint", required=True)
    parser.add_argument("--proxy-cert-resolver", required=True)
    parser.add_argument("--image-prefix", default="agentic")
    args = parser.parse_args(argv)
    try:
        Settings(database_url="x", studio_origin=args.origin)
    except ValidationError as e:
        print("; ".join(x["msg"].removeprefix("Value error, ") for x in e.errors()), file=sys.stderr)
        return 1
    private, public = generate_keypair()
    values = {
        "IMAGE_PREFIX": args.image_prefix,
        "STUDIO_VERSION": os.environ.get("BUNDLE_VERSION", ""),
        "STUDIO_ORIGIN": args.origin,
        "STUDIO_HOST": urlsplit(args.origin).hostname,
        "DEFAULT_SERVER": args.default_server,
        "PROXY_NETWORK": args.proxy_network,
        "PROXY_ENTRYPOINT": args.proxy_entrypoint,
        "PROXY_CERT_RESOLVER": args.proxy_cert_resolver,
        "DB_PASSWORD": secrets.token_hex(24),
        "STUDIO_SECRET_KEY": Box.new_key(),
        "SIGNING_PRIVATE_KEY": private,
        "SIGNING_PUBLIC_KEYS": public,
    }
    if bad := [k for k, v in values.items() if set(v) & set("\r\n $'\"#")]:
        print(f"Giá trị có ký tự không dùng được trong .env: {', '.join(bad)}", file=sys.stderr)
        return 1
    print("# Giữ một bản của file này ở nơi khác: mất SIGNING_PRIVATE_KEY thì không gửi được cấu hình tới các bản chạy.")
    for k, v in values.items():
        print(f"{k}={v}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
