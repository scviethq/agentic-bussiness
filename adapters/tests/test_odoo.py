"""Cách hỏi Odoo và cách hiểu câu trả lời, với một Odoo giả nói đúng hai kiểu đường truyền."""
import json

import httpx
import pytest

from adapters.base import SourceDown, SourceRefused
from adapters.odoo import Login, Odoo, OdooAdapter
from adapters.outbound import open_client

LOGIN = Login("https://odoo.example.vn/", "cty", "doc@example.vn", "khoa-bi-mat")
ORDER = {k: {"table": "sale.order", "field": f} for k, f in {
    "order_id": "id", "order_code": "name", "customer_id": "partner_id", "status": "state", "amount": "amount_total", "revenue": "amount_untaxed",
    "ordered_at": "date_order", "promised_at": "commitment_date", "seller": "user_id", "note": "x_khong_co"}.items()}
TYPES = {
    "sale.order": {"id": "integer", "name": "char", "partner_id": "many2one", "state": "selection", "amount_total": "monetary", "amount_untaxed": "monetary",
                   "date_order": "datetime", "commitment_date": "datetime", "user_id": "many2one", "currency_rate": "float", "delivery_status": "selection"},
    "calendar.event": {"id": "integer", "start": "datetime", "user_id": "many2one", "name": "char", "partner_ids": "many2many"},
    "res.users": {"id": "integer", "partner_id": "many2one"},
}
SALE = {"id": 7, "name": "S0007", "partner_id": [12, "Đại lý A"], "state": "sale", "amount_total": 1100.0, "amount_untaxed": 1000.0,
        "date_order": "2026-12-29 18:30:00", "commitment_date": False, "user_id": [5, "Lan"], "currency_rate": 1.0, "delivery_status": "pending"}


class FakeOdoo:
    def __init__(self, version: int = 19):
        self.version, self.rows, self.asked, self.fail = version, {"sale.order": [SALE]}, [], None

    def __call__(self, request: httpx.Request) -> httpx.Response:
        body, path = json.loads(request.content), request.url.path
        if path == "/web/webclient/version_info":
            return httpx.Response(200, json={"result": {"server_version_info": [f"saas~{self.version}" if self.version == 18 else self.version, 0, 0, "final", 0, ""]}})
        if path == "/jsonrpc":
            assert self.version < 19
            service, method, args = (body["params"][k] for k in ("service", "method", "args"))
            if service == "common":
                return httpx.Response(200, json={"result": 5 if args[2] == LOGIN.key else False})
            _, uid, key, model, method, pos, kwargs = args
            assert (uid, key, pos) == (5, LOGIN.key, [])
            if self.fail:
                return httpx.Response(200, json={"error": {"message": "x", "data": {"name": self.fail[1], "message": "Khách Nguyễn Văn A"}}})
            return httpx.Response(200, json={"result": self.answer(model, method, kwargs)})
        assert request.headers["authorization"] == f"bearer {LOGIN.key}" and request.headers["x-odoo-database"] == "cty"
        if self.fail:
            return httpx.Response(self.fail[0], json={"name": self.fail[1], "message": "Khách Nguyễn Văn A"})
        _, _, _, model, method = path.split("/")
        return httpx.Response(200, json=self.answer(model, method, body))

    def answer(self, model: str, method: str, kw: dict):
        if method == "fields_get":
            return {f: {"type": t} for f, t in TYPES[model].items()}
        if model == "res.users" and "company_ids" in kw["fields"]:
            return [{"id": 5, "company_ids": [1, 3], "lang": "en_US"}]
        self.asked.append((model, kw))
        return self.rows.get(model, [])[kw.get("offset", 0):][:kw["limit"]]


def adapter(fake: FakeOdoo, mapping=ORDER) -> OdooAdapter:
    return OdooAdapter(Odoo(LOGIN, httpx.Client(transport=httpx.MockTransport(fake))), lambda entity: mapping)


@pytest.mark.parametrize("version", [17, 18, 19])
def test_an_order_reads_the_same_on_every_version(version):
    fake = FakeOdoo(version)
    assert adapter(fake).read("order", ordered_at=("2026-12-30", "2026-12-31"), seller=["5", "không phải số"], customer_id=None) == [{
        "order_id": "7", "order_code": "S0007", "customer_id": "12", "status": "confirmed", "amount": 1100.0, "revenue": 1000.0,
        "ordered_at": "2026-12-30T01:30:00+07:00", "promised_at": None, "seller": "5"}]
    model, asked = fake.asked[0]
    assert asked["domain"] == [["date_order", ">=", "2026-12-29 17:00:00"], ["date_order", "<", "2026-12-31 17:00:00"], ["user_id", "in", [5]]]
    assert asked["context"]["allowed_company_ids"] == [1, 3] and asked["context"]["lang"] == "en_US" and "x_khong_co" not in asked["fields"]


