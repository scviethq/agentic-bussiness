"""Tài khoản Studio từ dòng lệnh: tạo quản trị đầu tiên, và cứu khi không còn ai vào được.

uv run python -m control.users invite <email> [--name TÊN] [--admin] | list | disable <email>
"""
import argparse
import os
import sys

import sqlalchemy as sa
from sqlalchemy.orm import Session

from control import accounts, audit
from control.db import make_engine
from control.models import User

ACTOR = "cli"


def link_url(origin: str, token: str) -> str:
    """Token nằm sau dấu #: trình duyệt không gửi nó lên server nên không vào log nào."""
    return f"{origin}/#/dat-mat-khau/{token}"


def _find(session: Session, email: str) -> User | None:
    return session.scalars(sa.select(User).where(User.email == accounts.clean_email(email))).one_or_none()


def _invite(session: Session, args: argparse.Namespace) -> int:
    user = _find(session, args.email)
    if user is None:
        user = User(email=accounts.clean_email(args.email), name="")
        session.add(user)
    user.active = True
    user.name = args.name or user.name
    user.is_admin = user.is_admin or args.admin
    session.flush()
    token = accounts.issue_link(session, user)
    audit.record(session, ACTOR, "user.invited", None, {"email": user.email, "is_admin": user.is_admin})
    session.commit()
    print(f"Gửi đường dẫn này cho {user.email}. Dùng một lần, hết hạn sau 72 giờ:")
    print(link_url(os.environ["STUDIO_ORIGIN"], token))
    return 0


def _disable(session: Session, args: argparse.Namespace) -> int:
    user = _find(session, args.email)
    if user is None:
        print(f"Không có tài khoản {args.email}", file=sys.stderr)
        return 1
    user.active = False
    accounts.close_sessions(session, user=user)
    audit.record(session, ACTOR, "user.disabled", None, {"email": user.email})
    session.commit()
    print(f"Đã khóa {user.email}")
    return 0


def _list(session: Session, args: argparse.Namespace) -> int:
    for u in session.scalars(sa.select(User).order_by(User.email)):
        state = "đã khóa" if not u.active else "đang dùng" if u.password_hash else "chưa đặt mật khẩu"
        print(f"{u.email}\t{u.name or '-'}\t{'quản trị' if u.is_admin else 'BA'}\t{state}")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="control.users", allow_abbrev=False)
    commands = parser.add_subparsers(dest="command", required=True)
    invite = commands.add_parser("invite", help="Tạo tài khoản hoặc cấp lại đường dẫn đặt mật khẩu", allow_abbrev=False)
    invite.add_argument("email")
    invite.add_argument("--name", default="")
    invite.add_argument("--admin", action="store_true")
    commands.add_parser("list", help="Các tài khoản đang có")
    commands.add_parser("disable", help="Khóa một tài khoản và đóng mọi phiên").add_argument("email")
    args = parser.parse_args(argv)
    engine = make_engine(os.environ["DATABASE_URL"])
    try:
        with Session(engine, expire_on_commit=False) as session:
            return {"invite": _invite, "disable": _disable, "list": _list}[args.command](session, args)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 1
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
