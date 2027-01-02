"""Việc của tôi, Hộp duyệt, trang hồ sơ, nút trên màn hình, ủy quyền."""
import uuid
from datetime import timedelta

import pytest

from engine import actions, views, work
from engine.desk import NotAllowed

UNIT = "ou_trade_sales"
ITEMS = [{"product_id": "SP-1", "quantity": 2}]


def shown(rows):
    return {x.label: x.value for x in rows}


async def test_an_order_through_two_people(office, world, engine):
    run_id = await office.order(discount=8)
    await office.approval(run_id)
    box = lambda who: work.inbox(engine, world.sources, who)
    assert box("u_sale")["approvals"] == [] and box("u_head_eng")["approvals"] == []
    [ask] = box("u_head")["approvals"]
    assert (ask["title"], ask["requester"]) == ("Đơn nhân viên nhập tay", "Lan")
    assert shown(ask["input"]) == {"Đại lý": "Đại lý Hai", "Mặt hàng": [{"name": "Máy bơm 1", "quantity": 2}], "Chiết khấu": 8}
    [mine] = box("u_sale")["mine"]
    assert (mine["status"], mine["waiting"]) == ("running", "Chờ Trưởng phòng duyệt")
    assert work.counts(engine, "u_head") == {"tasks": 0, "approvals": 1, "notices": 0}

    page = work.run_page(engine, world.sources, "u_head", run_id)
    [a] = page["approvals"]
    assert (a["why"], a["source"], a["level"], a["levels"]) == ("Thẩm quyền duyệt chiết khấu", "Quy chế bán hàng, mục 4.2", 1, 1)
    assert shown(a["facts"]) == {"Chiết khấu": 8, "Tính giá trị đơn": 18_400_000}
    assert not page["can_cancel"] and work.run_page(engine, world.sources, "u_sale", run_id)["can_cancel"]
    assert work.run_page(engine, world.sources, "u_head_eng", run_id) is None  # người ngoài cuộc

    await office.desk.decide(str(ask["id"]), "u_head", "approved")
    await office.waiting_delivery(run_id)
    assert box("u_head")["approvals"] == [] and work.run_page(engine, world.sources, "u_head", run_id)  # đã duyệt thì vẫn xem lại được
    assert box("u_sale")["mine"][0]["waiting"].startswith("Chờ báo")


async def test_hard_rule_shows_the_figures(office, world, engine):
    """Khách nợ gần hết hạn mức: giám đốc thấy đủ ba con số quy tắc đã cộng."""
    world.sql("UPDATE fake_source.record SET data = data || '{\"amount\": 95000000}' WHERE entity = 'receivable' AND data->>'customer_id' = 'KH-1'")
    run_id = await office.order(customer="KH-1")
    await office.approval(run_id)
    [a] = work.run_page(engine, world.sources, "u_director", run_id)["approvals"]
    assert a["must_say_why"] and "vượt hạn mức" in a["why"] and shown(a["facts"]) == {"Số tiền còn nợ": 95_000_000, "Hạn mức nợ": 100_000_000, "Tổng giá trị đơn của một khách đã nhận mà chưa ra hóa đơn": 0}


async def test_stuck_run_goes_to_the_owner(office, world, engine):
    run_id = await office.desk.start("wf_wholesale_order", "u_admin", UNIT, {"message": "x"}, "r1")
    await office.status(run_id, "exception")
    assert work.inbox(engine, world.sources, "u_admin")["tasks"] == []
    [t] = work.run_page(engine, world.sources, "u_owner", run_id)["tasks"]
    assert t["kind"] == "stuck" and t["can_skip"]
    await office.desk.resolve(run_id, "u_owner", "skip", "Nhập tay")
    await office.task(run_id)
    [review] = work.run_page(engine, world.sources, "u_admin", run_id)["tasks"]
    assert [(f["key"], f["pick"]) for f in review["fields"]] == [("customer_id", "customer_id"), ("items", "product_id"), ("discount", None)]


def test_buttons(world, engine):
    menu = lambda who: views.menu(engine, views.Viewer(who, False), world.sources)["views"]
    order = menu("u_sale")["view_quick_order"]
    [send] = order["methods"]
    assert (send["kind"], send["cannot"], send["units"][0]["id"]) == ("start", None, UNIT) and order["blocks"][0]["ready"]
    assert [f["label"] for f in send["fields"]] == ["Đại lý", "Mặt hàng", "Chiết khấu"]
    assert "wf_quick_order" not in str(menu("u_sale")) and "sales." not in str(menu("u_sale"))
    assert [(m["key"], m["kind"], m["target"]) for m in menu("u_sale")["view_visits"]["methods"]] == [("order", "open", "view_quick_order")]
    assert menu("u_sale")["view_stock_lookup"]["methods"] == []
    assert [m["kind"] for m in menu("u_accountant")["view_finance"]["methods"]] == ["export", "ask"]
    assert menu("u_sale")["view_visits"]["blocks"] and "crm.create_visit" not in str(menu("u_sale"))  # tool chưa viết thì nút không hiện


