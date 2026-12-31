"""Ai mở được màn hình nào và thấy dòng của ai."""
from datetime import date, timedelta

import pytest
import sqlalchemy as sa
from core.periods import period

from engine import views
from engine.demo import hire, put_release
from engine.sources import ViewSources
from engine.views import Viewer, read_block

ORDERS = [("DH-1", "17", 100), ("DH-2", "18", 200), ("DH-3", "99", 400), ("DH-4", None, 800)]
CODES = {"u_sale": "17", "u_admin": "18"}


@pytest.fixture
def world(engine, minh_phat):
    """Nguồn thật giả lập: chỉ Odoo (sys_3) đã nối. Lan mã 17, Hoa mã 18; đơn của mã 99 là người chưa có trong hệ thống."""
    from adapters.fake import FakeAdapter

    for role in ("role_dept_head", "role_company_director", "role_group_leader"):
        minh_phat["roles"][role]["menu"] = {"view_my_orders": {"order": 0}}
        minh_phat["roles"][role].setdefault("system_access", {})["sys_3"] = {"module_access": {"mi_ban1": "read"}}
    put_release(engine, minh_phat)
    hire(engine)
    odoo = FakeAdapter(engine.url.render_as_string(hide_password=False), "sys_3")
    odoo.prepare()
    odoo.seed("order", [{"order_id": n, "seller": s, "amount": a, "status": "confirmed", "customer_id": "KH-1", "ordered_at": f"{date.today()}T08:00:00+07:00"} for n, s, a in ORDERS])
    with engine.begin() as c:
        for who, code in CODES.items():
            c.execute(sa.text("INSERT INTO registry.source_user VALUES (:u, 'sys_3', :c)"), {"u": who, "c": code})
    yield lambda who, view="view_my_orders", block="list", **filters: read_block(engine, {"sys_3": odoo}, Viewer(who, False), view, block, filters)
    odoo.close()


def codes(data):
    return sorted(r["order_id"] for r in data.rows)


def test_each_scope(world):
    lan = world("u_sale")
    assert codes(lan) == ["DH-1"] and lan.sources == ["Bán buôn và khách hàng"] and lan.notes == []
    head = world("u_head")
    assert codes(head) == ["DH-1", "DH-2"]
    assert head.notes == ["Chưa tính 1 người trong phạm vi của bạn, vì chưa biết mã nhân viên của họ ở phần mềm “Bán buôn và khách hàng”"]
    assert codes(world("u_owner")) == ["DH-1", "DH-2", "DH-3", "DH-4"]  # cả tập đoàn, kể cả đơn không ghi ai bán
    assert codes(world("u_director")) == ["DH-1", "DH-2"]


def test_two_roles_see_both(world, engine):
    with engine.begin() as c:
        c.execute(sa.text("INSERT INTO registry.user_role VALUES ('u_sale', 'role_dept_head', 'ou_trade_sales')"))
    assert codes(world("u_sale")) == ["DH-1", "DH-2"]


def test_not_linked_yet(world, engine):
    with engine.begin() as c:
        c.execute(sa.text("DELETE FROM registry.source_user"))
    with pytest.raises(views.ToolRefused, match="Chưa biết mã nhân viên của bạn ở phần mềm"):
        world("u_sale")


def test_kpi_shows_sales_even_without_targets(world):
    got = world("u_sale", "view_my_kpi", "revenue")
    assert got.rows == [{"actual": 100, "target": None}]
    assert [n[:18] for n in got.notes] == ["Chưa có kết nối tới"[:18]]


def test_locked_person_has_no_view(world, engine):
    with engine.begin() as c:
        c.execute(sa.text("UPDATE registry.app_user SET active = false WHERE id = 'u_sale'"))
    with pytest.raises(views.NoSuchView):
        world("u_sale")


def test_real_people_get_no_sample(engine, minh_phat):
    put_release(engine, minh_phat)
    real = ViewSources(engine, trial=False)
    assert "sys_3" not in real and "sys_5" in real and "khong_co" not in real
    assert "sys_3" in ViewSources(engine, trial=True)


@pytest.mark.parametrize("name,first,last", [
    ("this_week", "2026-12-28", "2027-01-03"), ("next_week", "2027-01-04", "2027-01-10"), ("this_month", "2026-12-01", "2026-12-31"),
    ("last_month", "2026-11-01", "2026-11-30"), ("this_quarter", "2026-10-01", "2026-12-31"), ("last_quarter", "2026-07-01", "2026-09-30"),
    ("this_year", "2026-01-01", "2026-12-31"), ("today", "2026-12-30", "2026-12-30")])
def test_periods(name, first, last):
    assert period(name, date(2026, 12, 30)) == [first, last]


@pytest.fixture
def sample(engine, minh_phat):
    """Tài khoản thử giữ vai trò kế toán trưởng và kế hoạch sản xuất."""
    put_release(engine, minh_phat)
    hire(engine)
    with engine.begin() as c:
        for role in ("role_chief_accountant", "role_planner"):
            c.execute(sa.text("INSERT INTO registry.user_role VALUES ('u_sale', :r, 'ou_group')"), {"r": role})
    return lambda view, block, **filters: read_block(engine, ViewSources(engine, trial=True), Viewer("u_sale", True), view, block, filters)


def test_accountant_and_planner_screens_have_sample_figures(sample, engine):
    shown, kinds = views.menu(engine, Viewer("u_sale", True))["views"], set()
    for vid in ("view_finance", "view_bank_match", "view_receivables", "view_schedule", "view_job_board"):
        for b in shown[vid]["blocks"]:
            assert b["ready"], (vid, b["key"])
            kinds.add(b["kind"])
            assert sample(vid, b["key"]).rows, (vid, b["key"])
    assert {"compare", "gantt", "board", "chart", "table", "metric"} <= kinds


def test_matching_puts_what_is_wrong_first(sample):
    today = date.today()
    states = [r["state"] for r in sample("view_bank_match", "pairs", day=[f"{today - timedelta(days=60)}", f"{today}"]).rows]
    assert "same" in states and "left_only" in states and states == sorted(states, key=lambda s: s == "same")


def test_company_filter_is_not_silently_ignored(sample):
    with pytest.raises(views.ToolRefused, match="Sổ cái chưa chia theo từng công ty"):
        sample("view_finance", "trend", company="ou_trade")
