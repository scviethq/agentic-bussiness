"""Ghi vào một Odoo thật dựng tạm: đơn bán và giữ hàng."""
import json
import os
import uuid
from pathlib import Path

import httpx
import pytest

from adapters import ResultUnknown, SourceRefused
from adapters.odoo import KEY, Login, Odoo, OdooAdapter


pytestmark = pytest.mark.odoo
DECLARED = json.loads((Path(__file__).resolve().parents[3] / "schemas/adapter/v1/adapters/odoo.json").read_text())["entities"]


@pytest.fixture(scope="module")
def seed():
    return json.loads(os.environ["ODOO_SEED"])


def say_why(response):
    """Lý do Odoo từ chối, chỉ in ở máy thử: dữ liệu ở đây đều bịa."""
    body = response.read()
    if b'"error"' in body or response.status_code >= 400:
        print("ODOO:", body.decode()[-1500:])


def connect(seed, client=None, may_write=True, login="ghi@example.vn", key="write_key"):
    client = client or httpx.Client(timeout=60)
    client.event_hooks = {"response": [say_why]}
    people = {"lan": seed["seller"], "nam": seed["seller_two"]}
    return OdooAdapter(Odoo(Login(os.environ["ODOO_URL"], "thu", login, seed[key]), client), lambda e: DECLARED[e].get("fields", {}), may_write, people.get)


@pytest.fixture(scope="module")
def odoo(seed):
    return connect(seed)


def order(seed, quantity=1, discount=10, product="product", price=100_000, **more):
    return {"customer_id": seed["customer"], "items": [{"product_id": seed[product], "quantity": quantity}], "discount": discount, "note": "a < b", "status": "confirmed",
            "amount": round(price * quantity * (1 - discount / 100))} | more


def raw(odoo, key, *fields):
    return odoo.odoo.rows("sale.order", [[KEY, "=", key]], list(fields))


def new_key():
    return f"{uuid.uuid4()}:dat_don:1"


def test_order_in_the_seller_name(odoo, seed):
    key = new_key()
    made = odoo.write("order", "create", order(seed), key=key, by="lan")
    [row] = raw(odoo, key, "state", "user_id", "amount_untaxed", "company_id", "note")
    assert (str(row["id"]), row["state"], str(row["user_id"][0]), row["amount_untaxed"], row["company_id"][0]) == (made["order_id"], "sale", seed["seller"], 90_000, seed["companies"][0])
    assert "a &lt; b" in row["note"]
    assert odoo.find_by_key("order", key) == {"order_id": made["order_id"]} and odoo.find_by_key("order", new_key()) is None
    assert odoo.write("order", "create", order(seed), key=key, by="lan")["order_id"] == made["order_id"] and len(raw(odoo, key, "id")) == 1
    [seen] = odoo.read("order", order_id=made["order_id"])
    assert (seen["amount"], seen["status"], seen["seller"]) == (90_000, "confirmed", seed["seller"])


def test_order_goes_to_the_company_of_the_seller(odoo, seed):
    key = new_key()
    odoo.write("order", "create", order(seed), key=key, by="nam")
    assert raw(odoo, key, "company_id")[0]["company_id"][0] == seed["companies"][1]


def test_tax_does_not_look_like_a_wrong_price(odoo, seed):
    odoo.write("order", "create", order(seed, product="taxed", price=50_000, discount=0), key=new_key(), by="lan")


def test_nothing_is_left_when_refused(odoo, seed):
    key = new_key()
    with pytest.raises(SourceRefused, match="khác số 70.000"):
        odoo.write("order", "create", order(seed, amount=70_000), key=key, by="lan")
    with pytest.raises(SourceRefused, match="là ai trong Odoo"):
        odoo.write("order", "create", order(seed), key=key, by="la")
    assert raw(odoo, key, "id") == []


def test_reader_and_switch(seed):
    with pytest.raises(SourceRefused, match="chưa bật"):
        connect(seed, may_write=False).write("order", "create", order(seed), key=new_key(), by="lan")
    assert connect(seed, may_write=True).refuses_to_write("customer")


class Flaky(httpx.BaseTransport):
    """Odoo nhận lệnh và làm, nhưng câu trả lời của `method` không về tới nơi."""

    def __init__(self, method):
        self.method, self.real = method, httpx.HTTPTransport()

    def handle_request(self, request):
        answer = self.real.handle_request(request)
        if self.method and self.method.encode() in request.url.raw_path + request.read():
            answer.read()
            self.method = None
            raise httpx.ReadTimeout("mất", request=request)
        return answer


@pytest.mark.parametrize("lost", ["create", "action_confirm"])
def test_lost_answer_never_makes_two_orders(seed, lost):
    key, shaky = new_key(), connect(seed, httpx.Client(transport=Flaky(lost), timeout=60))
    _ = shaky.odoo.context
    with pytest.raises(ResultUnknown):
        shaky.write("order", "create", order(seed), key=key, by="lan")
    found = shaky.find_by_key("order", key)
    assert ("unfinished" in found) == (lost == "create")
    made = shaky.write("order", "create", order(seed), key=key, by="lan")
    assert [(str(r["id"]), r["state"]) for r in raw(shaky, key, "state")] == [(made["order_id"], "sale")]


def test_reserve_release_cancel(odoo, seed):
    key = new_key()
    made = odoo.write("order", "create", order(seed, quantity=2), key=key, by="lan")
    want = {"order_id": made["order_id"], "product_id": seed["product"], "quantity": 2}
    assert odoo.read("reservation", order_id=made["order_id"], product_id=seed["product"]) == [want]  # Odoo giữ ngay khi xác nhận
    odoo.write("reservation", "cancel", want, key="x", by=None)
    assert odoo.read("reservation", order_id=made["order_id"]) == []
    odoo.write("reservation", "create", want, key="y", by=None)
    assert odoo.read("reservation", order_id=made["order_id"]) == [want]
    for _ in range(2):  # hủy hai lần không sao
        odoo.write("order", "cancel", {"order_id": made["order_id"], "reason": "thử"}, key="z", by="lan")
    assert raw(odoo, key, "state")[0]["state"] == "cancel" and odoo.read("reservation", order_id=made["order_id"]) == []
    big = odoo.write("order", "create", order(seed, quantity=500), key=new_key(), by="lan")
    with pytest.raises(SourceRefused, match="chưa giữ đủ"):
        odoo.write("reservation", "create", {**want, "order_id": big["order_id"], "quantity": 500}, key="t", by=None)
    odoo.write("order", "cancel", {"order_id": big["order_id"]}, key="u", by=None)
