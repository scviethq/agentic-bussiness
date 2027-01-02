"""Các server đặt bản chạy, và driver cho từng server.

Thêm server: uv run python -m control.servers add|list|remove. Token của Coolify không đi qua đây: nó chỉ nằm ở biến môi
trường của worker.
"""
import argparse
import os
import re
import sys

import sqlalchemy as sa
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from control.db import make_engine
from deploy_driver.base import DeployDriver, DriverError
from control.drivers.coolify import CoolifyDriver
from control.drivers.coolify_compose import HOST_RE, Route
from control.drivers.site import Desk, SiteDriver
from deploy_driver.local_compose import LocalComposeDriver
from control.models import Business, Instance, Server
from control.settings import Settings

KEY_RE = re.compile(r"[a-z][a-z0-9-]{0,30}")
COOLIFY_FIELDS = ("base_domain", "coolify_url", "coolify_server_uuid", "coolify_project_uuid", "coolify_environment")
PROXY_FIELDS = ("proxy_network", "proxy_entrypoint", "proxy_cert_resolver")
# Tên không có dấu chấm là tên trong mạng Docker của chính server, và phải bắt đầu bằng chữ để không lẫn với IP viết
# dạng số. Token đi qua đó không ra khỏi server.
LOCAL_HTTP = re.compile(r"http://((127\.0\.0\.1|localhost)(:\d+)?|[a-z][a-z0-9-]*:\d+)/?")


def make_driver(server: Server, settings: Settings, sessions: sessionmaker[Session]) -> DeployDriver:
    if server.driver == "local":
        return LocalComposeDriver(bundle_dir=settings.bundle_dir, runtime_dir=settings.runtime_dir)
    if server.driver == "coolify":
        token = os.environ.get(token_variable(server.key), "").strip()
        if not token:
            raise DriverError(f"Worker chưa có biến môi trường {token_variable(server.key)}")
        route = {f.removeprefix("proxy_"): getattr(server, f) for f in PROXY_FIELDS if getattr(server, f)}
        return CoolifyDriver(server.coolify_url, token, server.coolify_server_uuid, server.coolify_project_uuid,
                             server.coolify_environment, settings.bundle_dir, Route(**route))
    if server.driver == "site":
        return SiteDriver(Desk(sessions, server.key, settings.signing_private_key), settings.bundle_dir)
    raise ValueError(f"Driver chưa hỗ trợ: {server.driver}")


def token_variable(key: str) -> str:
    return "COOLIFY_TOKEN_" + key.upper().replace("-", "_")


def _check(args: argparse.Namespace) -> str | None:
    if not KEY_RE.fullmatch(args.key):
        return "Khóa server chỉ gồm chữ thường không dấu, số và dấu gạch, bắt đầu bằng chữ"
    if not re.fullmatch(r"[A-Z]{2}", args.country):
        return "Mã nước gồm hai chữ hoa, ví dụ VN"
    if args.driver == "coolify":
        missing = [f"--{f.replace('_', '-')}" for f in COOLIFY_FIELDS if not getattr(args, f)]
        if missing:
            return f"Server Coolify cần thêm: {', '.join(missing)}"
        if not HOST_RE.fullmatch(args.base_domain):
            return "Tên miền chỉ ghi phần tên, ví dụ chay.example.vn"
        if not args.coolify_url.startswith("https://") and not LOCAL_HTTP.fullmatch(args.coolify_url):
            return ("Địa chỉ Coolify phải là https, vì token đi qua đó. "
                    "Dùng http chỉ được với 127.0.0.1 (đường hầm SSH) hoặc tên trong mạng Docker, ví dụ http://coolify:8080")
    return None


def _add(session: Session, args: argparse.Namespace) -> int:
    if problem := _check(args):
        print(problem, file=sys.stderr)
        return 1
    session.add(Server(key=args.key, name=args.name, driver=args.driver, country=args.country,
                       image_prefix=args.image_prefix, **{f: getattr(args, f) for f in (*COOLIFY_FIELDS, *PROXY_FIELDS)}))
    try:
        session.commit()
    except IntegrityError:
        print(f"Server {args.key} đã có", file=sys.stderr)
        return 1
    print(f"Đã thêm server {args.key}")
    if args.driver == "coolify":
        print(f"Đặt token API của Coolify vào biến môi trường {token_variable(args.key)} của worker, rồi chạy lại worker")
    if args.country != "VN":
        print("Lưu ý: server ngoài Việt Nam không phát hành được bản chạy nào")
    return 0


def _remove(session: Session, key: str) -> int:
    server = session.get(Server, key, with_for_update=True)
    if server is None:
        print(f"Không có server {key}", file=sys.stderr)
        return 1
    slugs = session.scalars(sa.select(Business.slug).join(Instance).where(Instance.server_key == key)
                            .order_by(Business.slug)).all()
    if slugs:
        print(f"Còn doanh nghiệp trên server {key}: {', '.join(slugs)}", file=sys.stderr)
        return 1
    session.delete(server)
    session.commit()
    print(f"Đã bỏ server {key}")
    return 0


def _list(session: Session) -> int:
    for s in session.scalars(sa.select(Server).order_by(Server.key)):
        print(f"{s.key}\t{s.name}\t{s.driver}\t{s.country}\t{s.base_domain or '-'}\t{s.image_prefix}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="control.servers", allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="Các server đang có")
    commands.add_parser("remove", help="Bỏ một server không còn doanh nghiệp nào").add_argument("key")
    add = commands.add_parser("add", help="Thêm một server", allow_abbrev=False)
    add.add_argument("key")
    add.add_argument("--name", required=True)
    add.add_argument("--driver", required=True, choices=["local", "coolify"])
    add.add_argument("--country", required=True, help="Mã nước nơi đặt server, ví dụ VN")
    add.add_argument("--image-prefix", default="agentic")
    for field in (*COOLIFY_FIELDS, *PROXY_FIELDS):
        add.add_argument(f"--{field.replace('_', '-')}")
    args = parser.parse_args(argv)
    engine = make_engine(os.environ["DATABASE_URL"])
    try:
        with Session(engine) as session:
            if args.command == "add":
                return _add(session, args)
            return _remove(session, args.key) if args.command == "remove" else _list(session)
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
