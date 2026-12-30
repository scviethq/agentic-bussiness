"""Đọc Odoo. Odoo 19 trở lên đi đường JSON-2; bản cũ hơn đi đường /jsonrpc. Chỉ đọc: file này không có lệnh ghi nào.

Tên bảng và trường lấy từ khai báo adapter, cộng phần công ty khai riêng, nên trường riêng của khách không cần sửa code.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import httpx

from .base import LOCAL, SourceDown, SourceRefused
from .outbound import open_client

PAGE, MAX_ROWS = 1000, 20_000
STATES = {"sale": "confirmed", "done": "confirmed", "cancel": "cancelled"}
#: Các dòng thuộc loại dữ liệu này; còn lại trong cùng bảng là chuyện khác.
ONLY: dict[str, list] = {
    "receivable": [["account_id.account_type", "=", "asset_receivable"], ["parent_state", "=", "posted"], ["reconciled", "=", False]],
    "stock": [["location_id.usage", "=", "internal"]],
    "product": [["sale_ok", "=", True]],
}
#: Trường đọc thêm để hiểu đúng các trường đã khai. Bản Odoo hay phân hệ không có thì thôi.
ALSO = {"order": ("currency_rate", "delivery_status"), "visit": ("partner_ids",)}


@dataclass(frozen=True)
class Login:
    url: str
    database: str
    user: str
    key: str


@dataclass(frozen=True)
class Finding:
    """Một loại dữ liệu đọc được tới đâu."""

    entity: str
    reason: str | None  # None là đọc được
    missing: list[str]  # trường không có ở Odoo này


class Odoo:
    """Một kết nối. Không giữ khóa trong thông báo lỗi nào."""

    def __init__(self, login: Login, client: httpx.Client | None = None):
        self.login, self.http = login, client or open_client()
        self.base = login.url.rstrip("/")
        self._version: int | None = None
        self._uid: int | None = None
        self._context: dict | None = None
        self._fields: dict[str, dict] = {}

    # ---- đường truyền

    def _post(self, path: str, body: dict, headers: Mapping[str, str] = {}) -> Any:
        try:
            r = self.http.post(self.base + path, json=body, headers=headers)
        except httpx.HTTPError as e:
            raise SourceDown("Không nối được tới Odoo") from e
        if r.is_redirect:
            raise SourceRefused("Odoo chuyển sang địa chỉ khác. Hãy nhập đúng địa chỉ hiện trên trình duyệt khi mở Odoo")
        if r.status_code in (429, 502, 503, 504):
            raise SourceDown("Odoo đang bận")
        try:
            return r.status_code, r.json()
        except ValueError:
            raise SourceRefused("Địa chỉ này trả lời không giống Odoo") from None

    def _rpc(self, service: str, method: str, args: list) -> Any:
        status, got = self._post("/jsonrpc", {"jsonrpc": "2.0", "method": "call", "id": 1, "params": {"service": service, "method": method, "args": args}})
        if not isinstance(got, dict) or status >= 400:
            raise SourceRefused("Địa chỉ này trả lời không giống Odoo")
        if error := got.get("error"):
            raise _refusal((error.get("data") or {}).get("name", "") if isinstance(error, dict) else "")
        return got.get("result")

    @property
    def version(self) -> int:
        if self._version is None:
            _, got = self._post("/web/webclient/version_info", {"jsonrpc": "2.0", "method": "call", "params": {}})
            try:
                self._version = int(str(got["result"]["server_version_info"][0]).rpartition("~")[2].rpartition("-")[2])
            except (KeyError, IndexError, TypeError, ValueError):
                raise SourceRefused("Địa chỉ này trả lời không giống Odoo") from None
        return self._version

    def _call(self, model: str, method: str, ids: list | None = None, **kwargs) -> Any:
        if self.version >= 19:
            headers = {"Authorization": f"bearer {self.login.key}", "X-Odoo-Database": self.login.database}
            status, got = self._post(f"/json/2/{model}/{method}", kwargs | ({} if ids is None else {"ids": ids}), headers)
            if status >= 400:
                raise _refusal(got.get("name", "") if isinstance(got, dict) else "", status)
            return got
        if self._uid is None:
            uid = self._rpc("common", "authenticate", [self.login.database, self.login.user, self.login.key, {}])
            if not uid:
                raise SourceRefused("Odoo không nhận tài khoản hoặc khóa API này")
            self._uid = uid
        args = [] if ids is None else [ids]
        return self._rpc("object", "execute_kw", [self.login.database, self._uid, self.login.key, model, method, args, kwargs])

    # ---- hỏi

    @property
    def context(self) -> dict:
        """Mọi công ty tài khoản này được xem. Không gửi thì Odoo chỉ trả dòng của công ty mặc định."""
        if self._context is None:
            me = self._call("res.users", "search_read", domain=[["login", "=", self.login.user]], fields=["company_ids", "lang"], limit=1)
            if not me:
                raise SourceRefused("Không thấy tên đăng nhập này trong Odoo, hoặc khóa API là của người khác")
            self._context = {"allowed_company_ids": me[0]["company_ids"]}
            if me[0].get("lang"):  # Odoo mới từ chối ngôn ngữ chưa cài, nên chỉ dùng ngôn ngữ của chính tài khoản
                self._context["lang"] = me[0]["lang"]
        return self._context

    def fields(self, model: str) -> dict[str, dict]:
        if model not in self._fields:
            self._fields[model] = self._call(model, "fields_get", attributes=["type"], context=self.context)
        return self._fields[model]

    def rows(self, model: str, domain: list, fields: list[str]) -> list[dict]:
        out: list[dict] = []
        while True:
            page = self._call(model, "search_read", domain=domain, fields=fields, order="id", limit=PAGE, offset=len(out), context=self.context)
            out += page
            if len(page) < PAGE:
                return out
            if len(out) >= MAX_ROWS:
                raise SourceRefused(f"Có hơn {MAX_ROWS:,} dòng, hãy chọn khoảng ngày ngắn hơn".replace(",", "."))

    def people(self) -> list[dict]:
        """Người dùng nội bộ của Odoo, để nối với người ở Workspace."""
        return [{"id": str(r["id"]), "name": r["name"], "email": r["login"]} for r in self.rows("res.users", [["share", "=", False]], ["name", "login"])]

    def writes(self, model: str) -> bool:
        method, kwargs = ("has_access", {"operation": "write"}) if self.version >= 18 else ("check_access_rights", {"operation": "write", "raise_exception": False})
        return bool(self._call(model, method, [] if self.version >= 18 else None, **kwargs))


def _refusal(name: str, status: int = 0) -> Exception:
    """Chỉ dựa vào loại lỗi: câu lỗi của Odoo có thể chứa dữ liệu khách."""
    kind = name.rpartition(".")[2]
    if status == 401 or kind in ("AccessDenied", "Unauthorized"):
        return SourceRefused("Odoo không nhận tài khoản hoặc khóa API này")
    if status == 403 or kind in ("AccessError", "Forbidden"):
        return SourceRefused("Tài khoản Odoo này chưa được xem loại dữ liệu này")
    if status == 404 or kind in ("KeyError", "NotFound"):
        return SourceRefused("Odoo này chưa cài phân hệ có loại dữ liệu này")
    return SourceRefused(f"Odoo từ chối câu hỏi này ({kind})" if kind.isidentifier() else "Odoo từ chối câu hỏi này")


class OdooAdapter:
    can_find_by_key = False
    read_only = True

    def __init__(self, odoo: Odoo, fields: Callable[[str], Mapping[str, Mapping[str, str]]]):
        """`fields(loại dữ liệu)`: tên chuẩn → {table, field}."""
        self.odoo, self.mapping = odoo, fields

    def read(self, entity: str, **where) -> list[dict]:
        model, names, types = self._plan(entity)
        domain = list(ONLY.get(entity, []))
        if entity == "product" and "sale_ok" not in types:
            domain = []
        for key, value in where.items():
            if value is None:
                continue
            if key not in names:
                return []  # Odoo này không có trường đó, nên không dòng nào khớp
            part = _condition(names[key], types[names[key]]["type"], key, value)
            if part is None:
                return []
            domain += part
        more = [f for f in ALSO.get(entity, ()) if f in types]
        rows = self.odoo.rows(model, domain, sorted({*names.values(), *more}))
        out = [{k: _plain(r[f], types[f]["type"], k) for k, f in names.items()} for r in rows]
        if entity == "order":
            for done, raw in zip(out, rows):
                _finish_order(done, raw)
        if entity == "visit" and "customer_id" not in names:
            self._guess_customers(out, rows)
        return out

    def write(self, entity: str, op: str, data: dict, *, key: str, by: str | None) -> dict:
        raise NotImplementedError("bản này chỉ đọc Odoo")

    def find_by_key(self, entity: str, key: str) -> dict | None:
        raise NotImplementedError("bản này chỉ đọc Odoo")

    def look_over(self, entities: list[str]) -> list[Finding]:
        """Thử từng loại dữ liệu, cho nút Kiểm tra."""
        out = []
        for entity in entities:
            declared = self.mapping(entity)
            try:
                model, names, _ = self._plan(entity)
                self.odoo._call(model, "search_read", domain=ONLY.get(entity, []), fields=["id"], limit=1, context=self.odoo.context)
                out.append(Finding(entity, None, sorted(set(declared) - set(names))))
            except SourceRefused as e:
                out.append(Finding(entity, str(e), []))
        return out

    def can_write(self, entity: str) -> bool:
        return self.odoo.writes(self._plan(entity)[0])

    def _plan(self, entity: str) -> tuple[str, dict[str, str], dict[str, dict]]:
        """(bảng, tên chuẩn → trường, kiểu các trường). Bỏ các trường Odoo này không có."""
        declared = self.mapping(entity)
        if not declared:
            raise SourceRefused("Chưa khai lấy loại dữ liệu này ở đâu trong Odoo")
        model = Counter(f["table"] for f in declared.values()).most_common(1)[0][0]
        types = self.odoo.fields(model)
        return model, {k: f["field"] for k, f in declared.items() if f["table"] == model and f["field"] in types}, types

    def _guess_customers(self, out: list[dict], rows: list[dict]) -> None:
        """Lịch hẹn không có ô khách: lấy người dự duy nhất không phải nhân viên. Không chắc thì để trống."""
        if not any("partner_ids" in r for r in rows):
            return
        staff = {r["partner_id"][0] for r in self.odoo.rows("res.users", [["share", "=", False]], ["partner_id"]) if r["partner_id"]}
        for done, raw in zip(out, rows):
            others = [p for p in raw["partner_ids"] if p not in staff]
            done["customer_id"] = str(others[0]) if len(others) == 1 else None


def _condition(field: str, kind: str, key: str, value: Any) -> list | None:
    """None: không dòng nào khớp được."""
    if isinstance(value, tuple):
        first, last = (v and date.fromisoformat(str(v)[:10]) for v in value)
        if kind == "datetime":  # Odoo giữ giờ quốc tế, người dùng nói ngày Việt Nam
            start = first and _utc(first)
            end = last and _utc(last + timedelta(days=1))
            return ([[field, ">=", start]] if start else []) + ([[field, "<", end]] if end else [])
        return ([[field, ">=", first.isoformat()]] if first else []) + ([[field, "<=", last.isoformat()]] if last else [])
    many = value if isinstance(value, list) else [value]
    if field == "id" or kind == "many2one":
        many = [int(v) for v in many if str(v).isascii() and str(v).isdigit()]
        if not many:
            return None
    return [[field, "in", many]]


def _utc(day: date) -> str:
    return datetime.combine(day, time(), LOCAL).astimezone(UTC).strftime("%Y-%m-%d %H:%M:%S")


def _plain(value: Any, kind: str, key: str) -> Any:
    if kind == "boolean":
        return value
    if value is False or value is None:
        return None  # Odoo trả False cho ô trống
    if kind == "many2one":
        return value[1] if key == "warehouse_id" else str(value[0])
    if key == "id" or key.endswith("_id"):
        return str(value)
    if kind == "datetime":
        return datetime.fromisoformat(value).replace(tzinfo=UTC).astimezone(LOCAL).isoformat()
    return value


def _finish_order(order: dict, raw: dict) -> None:
    order["status"] = "done" if raw.get("delivery_status") == "full" and raw.get("state") != "cancel" else STATES.get(raw.get("state"), raw.get("state"))
    rate = raw.get("currency_rate")
    if rate and rate != 1:  # đơn bằng ngoại tệ: đổi về tiền của công ty theo tỷ giá của chính đơn đó
        for k in ("amount", "revenue", "amount_to_invoice"):
            if order.get(k) is not None:
                order[k] = round(order[k] / rate)
