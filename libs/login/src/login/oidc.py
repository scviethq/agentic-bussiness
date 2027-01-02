"""Đăng nhập bằng tài khoản công ty, theo chuẩn OpenID Connect: luồng mã ủy quyền, có PKCE.

Ở đây chỉ có phần nói chuyện với bên giữ tài khoản và kiểm giấy tờ. Tìm tài khoản, mở phiên là việc của người gọi.
"""
import hashlib
import re
import secrets
import time
from base64 import urlsafe_b64encode
from dataclasses import dataclass, field
from typing import Literal
from urllib.parse import quote_plus, urlencode, urlsplit

import httpx
import jwt

from .passwords import clean_email

Kind = Literal["google", "microsoft", "other"]
GOOGLE = "https://accounts.google.com"
TENANT = re.compile(r"[0-9a-f]{8}(-[0-9a-f]{4}){3}-[0-9a-f]{12}")
# Chỉ chữ ký bằng khóa công khai. Không có "none" và không có HS*: với HS*, ai biết khóa công khai cũng ký giả được.
ALGORITHMS = ["RS256", "RS384", "RS512", "PS256", "PS384", "PS512", "ES256", "ES384", "ES512", "EdDSA"]
LEEWAY = 60
KEEP = 600  # giây giữ lại phần khai báo của bên kia
MAX_BYTES = 1_000_000


class SsoDown(Exception):
    """Không gọi được bên giữ tài khoản. Chuỗi là câu cho quản trị đọc."""


class SsoRefused(Exception):
    """Bên kia trả lời, nhưng giấy tờ hay khai báo không dùng được. Chuỗi là câu cho quản trị đọc."""


class SsoMisset(SsoRefused):
    """Chỗ hỏng nằm ở phần khai, nên ai đăng nhập cũng hỏng như nhau."""


@dataclass(frozen=True)
class Provider:
    kind: Kind
    client_id: str
    client_secret: str = field(repr=False)
    tenant: str = ""  # Microsoft: mã thư mục
    domain: str = ""  # Google: tên miền công ty
    url: str = ""     # bên khác: địa chỉ bên phát

    @property
    def issuer(self) -> str:
        return {"google": GOOGLE, "microsoft": f"https://login.microsoftonline.com/{self.tenant}/v2.0"}.get(self.kind, self.url)


@dataclass(frozen=True)
class Claimed:
    """Người mà bên kia xác nhận. `subject` không đổi suốt đời tài khoản; email thì có thể đổi."""

    subject: str
    email: str


def _b64(raw: bytes) -> str:
    return urlsafe_b64encode(raw).rstrip(b"=").decode()


