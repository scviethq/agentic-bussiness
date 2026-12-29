"""Đơn hàng chạy trọn trên Temporal, từ lúc bấm gửi tới hóa đơn, kể cả khi phần mềm nguồn trục trặc."""

import asyncio
import json

import pytest

from engine.desk import NotAllowed

LINES = [{"product_id": "SP-1", "quantity": 2}, {"product_id": "SP-2", "quantity": 1}]


async def test_quick_order_within_the_limit_runs_to_the_invoice(office, world):
    run_id = await office.order(discount=3, items=LINES)
    order_id = await office.waiting_delivery(run_id)
    await office.deliver(order_id)
    await office.status(run_id, "done")
    [order] = world.rows("order")
    assert (order["discount"], order["amount"]) == (3, 29_100_000)
    assert [(r["product_id"], r["quantity"]) for r in world.rows("reservation")] == [("SP-1", 2), ("SP-2", 1)]
    [invoice] = world.rows("einvoice")
    [notice] = world.sql("SELECT to_user, text FROM runtime.notice")
    assert notice["to_user"] == "u_sale" and invoice["invoice_no"] in notice["text"]
    assert not world.sql("SELECT 1 FROM runtime.approval")


async def test_double_click_starts_one_run(office, world):
    ids = await asyncio.gather(*(office.order(request_id="lan-bam-1") for _ in range(4)))
    assert len(set(ids)) == 1
    await office.waiting_delivery(ids[0])
    assert len(world.rows("order")) == 1
    with pytest.raises(NotAllowed, match="hồ sơ khác"):
        await office.order(request_id="lan-bam-1", user="u_admin")


async def test_source_down_then_retry(office, world):
    world.fail("order", "create", "before", "down", times=5)
    run_id = await office.order()
    stuck = await office.status(run_id, "exception")
    assert stuck["reason"].startswith("Tạo đơn bán: ") and "đã thử 5 lần" in stuck["reason"]
    await office.desk.resolve(run_id, "u_owner", "retry", "Đã bật lại Odoo")
    await office.deliver(await office.waiting_delivery(run_id))
    assert (await office.status(run_id, "done"))["reason"] is None
    assert len(world.rows("order")) == 1


async def test_answer_lost_and_source_down_then_retry(office, world):
    """Nguồn đã ghi rồi mới mất kết nối, sau đó ngừng hẳn. Thử lại vẫn là một đơn."""
    world.fail("order", "create", "after", "unknown")
    world.fail("order", "read", "before", "down", times=4)
    run_id = await office.order()
    await office.status(run_id, "exception")
    assert len(world.rows("order")) == 1
    await office.desk.resolve(run_id, "u_owner", "retry", "Đã bật lại Odoo")
    await office.waiting_delivery(run_id)
    assert len(world.rows("order")) == 1


async def test_unknown_result_needs_a_confirmed_retry(office, world):
    world.sources["sys_3"].can_find_by_key = False
    world.fail("order", "create", "before", "unknown")
    run_id = await office.order()
    assert "không cho tìm lại" in (await office.status(run_id, "exception"))["reason"]
    with pytest.raises(NotAllowed, match="Hãy xem ở nguồn"):
        await office.desk.resolve(run_id, "u_owner", "retry", "Thử lại xem")
    await office.desk.resolve(run_id, "u_owner", "retry", "Đã xem Odoo, chưa có đơn", source_checked=True)
    await office.waiting_delivery(run_id)
    assert len(world.rows("order")) == 1


async def test_skip_needs_what_later_steps_read(office, world):
    world.sources["sys_3"].can_find_by_key = False
    world.fail("order", "create", "after", "unknown")
    run_id = await office.order()
    await office.status(run_id, "exception")
    with pytest.raises(NotAllowed, match="phải nhập order_id"):
        await office.desk.resolve(run_id, "u_owner", "skip", "Đơn đã có ở Odoo")
    made = world.rows("order")[0]["order_id"]
    with pytest.raises(NotAllowed, match="Hãy xem ở nguồn"):
        await office.desk.resolve(run_id, "u_owner", "skip", "Đơn đã có ở Odoo", {"order_id": made})
    await office.desk.resolve(run_id, "u_owner", "skip", "Đơn đã có ở Odoo", {"order_id": made}, source_checked=True)
    await office.deliver(await office.waiting_delivery(run_id))
    await office.status(run_id, "done")
    assert len(world.rows("order")) == 1


