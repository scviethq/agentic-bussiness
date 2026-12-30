"""Đọc và ghi Odoo. Odoo 19 trở lên đi đường JSON-2; bản cũ hơn đi đường /jsonrpc. Chỉ ghi đơn bán và giữ hàng, và chỉ
khi quản trị đã bật cho phép ghi.

Tên bảng và trường lấy từ khai báo adapter, cộng phần công ty khai riêng, nên trường riêng của khách không cần sửa code.
"""

from __future__ import annotations

import html
from collections import Counter
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import httpx

from .base import LOCAL, ResultUnknown, SourceDown, SourceRefused
from .outbound import open_client

PAGE, MAX_ROWS = 1000, 20_000
WRITABLE = frozenset({"order", "reservation"})
#: Ô "Chứng từ gốc" của đơn bán giữ mã hồ sơ, để tìm lại khi không biết đã ghi chưa. Ô này không in ra báo giá.
KEY = "origin"
NOBODY = "Chưa biết người gửi là ai trong Odoo. Quản trị chọn ở trang Người dùng"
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

    def _post(self, path: str, body: dict, headers: Mapping[str, str] = {}, writes: bool = False) -> Any:
        """`writes`: lệnh có ghi. Đã gửi đi mà không nhận được trả lời thì Odoo có thể đã ghi rồi, không được coi là chưa."""
        try:
            r = self.http.post(self.base + path, json=body, headers=headers)
        except httpx.HTTPError as e:
            if writes and not isinstance(e, (httpx.ConnectError, httpx.ConnectTimeout, httpx.PoolTimeout)):
                raise ResultUnknown("Mất liên lạc với Odoo lúc đang ghi") from e
            raise SourceDown("Không nối được tới Odoo") from e
        if r.is_redirect:
            raise SourceRefused("Odoo chuyển sang địa chỉ khác. Hãy nhập đúng địa chỉ hiện trên trình duyệt khi mở Odoo")
        if writes and r.status_code in (502, 503, 504):
            raise ResultUnknown("Odoo không trả lời lúc đang ghi")
        if r.status_code in (429, 502, 503, 504):
            raise SourceDown("Odoo đang bận")
        try:
            return r.status_code, r.json()
        except ValueError:
            if writes:
                raise ResultUnknown("Odoo trả lời không rõ lúc đang ghi") from None
            raise SourceRefused("Địa chỉ này trả lời không giống Odoo") from None

    def _rpc(self, service: str, method: str, args: list, writes: bool = False) -> Any:
        status, got = self._post("/jsonrpc", {"jsonrpc": "2.0", "method": "call", "id": 1, "params": {"service": service, "method": method, "args": args}}, writes=writes)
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

    def _call(self, model: str, method: str, ids: list | None = None, writes: bool = False, **kwargs) -> Any:
        if self.version >= 19:
            headers = {"Authorization": f"bearer {self.login.key}", "X-Odoo-Database": self.login.database}
            status, got = self._post(f"/json/2/{model}/{method}", kwargs | ({} if ids is None else {"ids": ids}), headers, writes)
            if status >= 400:
                raise _refusal(got.get("name", "") if isinstance(got, dict) else "", status)
            return got
        if self._uid is None:
            uid = self._rpc("common", "authenticate", [self.login.database, self.login.user, self.login.key, {}])
            if not uid:
                raise SourceRefused("Odoo không nhận tài khoản hoặc khóa API này")
            self._uid = uid
        # Bản cũ: tên tham số của create và write mỗi phân hệ đặt một kiểu, nên đưa theo vị trí.
        args = ([] if ids is None else [ids]) + [kwargs.pop(k) for k in ("vals_list", "vals") if k in kwargs]
        return self._rpc("object", "execute_kw", [self.login.database, self._uid, self.login.key, model, method, args, kwargs], writes)

    def do(self, model: str, method: str, ids: list[int] | None = None, context: Mapping = {}, **kwargs) -> Any:
        """Một lệnh ghi. Odoo báo lỗi thì chắc chắn lệnh này chưa ghi gì, vì Odoo tự lùi cả lệnh."""
        try:
            return self._call(model, method, ids, writes=True, context={**self.context, **context}, **kwargs)
        except SourceRefused as e:
            raise SourceRefused(str(e).replace("chưa được xem", "chưa được ghi").replace("từ chối câu hỏi này", "không cho ghi")) from e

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

    def rows(self, model: str, domain: list, fields: list[str], first: int | None = None) -> list[dict]:
        """`first`: chỉ lấy ngần ấy dòng đầu."""
        if first:
            return self._call(model, "search_read", domain=domain, fields=fields, order="id", limit=first, offset=0, context=self.context)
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
    can_find_by_key = True

    def __init__(self, odoo: Odoo, fields: Callable[[str], Mapping[str, Mapping[str, str]]], may_write: bool = False, person: Callable[[str], str | None] = lambda _: None):
        """`fields(loại dữ liệu)`: tên chuẩn → {table, field}. `person(mã người dùng)`: mã của người đó trong Odoo."""
        self.odoo, self.mapping, self.may_write, self.person = odoo, fields, may_write, person

    def refuses_to_write(self, entity: str, by: str | None = None) -> str | None:
        if not self.may_write:
            return "Quản trị chưa bật cho phép ghi ở trang Kết nối"
        if entity not in WRITABLE:
            return "Bản này chưa ghi được loại dữ liệu này vào Odoo"
        return NOBODY if by is not None and self.person(by) is None else None

    def read(self, entity: str, **where) -> list[dict]:
        if entity == "reservation":
            return self._reservations(where)
        return self._read(entity, where)

    def search(self, entity: str, keys: list[str], words: list[str], limit: int) -> list[dict]:
        """Để Odoo tự tìm: mỗi từ phải có trong một trong các ô `keys`."""
        return self._read(entity, {}, keys, words, limit)

    def _read(self, entity: str, where: dict, keys: list[str] = [], words: list[str] = [], limit: int | None = None) -> list[dict]:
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
        text = [names[k] for k in keys if k in names and types[names[k]]["type"] in ("char", "text")]
        if words and not text:
            return []
        for word in words:
            domain += ["|"] * (len(text) - 1) + [[f, "ilike", word] for f in text]
        more = [f for f in ALSO.get(entity, ()) if f in types]
        rows = self.odoo.rows(model, domain, sorted({*names.values(), *more}), limit)
        out = [{k: _plain(r[f], types[f]["type"], k) for k, f in names.items()} for r in rows]
        if entity == "order":
            for done, raw in zip(out, rows):
                _finish_order(done, raw)
        if entity == "visit" and "customer_id" not in names:
            self._guess_customers(out, rows)
        return out

    # ---- ghi

    def write(self, entity: str, op: str, data: dict, *, key: str, by: str | None) -> dict:
        if why := self.refuses_to_write(entity):
            raise SourceRefused(why)
        match entity, op:
            case "order", "create":
                return self._create_order(data, key, by)
            case "order", "cancel":
                return self._cancel_order(data)
            case "reservation", "create":
                return self._reserve(data)
            case "reservation", "cancel":
                return self._release(data)
        raise SourceRefused("Bản này chưa ghi được thay đổi này vào Odoo")

    def find_by_key(self, entity: str, key: str) -> dict | None:
        """Đơn đã tạo mà chưa kịp xác nhận thì kèm `unfinished`: gọi `write` lần nữa với cùng khóa để làm nốt."""
        if entity != "order":  # giữ hàng thì làm lại không sao: hàng đã giữ cho đơn đó thì không giữ thêm
            return None
        found = self.odoo.rows("sale.order", [[KEY, "=", key]], ["state"])
        if not found:
            return None
        if len(found) > 1:
            raise SourceRefused("Có hơn một đơn trong Odoo mang cùng mã hồ sơ này. Hãy xem ở Odoo rồi hủy bớt")
        made = {"order_id": str(found[0]["id"])}
        return made | ({"unfinished": True} if found[0]["state"] in ("draft", "sent") else {})

    def _create_order(self, data: dict, key: str, by: str | None) -> dict:
        """Tạo nháp, đối chiếu số tiền, rồi mới xác nhận. Không khớp thì xóa nháp và nói rõ."""
        if (old := self.find_by_key("order", key)) and "unfinished" not in old:
            return data | old
        if old:
            order = int(old["order_id"])
        else:
            order = _one_id(self.odoo.do("sale.order", "create", vals_list=[self._new_order(data, key, by)],
                                          context={"mail_auto_subscribe_no_notify": True}))  # người bán chính là người vừa gửi đơn, khỏi gửi thư báo
        try:
            self._same_amount(order, data["amount"])
            self.odoo.do("sale.order", "action_confirm", [order])
            if self._state(order) in ("draft", "sent", "cancel", None):
                raise SourceRefused("Odoo không xác nhận được đơn này. Hãy thử tạo một đơn tương tự trong Odoo để xem lý do")
        except SourceRefused as e:
            self._drop_draft(order)
            raise e
        except SourceDown as e:  # nháp đã có ở nguồn, nên không được coi là chưa ghi gì
            raise ResultUnknown("Mất liên lạc với Odoo khi đơn còn là nháp") from e
        return data | {"order_id": str(order)}

    def _new_order(self, data: dict, key: str, by: str | None) -> dict:
        prices = {r["id"]: r["lst_price"] for r in self.odoo.rows("product.product", [["id", "in", [_number(x["product_id"]) for x in data["items"]]]], ["lst_price"])}
        if any(_number(x["product_id"]) not in prices for x in data["items"]):
            raise SourceRefused("Có mặt hàng không còn trong Odoo")
        # Ghi thẳng giá đã báo cho người duyệt. Để Odoo tự tính lại theo bảng giá thì đơn có thể khác số đã duyệt.
        lines = [{"product_id": _number(x["product_id"]), "product_uom_qty": x["quantity"], "price_unit": prices[_number(x["product_id"])], "discount": data.get("discount") or 0} for x in data["items"]]
        vals: dict[str, Any] = {"partner_id": _number(data["customer_id"]), KEY: key, "order_line": [[0, 0, x] for x in lines]}
        if data.get("note"):
            vals["note"] = html.escape(data["note"])
        if by is not None:
            who = self.person(by)
            if who is None:
                raise SourceRefused(NOBODY)
            seller = self.odoo.rows("res.users", [["id", "=", _number(who)]], ["company_id"])
            if not seller:
                raise SourceRefused("Người gửi không còn trong Odoo. Quản trị chọn lại ở trang Người dùng")
            vals |= {"user_id": seller[0]["id"], "company_id": seller[0]["company_id"][0]}
        return vals

    def _same_amount(self, order: int, wanted: int) -> None:
        [made] = self.odoo.rows("sale.order", [["id", "=", order]], ["amount_untaxed", "amount_total", *self._rate()])
        rate = made.get("currency_rate") or 1
        got = [made["amount_untaxed"] / rate, made["amount_total"] / rate]
        if all(abs(x - wanted) > 1 for x in got):  # giá trong bảng giá có thể đã gồm thuế, nên khớp một trong hai là được
            say = lambda n: f"{n:,.0f}".replace(",", ".")
            raise SourceRefused(f"Odoo tính đơn này ra {say(got[0])}, khác số {say(wanted)} đã báo, nên chưa ghi. Hãy xem lại giá và loại tiền của khách trong Odoo")

    def _rate(self) -> list[str]:
        return ["currency_rate"] if "currency_rate" in self.odoo.fields("sale.order") else []

    def _state(self, order: int) -> str | None:
        found = self.odoo.rows("sale.order", [["id", "=", order]], ["state"])
        return found[0]["state"] if found else None

    def _drop_draft(self, order: int) -> None:
        """Hủy đơn nháp do chính mình vừa tạo và gỡ mã hồ sơ khỏi nó, để lần sau không nhầm nó là đơn đã ghi. Không xóa,
        vì nhân viên bán hàng của Odoo không có quyền xóa đơn. Không hủy được thì phải để người xem, đừng nói là chưa ghi gì."""
        try:
            if self._state(order) in ("draft", "sent"):
                self.odoo.do("sale.order", "write", [order], vals={KEY: False})
                self.odoo.do("sale.order", "action_cancel", [order], context={"disable_cancel_warning": True})
        except (SourceRefused, SourceDown) as e:
            raise ResultUnknown("Còn một đơn nháp trong Odoo chưa bỏ được") from e

    def _cancel_order(self, data: dict) -> dict:
        order = _number(data["order_id"])
        state = self._state(order)
        if state is None:
            raise SourceRefused("Không thấy đơn này trong Odoo")
        if state != "cancel":
            self.odoo.do("sale.order", "action_cancel", [order], context={"disable_cancel_warning": True})
            if self._state(order) != "cancel":
                raise SourceRefused("Odoo không cho hủy đơn này, có thể đơn đã khóa hoặc đã giao. Hãy xử lý trong Odoo")
        return data

    # Odoo giữ hàng ngay khi xác nhận đơn, trên phiếu giao của đơn đó. Kho đặt "giữ bằng tay" thì phải bấm hộ.

    def _moves(self, data: dict) -> list[dict]:
        where = [["picking_id.sale_id", "=", _number(data["order_id"])], ["state", "not in", ["cancel", "done"]]]
        if data.get("product_id"):
            where.append(["product_id", "=", _number(data["product_id"])])
        return self.odoo.rows("stock.move", where, ["picking_id", "picking_type_id", "quantity", "product_id"])

    def _held(self, where: dict) -> dict[str, float]:
        """Mặt hàng → số đang giữ. Kho giao nhiều bước có một phiếu cho mỗi bước, nên lấy bước giữ được nhiều nhất chứ không cộng."""
        steps: Counter = Counter()
        for m in self._moves(where):
            steps[str(m["product_id"][0]), m["picking_type_id"][0]] += m["quantity"]
        out: dict[str, float] = {}
        for (product, _), n in steps.items():
            out[product] = max(n, out.get(product, 0))
        return out

    def _reservations(self, where: dict) -> list[dict]:
        if not where.get("order_id"):
            raise SourceRefused("Phải nói rõ đơn nào mới xem được hàng đang giữ")
        return [{"order_id": where["order_id"], "product_id": p, "quantity": n} for p, n in self._held(where).items() if n]

    def _reserve(self, data: dict) -> dict:
        held = lambda: self._held(data).get(str(data["product_id"]), 0)
        if held() < data["quantity"]:
            for picking in {m["picking_id"][0] for m in self._moves(data)}:
                self.odoo.do("stock.picking", "action_assign", [picking])
        if held() < data["quantity"]:
            raise SourceRefused("Odoo chưa giữ đủ hàng cho đơn này. Hãy xem phiếu giao trong Odoo")
        return data

    def _release(self, data: dict) -> dict:
        for picking in {m["picking_id"][0] for m in self._moves(data) if m["quantity"]}:
            self.odoo.do("stock.picking", "do_unreserve", [picking])
        return data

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


def _number(value: Any) -> int:
    if not (str(value).isascii() and str(value).isdigit()):
        raise SourceRefused("Mã này không phải của Odoo")
    return int(value)


def _one_id(made: Any) -> int:
    return made[0] if isinstance(made, list) else made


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
