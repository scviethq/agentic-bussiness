import json
from datetime import datetime
from pathlib import Path

import pytest
from adapters.base import equals, narrow

from modules import TOOLS, ToolRefused, WriteTool
from modules.base import LOCAL
from modules.pairs import pair_block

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
        if "rows" in want:
            assert got["rows"] and all(set(r) == set(want["rows"]) for r in got["rows"])
            rows = [{k: v for k, v in got.items() if k != "rows"}]
    assert rows and all(set(r) == set(want["output"]) for r in rows)


# ---- số liệu cho màn hình


@pytest.fixture
def at_noon(monkeypatch):
    from datetime import datetime

    from modules import accounting, base, crm, sales

    for m in (base, accounting, crm, sales):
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
    assert ages == {"Chưa đến hạn": 10, "1–30 ngày": 20, "31–60 ngày": 0, "61–90 ngày": 0, "Trên 90 ngày": 40, "Không ghi hạn": 80}
    assert TOOLS["accounting.receivable_summary"](read, {}) == {"overdue_amount": 60, "overdue_last_week": None}
    listed = TOOLS["accounting.list_receivables"](read, {})
    assert [(r["customer_name"], r["amount"], r["overdue_days"]) for r in listed] == [("K2", 40, 363), ("Đại lý Một", 30, 30), ("K3", 80, None)]
    assert [r["customer_id"] for r in TOOLS["accounting.list_receivables"](read, {"overdue_only": True})] == ["K2", "K1"]


# ---- sổ cái, tiền về, sản xuất


def tool(name, rows, **args):
    return TOOLS[name](lambda entity, **where: narrow([r for r in rows.get(entity, []) if all(r.get(k) == v for k, v in equals(where).items())], where), args)


LEDGER = {"ledger": [{"account": a, "amount": n, "booked_at": d} for a, n, d in [
    ("5111", -1000, "2026-11-05"), ("5211", 50, "2026-11-06"), ("632", 600, "2026-11-07"), ("6421", 100, "2026-11-08"), ("821", 40, "2026-11-30"), ("1121", 999, "2026-11-05"),
    ("5111", -800, "2026-10-31"), ("632", 500, "2026-10-01")]]}


def test_income_statement_reads_debit_minus_credit():
    got = {r["line"]: (r["this_period"], r["last_period"]) for r in tool("accounting.income_statement", LEDGER, period=["2026-11-01", "2026-11-30"])}
    assert got["Doanh thu bán hàng"] == (1000, 800) and got["Các khoản giảm trừ"] == (50, 0) and got["Giá vốn hàng bán"] == (600, 500)
    assert got["Lợi nhuận gộp"] == (350, 300) and got["Lợi nhuận trước thuế"] == (250, 300) and got["Lợi nhuận sau thuế"] == (210, 300)


def test_profit_by_month_agrees_with_the_statement():
    got = tool("accounting.profit_by_month", LEDGER, period=["2026-10-01", "2026-11-30"])
    assert [(r["month"], r["revenue"], r["cost"]) for r in got] == [("2026-10-01", 800, 500), ("2026-11-01", 950, 740)]


def test_ledger_is_not_split_by_company():
    with pytest.raises(ToolRefused, match="chưa chia"):
        tool("accounting.profit_by_month", LEDGER, period=["2026-10-01", "2026-11-30"], org_unit_id="ou_a")


BANK = {"bank_line": [{"id": i, "reference": r, "amount": a, "booked_at": d} for i, r, a, d in [
            ("G1", "pt-1 ", 100, "2026-12-01"), ("G2", "PT-2", 90, "2026-12-01"), ("G3", None, 40, "2026-12-02"), ("G4", "Trả lương", -500, "2026-12-02")]],
        "receipt": [{"id": i, "receipt_code": i, "amount": a, "booked_at": d} for i, a, d in [("PT-1", 100, "2026-12-03"), ("PT-2", 100, "2026-12-01"), ("PT-3", 7, "2026-12-03")]]}


def test_unmatched_money_by_day():
    span = {"period": ["2026-12-01", "2026-12-03"]}
    assert [r["id"] for r in tool("accounting.list_bank_lines", BANK, **span)] == ["G1", "G2", "G3"]  # tiền ra không phải thứ cần so
    assert [r["difference"] for r in tool("accounting.match_difference_by_day", BANK, **span)] == [10, 40, 7]


def test_pairs_say_which_side_is_missing_and_what_differs():
    show = {"match": {"ref": {"left": "reference", "right": "receipt_code"}}, "values": {"amount": {"left": "amount", "right": "amount", "tolerance": 0}}}
    got = [((r["left"] or {}).get("id"), (r["right"] or {}).get("id"), r["state"], r["off"]) for r in pair_block(show, BANK["bank_line"][:3], BANK["receipt"])]
    assert got == [("G2", "PT-2", "differs", ["amount"]), ("G3", None, "left_only", []), (None, "PT-3", "right_only", []), ("G1", "PT-1", "same", [])]


def test_two_lines_with_one_code_take_one_receipt_each():
    show = {"match": {"c": {"left": "c", "right": "c"}}, "values": {}}
    assert [r["state"] for r in pair_block(show, [{"c": "A"}, {"c": "A"}], [{"c": "A"}])] == ["left_only", "same"]