def test_nothing_matches_what_the_source_cannot_hold():
    fake = FakeOdoo()
    assert adapter(fake).read("order", seller=["NV-01"]) == adapter(fake).read("order", note="x") == adapter(fake).read("order", seller=[]) == []
    assert fake.asked == []


def test_odoo_does_the_searching():
    fake = FakeOdoo()
    adapter(fake).search("order", ["order_code", "note", "ordered_at"], ["S00", "7"], 20)
    adapter(fake).search("order", ["order_code"], [], 20)
    found, everything = (kw for _, kw in fake.asked)
    assert found["domain"] == [["name", "ilike", "S00"], ["name", "ilike", "7"]] and found["limit"] == everything["limit"] == 20
    assert everything["domain"] == [] and adapter(fake).search("order", ["ordered_at"], ["x"], 20) == []


def test_status_and_foreign_currency():
    fake = FakeOdoo()
    fake.rows["sale.order"] = [SALE | {"delivery_status": "full"}, SALE | {"state": "cancel", "delivery_status": "full"}, SALE | {"state": "draft", "currency_rate": 0.00004}]
    got = adapter(fake).read("order")
    assert [r["status"] for r in got] == ["done", "cancelled", "draft"] and got[2]["revenue"] == 25_000_000


def test_reads_page_by_page_and_refuses_too_much():
    fake = FakeOdoo()
    fake.rows["sale.order"] = [SALE | {"id": i} for i in range(2500)]
    assert len({r["order_id"] for r in adapter(fake).read("order")}) == 2500
    fake.rows["sale.order"] = [SALE | {"id": i} for i in range(21_000)]
    with pytest.raises(SourceRefused, match="20.000"):
        adapter(fake).read("order")


def test_visit_customer_is_the_only_guest_who_is_not_staff():
    fake, visit = FakeOdoo(), {"id": 1, "start": "2026-12-30 02:00:00", "user_id": [5, "Lan"], "name": "Thăm"}
    fake.rows = {"res.users": [{"id": 5, "partner_id": [50, "Lan"]}],
                 "calendar.event": [visit | {"partner_ids": p} for p in ([50, 12], [50], [50, 12, 13])]}
    fields = {k: {"table": "calendar.event", "field": f} for k, f in {"id": "id", "start_at": "start", "owner": "user_id", "title": "name"}.items()}
    assert [r["customer_id"] for r in adapter(fake, fields).read("visit")] == ["12", None, None]


@pytest.mark.parametrize("version", [17, 19])
@pytest.mark.parametrize("status, name, said", [(401, "werkzeug.exceptions.Unauthorized", "khóa API"), (403, "odoo.exceptions.AccessError", "chưa được xem"),
                                                (404, "werkzeug.exceptions.NotFound", "chưa cài"), (500, "builtins.ValueError", "từ chối")])
def test_refusals_never_repeat_what_odoo_said(version, status, name, said):
    fake = FakeOdoo(version)
    fake.fail = (status, name)
    with pytest.raises(SourceRefused, match=said) as e:
        adapter(fake).read("order")
    assert "Nguyễn" not in str(e.value) and LOGIN.key not in repr(e.value)


def test_unreachable_and_wrong_address():
    def dead(request):
        raise httpx.ConnectError("x")

    for answer, error in ((dead, SourceDown), (lambda r: httpx.Response(503), SourceDown), (lambda r: httpx.Response(200, text="<html>"), SourceRefused),
                          (lambda r: httpx.Response(301, headers={"location": "https://khac.example.vn"}), SourceRefused)):
        with pytest.raises(error):
            Odoo(LOGIN, httpx.Client(transport=httpx.MockTransport(answer))).version


@pytest.mark.parametrize("host", ["127.0.0.1", "localhost", "10.0.0.5", "169.254.169.254", "[::1]", "[::ffff:127.0.0.1]", "2130706433"])
def test_cannot_be_pointed_at_the_server_itself(host, monkeypatch):
    monkeypatch.delenv("ALLOW_PRIVATE_SOURCES", raising=False)
    with pytest.raises(SourceRefused, match="mạng nội bộ"):
        open_client().get(f"http://{host}:55433/")


def test_operator_can_allow_a_private_address(monkeypatch):
    monkeypatch.setenv("ALLOW_PRIVATE_SOURCES", "1")
    with pytest.raises(httpx.ConnectError):
        open_client().get("http://127.0.0.1:9/")
