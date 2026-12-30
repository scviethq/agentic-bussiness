"""Phần chung của các đường vào từ trình duyệt: cookie, đúng địa chỉ gọi, ai đang đăng nhập."""
from collections.abc import Iterator
from typing import Annotated
from urllib.parse import urlsplit

import sqlalchemy as sa
from fastapi import Depends, HTTPException, Request, Response

from instance_api import accounts
from instance_api.accounts import Person


def is_https(request: Request) -> bool:
    return request.headers.get("x-forwarded-proto", "").split(",")[0].strip() == "https"


def cookie_name(request: Request) -> str:
    """`__Host-`: trang của doanh nghiệp khác cùng tên miền gốc không đặt đè được cookie này."""
    return "__Host-workspace" if is_https(request) else "workspace"


def cookie_options(request: Request) -> dict:
    return {"key": cookie_name(request), "path": "/", "secure": is_https(request), "httponly": True, "samesite": "strict"}


def set_cookie(request: Request, response: Response, token: str) -> None:
    response.set_cookie(value=token, max_age=int(accounts.LIFETIME.total_seconds()), **cookie_options(request))


def check_origin(request: Request) -> None:
    """Lệnh ghi phải đến từ chính trang này: các doanh nghiệp nằm cạnh nhau dưới một tên miền gốc."""
    if request.method in ("GET", "HEAD"):
        return
    origin = request.headers.get("origin")
    if origin is None or urlsplit(origin).netloc != request.headers.get("host"):
        raise HTTPException(403, "Lệnh này không đến từ trang của doanh nghiệp")


def database(request: Request) -> Iterator[sa.Connection]:
    with request.app.state.engine.begin() as c:
        yield c


Db = Annotated[sa.Connection, Depends(database, scope="function")]  # đóng giao dịch trước khi trả lời


def visitor(request: Request, c: Db) -> Person:
    """Có phiên, kể cả phiên mới qua được mật khẩu."""
    token = request.cookies.get(cookie_name(request))
    person = accounts.whose(c, token) if token else None
    if person is None:
        raise HTTPException(401, "Hãy đăng nhập")
    return person


Visitor = Annotated[Person, Depends(visitor)]


def signed_in(person: Visitor) -> Person:
    if not person.complete:
        raise HTTPException(401, "Hãy nhập mã xác thực")
    return person


SignedIn = Annotated[Person, Depends(signed_in)]


def admin(person: SignedIn) -> Person:
    if not person.is_admin:
        raise HTTPException(403, "Chỉ quản trị của doanh nghiệp làm được việc này")
    if not person.has_second_step:  # vừa được cấp quyền trong lúc đang đăng nhập
        raise HTTPException(403, "Hãy đăng xuất rồi đăng nhập lại để cài xác thực hai bước")
    return person


Admin = Annotated[Person, Depends(admin)]