async def test_only_the_owner_resolves_a_stuck_run(office, world):
    world.fail("order", "create", "before", "down", times=5)
    run_id = await office.order()
    await office.status(run_id, "exception")
    for user in ("u_sale", "u_head", "u_director"):
        with pytest.raises(NotAllowed, match="Chỉ chủ doanh nghiệp"):
            await office.desk.resolve(run_id, user, "retry", "Cho chạy tiếp")
    with pytest.raises(NotAllowed, match="lý do"):
        await office.desk.resolve(run_id, "u_owner", "retry", " ")
    await office.desk.resolve(run_id, "u_owner", "cancel", "Khách đổi ý")
    ended = await office.status(run_id, "cancelled")
    assert (ended["cancel_by"], ended["reason"]) == ("u_owner", "Khách đổi ý")
    with pytest.raises(NotAllowed, match="đã kết thúc"):
        await office.desk.resolve(run_id, "u_owner", "retry", "Muộn rồi")


async def test_rejected_after_partial_reserve_releases_and_cancels(office, world):
    """Dòng một giữ được hàng, dòng hai thiếu hàng, chủ hủy: nhả dòng một rồi hủy đơn."""
    run_id = await office.order(items=[{"product_id": "SP-1", "quantity": 2}, {"product_id": "SP-2", "quantity": 11}])
    await office.status(run_id, "exception")
    assert len(world.rows("reservation")) == 1
    await office.desk.resolve(run_id, "u_owner", "cancel", "Hết hàng, khách không đợi")
    await office.status(run_id, "cancelled")
    assert world.rows("order")[0]["status"] == "cancelled"
    assert world.rows("reservation") == []
    undone = [r["tool"] for r in world.sql("SELECT tool FROM runtime.tool_call WHERE split_part(key, ':', -1) = 'undo' ORDER BY started_at")]
    assert undone == ["inventory.release", "sales.cancel_order"]


async def test_undo_that_fails_waits_for_a_person_even_after_cancel(office, world):
    run_id = await office.order()
    await office.waiting_delivery(run_id)
    world.fail("order", "cancel", "before", "down", times=5)
    await office.desk.cancel(run_id, "u_sale", "Khách đổi ý")
    assert "Hoàn tác Tạo đơn bán" in (await office.status(run_id, "exception"))["reason"]
    await office.desk.resolve(run_id, "u_owner", "retry", "Đã bật lại Odoo")
    assert (await office.status(run_id, "cancelled"))["reason"] == "Khách đổi ý"
    assert world.rows("order")[0]["status"] == "cancelled"


async def test_issued_invoice_is_undone_by_a_person(office, world, minh_phat):
    """Hóa đơn đã phát hành thì không tự hủy: giao việc cho Kế toán trưởng rồi đóng hồ sơ."""
    steps = minh_phat["workflows"]["wf_quick_order"]["steps"]
    steps["invoice"]["next"] = "stuck"
    del steps["tell"]
    minh_phat["workflows"]["wf_quick_order"]["ends"].pop("done")
    world.publish(minh_phat)
    run_id = await office.order()
    await office.deliver(await office.waiting_delivery(run_id))
    await office.status(run_id, "exception")
    await office.desk.resolve(run_id, "u_owner", "cancel", "Xuất nhầm")
    await office.status(run_id, "cancelled")
    task = await office.task(run_id, "undo")
    assert (task["role_id"], task["org_unit_id"]) == ("role_chief_accountant", "ou_trade")
    assert "điều chỉnh hoặc thay thế" in task["note"]
    assert len(world.rows("einvoice")) == 1
    await office.desk.complete_task(str(task["id"]), "u_accountant", {})
    assert world.sql("SELECT status, done_by FROM runtime.task WHERE id = :i", i=task["id"]) == [{"status": "done", "done_by": "u_accountant"}]


async def test_skipping_with_an_honest_no_stays_stuck(office, world):
    """Thiếu hàng, chủ bỏ qua nhưng nói thật là chưa đủ hàng: vẫn kẹt và vẫn hủy được."""
    run_id = await office.order(items=[{"product_id": "SP-1", "quantity": 2}, {"product_id": "SP-2", "quantity": 11}])
    assert (await office.status(run_id, "exception"))["reason"] == "Giữ hàng từng dòng: chưa xong dòng 2 (SP-2, 11)"
    first = (await office.task(run_id, "stuck"))["id"]
    await office.desk.resolve(run_id, "u_owner", "skip", "Cứ đi tiếp", {"all_reserved": False})
    await office.until(lambda: world.sql("SELECT 1 FROM runtime.task WHERE kind = 'stuck' AND status = 'open' AND id <> :i", i=first), "lần kẹt thứ hai")
    await office.desk.resolve(run_id, "u_owner", "cancel", "Thôi vậy")
    await office.status(run_id, "cancelled")
    assert world.rows("order")[0]["status"] == "cancelled" and world.rows("reservation") == []
    assert any("không ghi gì" in x.text for x in await office.desk.explain(run_id))