class Oidc:
    def __init__(self, client: httpx.Client, *, plain_http: bool = False, clock=time.monotonic):
        """plain_http: chỉ cho bản cài ở mạng của khách, hoặc để thử."""
        self.client, self.plain_http, self.clock = client, plain_http, clock
        self._known: dict[str, tuple[float, dict]] = {}

    def _json(self, method: str, url: str, **more) -> tuple[int, dict]:
        parts = urlsplit(url)
        if not parts.hostname or parts.scheme != "https" and not (self.plain_http and parts.scheme == "http"):
            raise SsoRefused("Địa chỉ đăng nhập của công ty phải bắt đầu bằng https://")
        try:
            with self.client.stream(method, url, headers={"Accept": "application/json"}, **more) as r:
                body = b""
                for chunk in r.iter_bytes():
                    body += chunk
                    if len(body) > MAX_BYTES:
                        raise SsoRefused("Trang đăng nhập của công ty trả lời quá dài")
        except httpx.HTTPError as e:
            raise SsoDown("Không gọi được trang đăng nhập của công ty") from e
        if r.status_code >= 500:
            raise SsoDown(f"Trang đăng nhập của công ty đang lỗi, mã {r.status_code}")
        try:
            found = httpx.Response(200, content=body).json()
        except ValueError:
            found = None
        if not isinstance(found, dict):
            raise SsoRefused(f"Trang đăng nhập của công ty trả lời không đúng chuẩn, mã {r.status_code}")
        return r.status_code, found

    def discover(self, p: Provider) -> dict:
        """Các địa chỉ của bên giữ tài khoản, do chính họ công bố."""
        kept = self._known.get(p.issuer)
        if kept and self.clock() - kept[0] < KEEP:
            return kept[1]
        status, found = self._json("GET", p.issuer.rstrip("/") + "/.well-known/openid-configuration")
        if status != 200:
            raise SsoMisset(f"Không thấy trang đăng nhập ở địa chỉ này, mã {status}")
        if str(found.get("issuer")).rstrip("/") != p.issuer.rstrip("/"):  # dấu / ở cuối: người ta hay chép thiếu
            raise SsoMisset("Địa chỉ này không khớp với tên mà trang đăng nhập tự khai")
        if not all(isinstance(found.get(k), str) for k in ("authorization_endpoint", "token_endpoint", "jwks_uri")):
            raise SsoMisset("Trang đăng nhập của công ty khai thiếu địa chỉ")
        self._known = {p.issuer: (self.clock(), found)}
        return found

    def start(self, p: Provider, redirect_uri: str, *, choose: bool = False) -> tuple[str, dict[str, str]]:
        """(địa chỉ để chuyển trình duyệt tới, những thứ phải nhớ tới lúc quay lại)"""
        to = self.discover(p)["authorization_endpoint"]
        if urlsplit(to).scheme != "https" and not self.plain_http:
            raise SsoRefused("Địa chỉ đăng nhập của công ty phải bắt đầu bằng https://")
        memo = {k: secrets.token_urlsafe(32) for k in ("state", "nonce", "verifier")}
        ask = {"response_type": "code", "client_id": p.client_id, "redirect_uri": redirect_uri, "scope": "openid email profile",
               "state": memo["state"], "nonce": memo["nonce"], "code_challenge_method": "S256",
               "code_challenge": _b64(hashlib.sha256(memo["verifier"].encode()).digest())}
        if p.kind == "google":
            ask["hd"] = p.domain
        if choose and p.kind != "other":
            ask["prompt"] = "select_account"
        return to + ("&" if "?" in to else "?") + urlencode(ask), memo

    def finish(self, p: Provider, redirect_uri: str, memo: dict[str, str], code: str) -> Claimed:
        """Đổi mã lấy giấy tờ, kiểm, rồi bỏ. Không giữ token nào của bên kia."""
        about = self.discover(p)
        ask = {"grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri, "code_verifier": memo["verifier"]}
        ways = about.get("token_endpoint_auth_methods_supported") or ["client_secret_basic"]
        # Chuẩn mặc định là basic, nhưng basic bắt mã hóa ký tự lạ và mỗi bên hiểu một kiểu; post thì không lệ thuộc.
        if "client_secret_post" in ways:
            status, found = self._json("POST", about["token_endpoint"], data={**ask, "client_id": p.client_id, "client_secret": p.client_secret})
        else:
            status, found = self._json("POST", about["token_endpoint"], data=ask, auth=(quote_plus(p.client_id), quote_plus(p.client_secret)))
        if status != 200 or not isinstance(found.get("id_token"), str):
            why = str(found.get("error", ""))
            if why in ("invalid_client", "unauthorized_client"):
                raise SsoMisset("Mã ứng dụng hoặc khóa ứng dụng không đúng, hoặc khóa đã hết hạn")
            raise SsoRefused("Trang đăng nhập của công ty không nhận lần đăng nhập này")
        return self._claimed(p, self._verified(p, about, found["id_token"], memo["nonce"]))

    def _verified(self, p: Provider, about: dict, token: str, nonce: str) -> dict:
        _, found = self._json("GET", about["jwks_uri"])
        try:
            kid = jwt.get_unverified_header(token).get("kid")
            keys = [k for k in found.get("keys", []) if k.get("kty") in ("RSA", "EC", "OKP") and k.get("use", "sig") == "sig"
                    and (kid is None or k.get("kid") == kid)]
            if len(keys) != 1:
                raise SsoRefused("Giấy tờ đăng nhập ký bằng khóa lạ")
            said = jwt.decode(token, jwt.PyJWK(keys[0]), algorithms=ALGORITHMS, audience=p.client_id, leeway=LEEWAY,
                              issuer=[about["issuer"], "accounts.google.com"] if p.kind == "google" else about["issuer"],
                              options={"require": ["exp", "iat", "iss", "aud", "sub"]})
        except (jwt.PyJWTError, AttributeError, TypeError, ValueError) as e:
            raise SsoRefused("Giấy tờ đăng nhập không hợp lệ") from e
        if not secrets.compare_digest(str(said.get("nonce", "")).encode(), nonce.encode()):
            raise SsoRefused("Giấy tờ này không thuộc lần đăng nhập này")
        if isinstance(said["aud"], list) and len(said["aud"]) > 1 and said.get("azp") != p.client_id:
            raise SsoRefused("Giấy tờ này cấp cho ứng dụng khác")
        return said

    @staticmethod
    def _claimed(p: Provider, said: dict) -> Claimed:
        if p.kind == "google":
            # Ai cũng mở được tài khoản Google cá nhân bằng một email ngoài Gmail. `hd` chỉ có ở tài khoản do công ty quản lý.
            if said.get("email_verified") is not True or str(said.get("hd", "")).lower() != p.domain:
                raise SsoRefused("Tài khoản Google này không thuộc công ty")
            email = said.get("email")
        elif p.kind == "microsoft":
            email = said.get("preferred_username")  # ô `email` có thể bị người dùng sửa
        else:
            if str(said.get("email_verified", True)).lower() == "false":
                raise SsoRefused("Email của tài khoản này chưa được công ty xác nhận")
            email = said.get("email") or said.get("preferred_username")
        try:
            return Claimed(str(said["sub"]), clean_email(str(email or "")))
        except ValueError as e:
            raise SsoRefused("Tài khoản công ty này không kèm email") from e
