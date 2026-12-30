import json
from pathlib import Path

import pytest
from adapters.base import equals, narrow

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
    order = {"order_id": "DH-1", "customer_id": "KH-1", "order_value": 1, "period": ["2026-12-01", "2026-12-31"], "product_id": "SP-1"}
    assert ask("inventory.reserve", **order, quantity=6) == {"reserved": False}
    assert ask("inventory.reserve", **order, quantity=5) == {"order_id": "DH-1", "product_id": "SP-1", "quantity": 5}


def test_search_ignores_case(ask):
    assert ask("crm.find_customer", q="bình minh") == [{"customer_id": "KH-1", "customer_name": "Đại lý Bình Minh"}]
    assert [r["product_id"] for r in ask("inventory.check_stock", q="BƠM 1")] == ["SP-1", "SP-1"]
    assert ask("sales.price_list", product_id="SP-2") == [{"product_id": "SP-2", "price": 1_000_000}]


SAMPLE = {"q": "", "customer_id": "KH-1", "items": LINES, "discount": 5, "order_id": "DH-1", "order_value": 1, "period": ["2026-12-01", "2026-12-31"], "product_id": "SP-1", "quantity": 1}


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


# ---- số liệu cho màn hình


@pytest.fixture
def at_noon(monkeypatch):
    from datetime import datetime

    from modules import accounting, base, crm, sales

    for m in (accounting, crm, sales):
        monkeypatch.setattr(m, "now", lambda: datetime(2026, 12, 30, 12, tzinfo=base.LOCAL))


def rows(**tables):
    return lambda entity, **where: narrow([r for r in tables.get(entity, []) if all(r.get(k) == v for k, v in equals(where).items())], where)


def test_visits(at_noon):
    read = rows(customer=[{"customer_id": "K1", "name": "Đại lý Một"}], visit=[
        {"id": "3", "customer_id": "K1", "start_at": "2026-12-31T09:00:00+07:00", "end_at": "2026-12-31T10:00:00+07:00"},
        {"id": "1", "customer_id": "K1", "start_at": "2026-12-30T08:00:00+07:00", "end_at": "2026-12-30T09:00:00+07:00", "done_at": "2026-12-30T09:00:00+07:00"},
        {"id": "2", "title": "Gọi lại", "start_at": "2026-12-30T10:00:00+07:00"},
        {"id": "9", "customer_id": "K1", "start_at": "2027-01-05T10:00:00+07:00"}])
    got = TOOLS["crm.list_visits"](read, {"period": ["2026-12-28", "2027-01-03"]})
    assert [(r["id"], r["customer_name"], r["status"]) for r in got] == [("1", "Đại lý Một", "done"), ("2", "Gọi lại", "past"), ("3", "Đại lý Một", "planned")]
    split = rows(visit=[{"id": "7", "start_day": "2026-12-30", "start_time": "14:00", "end_time": "15:00"}])
    assert TOOLS["crm.list_visits"](split, {"period": ["2026-12-30", "2026-12-30"]})[0]["start_at"] == "2026-12-30T14:00:00+07:00"


def test_kpi(at_noon):
    def order(day, amount, **more):
        return {"order_id": day, "ordered_at": f"{day}T10:00:00+07:00", "amount": amount, "status": "confirmed"} | more

    orders = [order("2026-12-01", 110, revenue=100), order("2026-12-30", 50), order("2026-12-15", 999, status="cancelled"),
              order("2026-12-16", 999, status="Báo giá"), order("2026-11-30", 999)]
    read = rows(order=orders, sales_target=[{"month": "2026-12-01", "amount": 310}, {"month": "2026-11-01", "amount": 1}])
    assert TOOLS["sales.kpi_progress"](read, {"metric": "revenue"}) == {"actual": 150, "target": 310}
    weeks = TOOLS["sales.kpi_by_week"](read, {})
    assert [(w["week"], w["actual"], w["target"]) for w in weeks] == [
        ("2026-12-01", 100, 60), ("2026-12-07", 0, 70), ("2026-12-14", 0, 70), ("2026-12-21", 0, 70), ("2026-12-28", 50, 40)]
    assert TOOLS["sales.kpi_progress"](rows(order=orders), {})["target"] is None
    with pytest.raises(ToolRefused):
        TOOLS["sales.kpi_progress"](read, {"metric": "so_khach_moi"})


def test_late_orders(at_noon):
    read = rows(customer=[{"customer_id": "K1", "name": "Đại lý Một"}], order=[
        {"order_id": 1, "customer_id": "K1", "amount": 1, "promised_at": "2026-12-29", "status": "confirmed"},
        {"order_id": 2, "customer_id": "K2", "amount": 1, "promised_at": "2026-12-29", "status": "done"},
        {"order_id": 3, "customer_id": "K2", "amount": 1, "promised_at": "2026-12-30", "status": "confirmed"}])
    assert [(r["order_id"], r["customer_name"]) for r in TOOLS["sales.list_orders"](read, {"late_only": True})] == [(1, "Đại lý Một")]
    assert [r["customer_name"] for r in TOOLS["sales.list_orders"](read, {})] == ["K2", "K2", "Đại lý Một"]


def test_receivables(at_noon):
    read = rows(customer=[{"customer_id": "K1", "name": "Đại lý Một"}], receivable=[
        {"customer_id": "K1", "amount": 10, "due_date": "2026-12-30"}, {"customer_id": "K1", "amount": 20, "due_date": "2026-11-30"},
        {"customer_id": "K2", "amount": 40, "due_date": "2026-01-01"}, {"customer_id": "K3", "amount": 80}])
    ages = {r["bucket"]: r["amount"] for r in TOOLS["accounting.receivable_by_age"](read, {})}
    assert ages == {"Chưa đến hạn": 10, "Quá 1–30 ngày": 20, "Quá 31–60 ngày": 0, "Quá 61–90 ngày": 0, "Quá trên 90 ngày": 40, "Không ghi hạn": 80}
    assert TOOLS["accounting.receivable_summary"](read, {}) == {"overdue_amount": 60, "overdue_last_week": None}
    listed = TOOLS["accounting.list_receivables"](read, {})
    assert [(r["customer_name"], r["amount"], r["overdue_days"]) for r in listed] == [("K2", 40, 363), ("Đại lý Một", 30, 30), ("K3", 80, None)]
    assert [r["customer_id"] for r in TOOLS["accounting.list_receivables"](read, {"overdue_only": True})] == ["K2", "K1"]