JOBS = {"work_order": [{"id": i, "machine_name": m, "planned_start": a, "planned_end": b, "status": s} for i, m, a, b, s in [
    ("L1", "M1", "2026-12-01T20:00:00+07:00", "2026-12-02T04:00:00+07:00", "running"), ("L2", "M2", "2026-12-02T08:00:00+07:00", "2026-12-02T10:30:00+07:00", "waiting"),
    ("L3", "M1", "2026-12-02T08:00:00+07:00", "2026-12-02T10:00:00+07:00", "cancelled"), ("L4", "M1", "2026-12-02T08:00:00+07:00", None, "waiting"), ("L5", "M1", "2026-12-09T08:00:00+07:00", None, "waiting")]]}


def test_jobs_running_into_the_period_count_only_the_hours_inside_it():
    span = {"period": ["2026-12-02", "2026-12-03"]}
    assert [r["id"] for r in tool("manufacturing.list_jobs", JOBS, **span)] == ["L1", "L2", "L4"]
    assert tool("manufacturing.machine_load", JOBS, **span) == [{"day": "2026-12-02", "hours": 6.5, "capacity_hours": None}, {"day": "2026-12-03", "hours": 0.0, "capacity_hours": None}]
    assert [r["id"] for r in tool("manufacturing.list_jobs", JOBS)] == ["L1", "L2", "L4", "L5"]


MOVE = [{"id": "L1", "job_code": "LSX-1", "machine_name": "Máy dập 1", "planned_start": "2026-12-07T08:00:00+07:00", "planned_end": "2026-12-07T11:30:00+07:00", "status": "waiting"},
        {"id": "L2", "machine_name": "Máy hàn 2", "planned_start": "2026-12-07T08:00:00+07:00", "planned_end": None, "status": "Đang làm"}]


def move(monkeypatch, **args):
    monkeypatch.setattr("modules.manufacturing.now", lambda: datetime(2026, 12, 6, 9, tzinfo=LOCAL))
    rows = lambda entity, **where: narrow([r for r in MOVE if entity == "work_order" and all(r.get(k) == v for k, v in equals(where).items())], where)
    return TOOLS["manufacturing.reschedule_job"].prepare(rows, args)


def test_a_moved_job_keeps_its_length(monkeypatch):
    assert move(monkeypatch, job_id="L1", planned_start="2026-12-08T13:00:00+07:00") == {
        "id": "L1", "machine_name": "Máy dập 1", "planned_start": "2026-12-08T13:00:00+07:00", "planned_end": "2026-12-08T16:30:00+07:00"}
    got = move(monkeypatch, job_id="L1", planned_start="2026-12-08T06:00:00Z", machine_id="máy hàn 2", planned_end="2026-12-08T15:00", seen_start="2026-12-07T01:00:00Z")
    assert (got["machine_name"], got["planned_start"], got["planned_end"]) == ("Máy hàn 2", "2026-12-08T13:00:00+07:00", "2026-12-08T15:00:00+07:00")


@pytest.mark.parametrize("args, said", [
    ({"job_id": "L9"}, "Không tìm thấy"),
    ({"job_id": "L2"}, "đã bắt đầu làm"),
    ({"planned_start": "2026-12-06T08:00:00+07:00"}, "đã qua"),
    ({"seen_start": "2026-12-05T08:00:00+07:00"}, "vừa được đổi"),
])
def test_the_shop_floor_has_changed(monkeypatch, args, said):
    got = move(monkeypatch, **{"job_id": "L1", "planned_start": "2026-12-08T08:00:00+07:00"} | args)
    assert got.answer["moved"] is False and said in got.answer["reason"]


@pytest.mark.parametrize("args, said", [
    ({"planned_start": "mai"}, "không hợp lệ"),
    ({"planned_end": "2026-12-08T07:00:00+07:00"}, "sau giờ bắt đầu"),
    ({"machine_id": "Máy tiện 9"}, "Máy tiện 9"),
])
def test_moves_that_make_no_sense(monkeypatch, args, said):
    with pytest.raises(ToolRefused, match=said):
        move(monkeypatch, **{"job_id": "L1", "planned_start": "2026-12-08T08:00:00+07:00"} | args)


HOURS = {"days": ["mon", "tue", "wed", "thu", "fri", "sat"], "start": "08:00", "end": "17:00"}


def propose(monkeypatch, jobs, machines=None, **args):
    """Chủ nhật 6/12/2026, 9 giờ sáng. `machines` None là bản thiết kế không khai danh sách máy."""
    monkeypatch.setattr("modules.manufacturing.now", lambda: datetime(2026, 12, 6, 9, tzinfo=LOCAL))

    def rows(entity, **where):
        if entity == "machine" and machines is None:
            raise ToolRefused("chưa khai")
        return [dict(r) for r in (jobs if entity == "work_order" else machines)]

    return TOOLS["manufacturing.propose_schedule"](rows, {"working_time": HOURS} | args)