def test_cannot_send_when_the_source_is_not_connected(world, engine):
    [send] = views.menu(engine, views.Viewer("u_sale", False), {})["views"]["view_quick_order"]["methods"]
    assert "Chưa ghi được vào “Bán buôn và khách hàng”" in send["cannot"]


def test_only_holders_of_the_button_may_press_it(world, engine):
    assert actions.workflow_of(engine, "u_sale", "view_quick_order", "create") == "wf_quick_order"
    for who, view, method in (("u_accountant", "view_quick_order", "create"), ("u_sale", "view_visits", "add"), ("u_sale", "x", "y")):
        with pytest.raises(NotAllowed):
            actions.workflow_of(engine, who, view, method)


def test_preview(world, engine):
    go = lambda **d: actions.preview(engine, world.sources, "u_sale", "wf_quick_order", UNIT, {"customer_id": "KH-2", "items": ITEMS, "discount": 0} | d)
    assert go() == {"figures": [{"label": "Tính giá trị đơn", "type": "money", "value": 20_000_000}], "approval": None, "problem": None}
    assert go(discount=8)["approval"] == "Trưởng phòng"
    assert "không có mặt hàng" in go(items=[{"product_id": "?", "quantity": 1}])["problem"]
    assert go(items=[])["figures"] == []
    assert world.sql("SELECT 1 FROM runtime.tool_call") == []


def test_source_that_can_search_is_asked_to(world):
    class Big:
        def search(self, entity, keys, words, limit):
            assert (entity, keys, words, limit) == ("product", ["product_name", "product_code"], ["bia", "lon"], 20)
            return [{"product_id": "9", "product_name": "Lon bìa", "product_code": "B9"}]

    program = world.program()
    everywhere = dict.fromkeys(program.doc["systems"], Big())
    assert work.find(program, everywhere, "product_id", q=" bia lon") == [{"id": "9", "name": "Lon bìa", "hint": "B9"}]


def test_find(world):
    assert work.find(world.program(), world.sources, "customer_id", q="HAI") == [{"id": "KH-2", "name": "Đại lý Hai", "hint": "KH-2"}]
    assert [x["id"] for x in work.find(world.program(), world.sources, "product_id", q="b2")] == ["SP-2"]
    with pytest.raises(NotAllowed, match="Chưa có kết nối"):
        work.find(world.program(), {}, "customer_id", q="a")


# ---- ủy quyền


def lend(engine, who, to, role="role_dept_head", unit=UNIT, days=(0, 3)):
    from core.worktime import LOCAL
    from datetime import datetime

    today = datetime.now(LOCAL).date()
    actions.delegate(engine, who, to, role, unit, today + timedelta(days=days[0]), today + timedelta(days=days[1]))


async def test_stand_in_approves(office, world, engine):
    lend(engine, "u_head", "u_accountant")
    run_id = await office.order(discount=8)
    ask = str((await office.approval(run_id))["id"])
    assert len(work.inbox(engine, world.sources, "u_accountant")["approvals"]) == 1
    await office.desk.decide(ask, "u_accountant", "approved")
    assert any("Thu duyệt (thay Bình, theo ủy quyền)" in x.text for x in await office.desk.explain(run_id))


async def test_stand_in_never_approves_their_own_or_the_lenders(office, world, engine):
    lend(engine, "u_head", "u_sale")
    own = str((await office.approval(await office.order(discount=8)))["id"])
    with pytest.raises(NotAllowed, match="không được tự duyệt"):
        await office.desk.decide(own, "u_sale", "approved")
    world.sql("INSERT INTO registry.user_role VALUES ('u_head', 'role_sales_rep', :u), ('u_owner', 'role_dept_head', :u)", u=UNIT)
    lent = await office.order(discount=8, user="u_head")
    ask = str((await office.approval(lent))["id"])
    with pytest.raises(NotAllowed, match="không chờ bạn"):
        await office.desk.decide(ask, "u_sale", "approved")


async def test_lending_ends(office, world, engine):
    with pytest.raises(NotAllowed, match="chính bạn đang giữ"):
        lend(engine, "u_sale", "u_admin")
    with pytest.raises(NotAllowed, match="Ngày cuối"):
        lend(engine, "u_head", "u_admin", days=(-3, -1))
    lend(engine, "u_head", "u_admin", days=(1, 3))  # mai mới bắt đầu
    lend(engine, "u_head", "u_accountant")
    run_id = await office.order(discount=8)
    await office.approval(run_id)
    seen = lambda who: len(work.inbox(engine, world.sources, who)["approvals"])
    assert (seen("u_admin"), seen("u_accountant")) == (0, 1)
    [_, row] = sorted(actions.delegations(engine, "u_head")["current"], key=lambda d: d["first_day"], reverse=True)
    with pytest.raises(NotAllowed):
        actions.end_delegation(engine, "u_accountant", row["id"])
    actions.end_delegation(engine, "u_head", row["id"])
    assert seen("u_accountant") == 0
    lend(engine, "u_head", "u_accountant")
    world.sql("DELETE FROM registry.user_role WHERE user_id = 'u_head'")  # mất vai trò thì ủy quyền hết theo
    assert seen("u_accountant") == 0
