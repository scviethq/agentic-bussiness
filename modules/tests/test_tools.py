import json
from pathlib import Path

import pytest

from modules import TOOLS, ToolRefused, WriteTool

MANIFESTS = Path(__file__).resolve().parents[2] / "schemas" / "module" / "v1" / "modules"
DECLARED = {f"{m['key']}.{k}": t for m in (json.loads(p.read_text(encoding="utf-8")) for p in MANIFESTS.glob("*.json")) for k, t in m.get("tools", {}).items()}
LINES = [{"product_id": "SP-1", "quantity": 3}]


def test_quote_rounds_once_and_flags_the_floor(ask):
    # 3 × 333.333 giảm 5% là 949.999,05; đơn giá còn 316.666,35, dưới giá sàn 320.000
    assert ask("sales.quote_order", customer_id="KH-1", items=LINES, discount=5) == {"total": 949_999, "below_floor": True}
    assert ask("sales.quote_order", customer_id="KH-1", items=LINES, discount=0) == {"total": 999_999, "below_floor": False}


def test_half_a_dong_rounds_up(ask):
    assert ask("sales.quote_order", customer_id="KH-1", items=[{"product_id": "SP-1", "quantity": 1.5}])["total"] == 500_000  # 499.999,5


def test_product_without_a_floor_price(ask):
    assert ask("sales.quote_order", customer_id="KH-1", items=[{"product_id": "SP-2", "quantity": 1}], discount=90)["below_floor"] is False


@pytest.mark.parametrize("items, discount, said", [
    ([{"product_id": "SP-9", "quantity": 1}], 0, "SP-9"),
    ([{"product_id": "SP-1", "quantity": 0}], 0, "số lượng"),
    ([{"product_id": "SP-1", "quantity": -1}], 0, "số lượng"),
    ([{"product_id": "SP-1", "quantity": "3"}], 0, "số lượng"),
    ([{"product_id": "SP-1", "quantity": True}], 0, "số lượng"),
    ([{"quantity": 1}], 0, "mã hàng"),
    (["SP-1"], 0, "mã hàng"),
    ([], 0, "mặt hàng"),
    (LINES, 101, "Chiết khấu"),
    (LINES, -1, "Chiết khấu"),
])
def test_bad_order_lines_are_refused_in_words(ask, items, discount, said):
    for tool in ("sales.quote_order", "sales.create_order"):
        with pytest.raises(ToolRefused, match=said):
            ask(tool, customer_id="KH-1", items=items, discount=discount)


def test_order_carries_the_amount_the_tool_worked_out(ask):
    data = ask("sales.create_order", customer_id="KH-1", items=LINES, discount=5)
    assert (data["amount"], data["customer_id"], data["items"]) == (949_999, "KH-1", LINES)


def test_open_orders_leave_out_invoiced_cancelled_and_this_one(ask):
    assert ask("sales.open_order_value", customer_id="KH-1") == {"amount": 900}
    assert ask("sales.open_order_value", customer_id="KH-1", exclude_order_id="DH-4") == {"amount": 100}
    assert ask("sales.open_order_value", customer_id="KH-9") == {"amount": 0}


def test_debt_adds_up_every_line(ask):
    assert ask("accounting.customer_debt", customer_id="KH-1") == {"amount": 50, "credit_limit": 1000}


def test_unknown_debt_is_not_zero(ask):
    assert ask("accounting.customer_debt", customer_id="KH-9") == {"amount": None, "credit_limit": None}


def test_two_credit_limits_for_one_customer_are_no_answer():
    """Không đoán hạn mức nào đúng: thiếu số thì quy tắc nợ chặn và có người xem lại."""
    rows = lambda *limits: lambda entity, **where: [{"amount": 10, "credit_limit": x} for x in limits]
    debt = TOOLS["accounting.customer_debt"]
    assert debt(rows(100, 100, None), {"customer_id": "KH-1"}) == {"amount": 30, "credit_limit": 100}
    assert debt(rows(100, 5), {"customer_id": "KH-1"}) == {"amount": 20, "credit_limit": None}


def test_reserve_says_no_without_writing_when_stock_is_short(ask):
    order = {"order_id": "DH-1", "customer_id": "KH-1", "order_value": 1, "product_id": "SP-1"}
    assert ask("inventory.reserve", **order, quantity=6) == {"reserved": False}
    assert ask("inventory.reserve", **order, quantity=5) == {"order_id": "DH-1", "product_id": "SP-1", "quantity": 5}


def test_search_ignores_case(ask):
    assert ask("crm.find_customer", q="bình minh") == [{"customer_id": "KH-1", "customer_name": "Đại lý Bình Minh"}]
    assert [r["product_id"] for r in ask("inventory.check_stock", q="BƠM 1")] == ["SP-1", "SP-1"]
    assert ask("sales.price_list", product_id="SP-2") == [{"product_id": "SP-2", "price": 1_000_000}]


SAMPLE = {"q": "", "customer_id": "KH-1", "items": LINES, "discount": 5, "order_id": "DH-1", "order_value": 1, "product_id": "SP-1", "quantity": 1}


@pytest.mark.parametrize("name", sorted(TOOLS))
def test_tools_return_exactly_the_declared_fields(ask, name):
    want = DECLARED[name]
    args = {k: SAMPLE[k] for k in want["input"] if k in SAMPLE}
    if isinstance(tool := TOOLS[name], WriteTool):
        assert want["risk"] != "read"
        rows = [tool.result({"order_id": "DH-1", "invoice_no": "HD-1", "id": "1"})]
    else:
        assert want["risk"] == "read"
        got = ask(name, **args)
        rows = got if isinstance(got, list) else [got]
    assert rows and all(set(r) == set(want["output"]) for r in rows)