def job(id, machine="Máy dập 1", day=8, hour=8, hours=9, due=None, **more):
    start = datetime(2026, 12, day, hour, tzinfo=LOCAL)
    return {"id": id, "job_code": f"LSX-{id}", "machine_name": machine, "planned_start": start.isoformat(), "planned_end": start.replace(hour=hour + hours).isoformat(),
            "status": "waiting", "due_date": due} | more


def test_propose_puts_the_urgent_job_first(monkeypatch):
    got = propose(monkeypatch, [job("1", day=8, due="2026-12-30"), job("2", day=9, due="2026-12-08")])
    assert [(r["id"], r["planned_start"][:10], r["late_days"], r["old_late_days"]) for r in got["rows"]] == [("2", "2026-12-07", 0, 1), ("1", "2026-12-08", 0, 0)]
    assert (got["has_moves"], got["move_count"]) == (True, 2) and got["notes"][0] == "Dời 2 lệnh. Lệnh xong sau hạn: 0, tổng 0 ngày. Theo lịch đang có: 1, tổng 1 ngày"
    assert got["moves"][0] == {"id": "2", "job_code": "LSX-2", "machine_name": "Máy dập 1", "planned_start": "2026-12-07T09:15:00+07:00",
                               "planned_end": "2026-12-08T09:15:00+07:00", "old_start": "2026-12-09T08:00:00+07:00"}
    assert "Chưa có danh sách máy" in got["notes"][1]


def test_propose_leaves_a_good_schedule_and_finished_jobs_alone(monkeypatch):
    got = propose(monkeypatch, [job("1", due="2026-12-08"), job("2", day=2, due="2026-12-01", status="done"), job("3", day=5, status="Đã hủy")])
    assert (got["has_moves"], got["moves"], got["notes"][0]) == (False, [], "Lịch đang có không cần đổi") and [r["id"] for r in got["rows"]] == ["1"]


def test_propose_keeps_running_and_nearly_started_jobs(monkeypatch):
    jobs = [job("1", day=5, hours=9, status="running"), job("2", day=7, hour=8, due="2026-12-01"), job("3", day=8, due="2026-12-07")]
    got = {r["id"]: r for r in propose(monkeypatch, jobs)["rows"]}
    assert not got["1"]["moved"] and not got["2"]["moved"] and got["2"]["planned_start"].startswith("2026-12-07T08")
    assert not got["3"]["moved"] and got["3"]["late_days"] == 1 and "kín việc" not in (got["3"]["why"] or "") and got["2"]["why"] == "Sắp tới giờ làm nên giữ nguyên"
    assert next(r for r in propose(monkeypatch, jobs, freeze_hours=0)["rows"] if r["id"] == "3")["late_days"] == 0


def test_propose_uses_what_is_known_about_machines(monkeypatch):
    jobs = [job("1", hours=9, due="2026-12-08"), job("2", day=9, hours=9, due="2026-12-08", machine_options="máy dập 1; Máy dập 2")]
    machines = [{"name": "Máy dập 1", "hours_per_day": 9}, {"name": "Máy dập 2", "hours_per_day": 24}]
    got = propose(monkeypatch, jobs, machines)
    second = next(r for r in got["rows"] if r["id"] == "2")
    assert (second["machine_name"], second["old_machine"], second["late_days"]) == ("Máy dập 2", "Máy dập 1", 0) and len(got["notes"]) == 1


def test_propose_says_what_it_could_not_plan(monkeypatch):
    got = propose(monkeypatch, [job("1", machine=None), job("2", planned_end=None), job("3")], working_time=None)
    said = " ".join(got["notes"])
    assert "1 lệnh chưa ghi máy" in said and "1 lệnh chưa biết làm trong bao lâu" in said and "Chưa khai giờ làm việc" in said and not got["has_moves"]


def test_load_shows_capacity_when_machines_are_declared():
    rows = lambda entity, **where: [{"name": "A", "hours_per_day": 16}, {"name": "B", "hours_per_day": 8}, {"name": "C"}] if entity == "machine" else []
    got = TOOLS["manufacturing.machine_load"](rows, {"period": ["2026-12-05", "2026-12-07"], "working_time": HOURS | {"holidays": ["2026-12-07"]}})
    assert [r["capacity_hours"] for r in got] == [24, 0, 0]


def test_load_skips_the_rest_days_a_job_runs_across():
    """Lệnh từ thứ bảy sang thứ hai: chủ nhật máy nghỉ nên 0 giờ. Lệnh xếp hẳn vào chủ nhật là làm thêm, vẫn tính."""
    def load(start, end):
        rows = lambda entity, **where: [{"name": "A", "hours_per_day": 8}] if entity == "machine" else [
            {"id": "L1", "machine_name": "A", "planned_start": f"2026-12-{start}:00:00+07:00", "planned_end": f"2026-12-{end}:00:00+07:00", "status": "waiting"}]
        return [r["hours"] for r in TOOLS["manufacturing.machine_load"](rows, {"period": ["2026-12-05", "2026-12-07"], "working_time": HOURS})]
    assert load("05T10", "07T10") == [6, 0, 2]
    assert load("06T09", "06T12") == [0, 3, 0]