async def test_cancel_undoes_an_order_nobody_confirmed(office, world):
    """Nguồn đã ghi đơn, mất câu trả lời rồi ngừng hẳn. Chủ hủy: phải tìm ra đơn đó và hủy nó."""
    world.fail("order", "create", "after", "unknown")
    world.fail("order", "read", "before", "down", times=4)
    run_id = await office.order()
    await office.status(run_id, "exception")
    await office.desk.resolve(run_id, "u_owner", "cancel", "Khách đổi ý")
    await office.status(run_id, "cancelled")
    assert [o["status"] for o in world.rows("order")] == ["cancelled"]


async def test_cancel_when_the_source_cannot_say_asks_a_person(office, world):
    """Nguồn không cho tìm lại: không được báo đã hủy khi chưa ai xem ở nguồn, kể cả sau khi bấm thử lại."""
    world.sources["sys_3"].can_find_by_key = False
    world.fail("order", "create", "after", "unknown")
    run_id = await office.order()
    await office.status(run_id, "exception")
    first = (await office.task(run_id, "stuck"))["id"]
    await office.desk.resolve(run_id, "u_owner", "cancel", "Khách đổi ý")
    other = "SELECT id, note FROM runtime.task WHERE kind = 'stuck' AND status = 'open' AND id <> ALL(CAST(:i AS uuid[]))"
    second = (await office.until(lambda: world.sql(other, i=[str(first)]), "việc xem ở nguồn"))[0]
    assert "Hoàn tác Tạo đơn bán" in second["note"] and "xem ở nguồn" in second["note"]
    await office.desk.resolve(run_id, "u_owner", "retry", "Thử lại", source_checked=True)
    await office.until(lambda: world.sql(other, i=[str(first), str(second["id"])]), "lần hỏi lại")
    await office.desk.resolve(run_id, "u_owner", "skip", "Đã tự hủy đơn ở Odoo", source_checked=True)
    await office.status(run_id, "cancelled")


async def test_skipped_order_is_still_undone_on_cancel(office, world):
    world.sources["sys_3"].can_find_by_key = False
    world.fail("order", "create", "after", "unknown")
    run_id = await office.order()
    await office.status(run_id, "exception")
    await office.desk.resolve(run_id, "u_owner", "skip", "Đơn đã có ở Odoo", {"order_id": world.rows("order")[0]["order_id"]}, source_checked=True)
    await office.waiting_delivery(run_id)
    await office.desk.cancel(run_id, "u_sale", "Khách đổi ý")
    await office.status(run_id, "cancelled")
    assert world.rows("order")[0]["status"] == "cancelled" and world.rows("reservation") == []


async def test_optional_field_may_be_left_out(office, world, minh_phat):
    wf = minh_phat["workflows"]["wf_quick_order"]
    wf["start"]["manual"]["input"]["note"] = {"type": "string", "label": "Ghi chú"}
    wf["steps"]["order"]["with"]["note"] = "$start.note"
    world.publish(minh_phat)
    await office.waiting_delivery(await office.order())


async def test_release_that_renames_a_role_stops_open_runs_with_a_reason(office, world, minh_phat):
    run_id = await office.desk.start("wf_wholesale_order", "u_admin", "ou_trade_sales", {"message": "x"}, "r1")
    await office.status(run_id, "exception")
    first = (await office.task(run_id, "stuck"))["id"]
    world.publish(json.loads(json.dumps(minh_phat).replace("role_sales_admin", "role_order_clerk")))
    world.sql("DELETE FROM registry.user_role WHERE role_id = 'role_sales_admin'")
    await office.desk.resolve(run_id, "u_owner", "skip", "Nhập tay")
    [again] = await office.until(lambda: world.sql("SELECT note FROM runtime.task WHERE kind = 'stuck' AND status = 'open' AND id <> :i", i=first), "lần kẹt thứ hai")
    assert "Chưa có ai giữ vai trò role_sales_admin" in again["note"]


def drop_role(doc):
    doc["roles"].pop("role_dept_head")


def drop_unit(doc):
    doc["org_units"].pop("ou_trade_sales")


