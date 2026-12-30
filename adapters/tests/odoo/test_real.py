"""Hỏi một Odoo thật. Biến ODOO_URL và ODOO_SEED do .github/workflows/odoo.yml đặt."""
import json
import os
from datetime import date, timedelta
from pathlib import Path

import pytest

from adapters import SourceRefused
from adapters.odoo import Login, Odoo, OdooAdapter

pytestmark = pytest.mark.odoo
DECLARED = json.loads((Path(__file__).resolve().parents[3] / "schemas/adapter/v1/adapters/odoo.json").read_text())["entities"]


@pytest.fixture(scope="module")
def seed():
    return json.loads(os.environ["ODOO_SEED"])


@pytest.fixture(scope="module")
def odoo(seed):
    return Odoo(Login(os.environ["ODOO_URL"], "thu", "doc@example.vn", seed["key"]))


@pytest.fixture(scope="module")
def source(odoo):
    return OdooAdapter(odoo, lambda entity: DECLARED[entity].get("fields", {}))


def test_version(odoo):
    assert odoo.version == int(os.environ["ODOO_VERSION"])


def test_orders_of_both_companies(source, seed):
    today = date.today()
    got = {r["order_code"]: r for r in source.read("order", seller=[seed["seller"]], ordered_at=((today - timedelta(days=2)).isoformat(), (today + timedelta(days=2)).isoformat()))}
    assert set(got) == set(seed["orders"])
    assert [got[c]["amount"] for c in seed["orders"]] == seed["amounts"]
    assert [got[c]["status"] for c in seed["orders"]] == ["confirmed", "confirmed", "draft"]
    assert {r["customer_id"] for r in got.values()} == {seed["customer"]} and got[seed["orders"][0]]["ordered_at"].endswith("+07:00")
    assert source.read("order", seller=["999999"]) == []


def test_customer_product_stock(source, seed):
    assert source.read("customer", customer_id=[seed["customer"]])[0]["name"] == "Dai ly A"
    product = source.read("product", product_id=seed["product"])[0]
    assert (product["product_code"], product["price"]) == ("A1", 100000)
    assert [c["name"] for c in source.search("customer", ["name"], ["ly", "DAI"], 5)] == ["Dai ly A"]
    assert seed["product"] in {p["product_id"] for p in source.search("product", ["product_name", "product_code"], ["a1"], 20)}
    assert source.search("product", ["product_name", "product_code"], ["a1", "khong-co-chu-nay"], 20) == []
    stock = source.read("stock", product_id=seed["product"])
    assert (sum(s["on_hand"] for s in stock), sum(s["reserved"] for s in stock), sum(s["available"] for s in stock)) == (10, 3, 7)


def test_receivable_and_visit(source, seed):
    owed = source.read("receivable", customer_id=seed["customer"])
    assert sum(r["amount"] for r in owed) == seed["owed"] and all(r["due_date"] < date.today().isoformat() for r in owed)
    visit = source.read("visit", owner=[seed["seller"]])
    assert [v["customer_id"] for v in visit] == [seed["customer"]]


def test_look_over_and_people(source, odoo, seed):
    found = {f.entity: f for f in source.look_over(["order", "customer", "product", "stock", "receivable", "visit"])}
    assert {k: f.reason for k, f in found.items() if f.reason} == {}, found
    print({k: f.missing for k, f in found.items() if f.missing})
    assert {"id": seed["seller"], "name": "Lan", "email": "lan@example.vn"} in odoo.people()
    assert odoo.writes("sale.order") is True and odoo.writes("account.move.line") is False


def test_wrong_key(odoo):
    with pytest.raises(SourceRefused, match="khóa API"):
        Odoo(Login(odoo.login.url, "thu", "doc@example.vn", "sai")).context