def drop_module(doc):
    doc["module_instances"].pop("mi_kho1")


@pytest.mark.parametrize("drop", [drop_role, drop_unit, drop_module], ids=lambda f: f.__name__)
async def test_new_release_drops_what_an_open_run_needs(office, world, minh_phat, drop):
    """Hồ sơ chờ duyệt thì bản mới bỏ mất thứ nó cần: nói được lý do, và chủ hủy được."""
    run_id = await office.order(discount=8)
    ask = await office.approval(run_id)
    drop(minh_phat)
    world.publish(minh_phat)
    await office.desk.decide(str(ask["id"]), "u_head", "approved")  # người đang giữ việc vẫn làm nốt được
    if drop is drop_role:
        await office.waiting_delivery(run_id)
    else:
        reason = (await office.status(run_id, "exception"))["reason"]
        assert reason and "Lỗi trong hệ thống" not in reason
        await office.desk.resolve(run_id, "u_owner", "cancel", "Đã bỏ khỏi bản mới")
        await office.status(run_id, "cancelled")
        assert all(o["status"] == "cancelled" for o in world.rows("order"))


async def test_dropped_unit_still_leads_up_to_its_company(office, world, minh_phat):
    """Bản mới bỏ đơn vị của hồ sơ: vẫn biết giám đốc của công ty nào phải duyệt, theo cây tổ chức lần cuối còn đơn vị ấy."""
    run_id = await office.order(discount=16)
    ask = await office.approval(run_id)
    drop_unit(minh_phat)
    world.publish(minh_phat)
    minh_phat["params"]["self_approve_max"]["default"] = 6
    world.publish(minh_phat)
    await office.desk.decide(str(ask["id"]), "u_director", "approved")
    reason = (await office.status(run_id, "exception"))["reason"]
    assert reason and "Lỗi trong hệ thống" not in reason


async def test_two_stuck_branches_are_shown_one_at_a_time(office, world, minh_phat):
    """Hai luồng con cùng kẹt: gỡ cái này thì cái kia hiện ra, không biến mất."""
    child = minh_phat["workflows"]["wf_quick_order"]
    child["steps"]["order"]["next"] = "done"
    child["steps"] = {k: child["steps"][k] for k in ("quote", "decide", "approve", "order")}
    child["ends"].pop("stuck")
    call = {"type": "subflow", "workflow_id": "wf_quick_order", "with": {k: f"$start.{k}" for k in ("customer_id", "items", "discount")}, "next": "rest"}
    minh_phat["workflows"]["wf_parent"] = {
        "name": "Hai đơn", "start": child["start"], "first": "both", "steps": {
            "both": {"type": "parallel", "branches": ["one", "two"], "join": "rest"}, "one": {**call, "name": "Đơn một"}, "two": {**call, "name": "Đơn hai"},
            "rest": {"type": "timer", "wait": "1h", "next": "done"}}, "ends": {"done": {"result": "success"}}}
    minh_phat["roles"]["role_sales_admin"]["duties"]["duty_parent"] = {
        "name": "Hai đơn", "module_instance_ids": ["mi_ban1"], "writes": True, "performed_by": "person", "workflow_id": "wf_parent", "start": {"manual": {}}}
    world.publish(minh_phat)
    world.fail("order", "create", "before", "down", times=10)
    run_id = await office.desk.start("wf_parent", "u_admin", "ou_trade_sales", {"customer_id": "KH-2", "items": LINES, "discount": 0}, "r1")
    await office.status(run_id, "exception")
    await office.env.sleep(300)
    opened = "SELECT id FROM runtime.task WHERE kind = 'stuck' AND status = 'open'"
    [first] = world.sql(opened)
    await office.desk.resolve(run_id, "u_owner", "retry", "Đã bật lại")
    await office.until(lambda: [t for t in world.sql(opened) if t != first], "việc thứ hai")
    assert (await office.status(run_id, "exception"))["reason"]
    await office.desk.resolve(run_id, "u_owner", "retry", "Đã bật lại")
    await office.status(run_id, "done")
    assert len(world.rows("order")) == 2


async def test_cancel_only_by_the_requester_or_the_owner(office, world):
    run_id = await office.order()
    await office.waiting_delivery(run_id)
    with pytest.raises(NotAllowed, match="không có quyền hủy"):
        await office.desk.cancel(run_id, "u_admin", "Hủy giúp")
    await office.desk.cancel(run_id, "u_sale", "Khách đổi ý")
    await office.status(run_id, "cancelled")
    assert world.rows("order")[0]["status"] == "cancelled" and world.rows("reservation") == []


async def test_agent_step_without_ai_asks_a_person(office, world):
    run_id = await office.desk.start("wf_wholesale_order", "u_admin", "ou_trade_sales", {"message": "Lấy 2 máy bơm"}, "r1")
    assert "Chưa bật AI" in (await office.status(run_id, "exception"))["reason"]


async def test_subflow_runs_inside_its_parent_and_is_undone_with_it(office, world, minh_phat):
    child = minh_phat["workflows"]["wf_quick_order"]
    child["steps"]["order"]["next"] = "done"
    child["steps"] = {k: child["steps"][k] for k in ("quote", "decide", "approve", "order")}
    child["ends"].pop("stuck")
    start = child["start"]
    minh_phat["workflows"]["wf_parent"] = {
        "name": "Đơn có bước con", "start": start, "first": "make", "cancel_by": ["requester"],
        "steps": {"make": {"type": "subflow", "name": "Tạo đơn", "workflow_id": "wf_quick_order",
                           "with": {k: f"$start.{k}" for k in ("customer_id", "items", "discount")}, "next": "rest"},
                  "rest": {"type": "timer", "name": "Chờ một ngày", "wait": "24h", "next": "done"}},
        "ends": {"done": {"result": "success"}}}
    minh_phat["roles"]["role_sales_admin"]["duties"]["duty_parent"] = {
        "name": "Đơn có bước con", "module_instance_ids": ["mi_ban1"], "writes": True, "performed_by": "person", "workflow_id": "wf_parent", "start": {"manual": {}}}
    world.publish(minh_phat)
    run_id = await office.desk.start("wf_parent", "u_admin", "ou_trade_sales",
                                     {"customer_id": "KH-2", "items": LINES, "discount": 8}, "r1")
    ask = await office.approval(run_id)
    assert ask["step"] == "make.1/approve"
    await office.desk.decide(str(ask["id"]), "u_head", "approved")
    await office.until(lambda: world.rows("order"), "đơn")
    await office.env.sleep(5)
    await office.desk.cancel(run_id, "u_admin", "Khách đổi ý")
    await office.status(run_id, "cancelled")
    assert world.rows("order")[0]["status"] == "cancelled"
    assert any(x.step == "Tạo đơn bán" for x in await office.desk.explain(run_id))


async def test_rule_change_applies_to_the_next_order(office, world, minh_phat):
    """Cùng một worker, không khởi động lại: đơn sau theo bản mới, hồ sơ bắt đầu trước đó vẫn theo bản cũ."""
    waiting = await office.order(discount=6)
    ask = await office.approval(waiting)
    early = await office.desk.start("wf_wholesale_order", "u_admin", "ou_trade_sales", {"message": "Lấy 2 máy bơm"}, "r1")
    await office.status(early, "exception")

    minh_phat["params"]["self_approve_max"]["default"] = 7
    world.publish(minh_phat)
    await office.waiting_delivery(await office.order(discount=6))
    assert len(world.rows("order")) == 1  # đơn mới tự duyệt

    await office.desk.resolve(early, "u_owner", "skip", "Nhập tay")
    task = await office.task(early)
    await office.desk.complete_task(str(task["id"]), "u_admin", {"customer_id": "KH-2", "items": LINES, "discount": 6})
    await office.approval(early)  # xét quy tắc sau khi có bản mới, nhưng hồ sơ bắt đầu ở bản cũ
    await office.desk.decide(str(ask["id"]), "u_head", "approved")
    await office.waiting_delivery(waiting)
    assert any("bản phát hành số 1: cần Trưởng phòng duyệt" in x.text for x in await office.desk.explain(early))


async def test_hard_rule_change_applies_at_once(office, world, minh_phat):
    """Quy tắc cứng `immediately`: hồ sơ đang chờ duyệt cũng theo bản mới nhất khi ghi."""
    run_id = await office.order(discount=8)
    ask = await office.approval(run_id)
    minh_phat["rules"]["rule_floor_price"]["when"] = {"below_floor": {"eq": False}}
    minh_phat["tests"]["test_floor_price"]["expect"]["triggered"] = False
    world.publish(minh_phat)
    await office.desk.decide(str(ask["id"]), "u_head", "approved")
    await office.until(lambda: world.sql("SELECT 1 FROM runtime.approval WHERE rule_id = 'rule_floor_price' AND status = 'open'"), "hồ sơ duyệt giá sàn")
    assert world.rows("order") == []
