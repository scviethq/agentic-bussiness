"""Người dùng bấm: ai được làm gì, hai người cùng bấm, quá hạn, và kể lại hồ sơ."""

import asyncio
import uuid

import pytest

from engine import waits
from engine.desk import TAKEN, NotAllowed


async def test_eight_percent_waits_for_the_department_head(office, world):
    run_id = await office.order(discount=8)
    ask = await office.approval(run_id)
    with pytest.raises(NotAllowed, match="không chờ bạn"):
        await office.desk.decide(str(ask["id"]), "u_head_eng", "approved")  # trưởng phòng của phòng khác
    assert world.rows("order") == []
    await office.desk.decide(str(ask["id"]), "u_head", "approved")
    await office.waiting_delivery(run_id)
    assert world.rows("order")[0]["discount"] == 8


async def test_rejecting_needs_a_reason_and_stops_the_run(office, world):
    run_id = await office.order(discount=8)
    ask = str((await office.approval(run_id))["id"])
    with pytest.raises(NotAllowed, match="lý do"):
        await office.desk.decide(ask, "u_head", "rejected")
    with pytest.raises(NotAllowed, match="không cho trả lại"):
        await office.desk.decide(ask, "u_head", "returned", "Sửa lại")
    await office.desk.decide(ask, "u_head", "rejected", "Khách này đang nợ")
    await office.status(run_id, "stopped")
    assert world.rows("order") == []


async def test_two_levels_in_order(office, world):
    """Đơn 291 triệu: trưởng phòng rồi mới tới giám đốc."""
    run_id = await office.order(discount=3, items=[{"product_id": f"SP-{i}", "quantity": 10} for i in (1, 2, 3)])
    ask = str((await office.approval(run_id))["id"])
    with pytest.raises(NotAllowed, match="không chờ bạn"):
        await office.desk.decide(ask, "u_director", "approved")
    await office.desk.decide(ask, "u_head", "approved")
    await office.approval(run_id, level=1)
    with pytest.raises(NotAllowed, match="không chờ bạn"):
        await office.desk.decide(ask, "u_head", "approved")
    assert world.rows("order") == []
    await office.desk.decide(ask, "u_director", "approved")
    await office.waiting_delivery(run_id)


async def test_requester_cannot_approve_their_own_order(office, world, minh_phat):
    world.sql("INSERT INTO registry.user_role VALUES ('u_sale', 'role_dept_head', 'ou_trade_sales'), ('u_owner', 'role_sales_rep', 'ou_trade_sales'), "
              "('u_owner', 'role_dept_head', 'ou_trade_sales')")
    ask = str((await office.approval(await office.order(discount=8)))["id"])
    with pytest.raises(NotAllowed, match="không được tự duyệt"):
        await office.desk.decide(ask, "u_sale", "approved")

    own = await office.order(discount=8, user="u_owner")
    ask = str((await office.approval(own))["id"])
    with pytest.raises(NotAllowed, match="không được tự duyệt"):
        await office.desk.decide(ask, "u_owner", "approved")
    minh_phat["business"]["approval_policy"]["owner_self_approve"] = True
    world.publish(minh_phat)
    await office.desk.decide(ask, "u_owner", "approved")
    assert any("tự duyệt hồ sơ của mình" in x.text for x in await office.desk.explain(own))


async def test_person_who_entered_the_figures_cannot_approve_them(office, world):
    """Hoa lập hồ sơ, Bình (vừa là sale admin vừa là trưởng phòng) nhập chiết khấu 8%: Bình không tự duyệt được."""
    world.sql("INSERT INTO registry.user_role VALUES ('u_head', 'role_sales_admin', 'ou_trade_sales')")
    world.sql("INSERT INTO registry.app_user (id, name) VALUES ('u_head2', 'Dũng')")
    world.sql("INSERT INTO registry.user_role VALUES ('u_head2', 'role_dept_head', 'ou_trade_sales')")
    run_id = await office.desk.start("wf_wholesale_order", "u_admin", "ou_trade_sales", {"message": "x"}, "r1")
    await office.status(run_id, "exception")
    await office.desk.resolve(run_id, "u_owner", "skip", "Nhập tay")
    await office.desk.complete_task(str((await office.task(run_id))["id"]), "u_head",
                                    {"customer_id": "KH-2", "items": [{"product_id": "SP-1", "quantity": 2}], "discount": 8})
    ask = str((await office.approval(run_id))["id"])
    with pytest.raises(NotAllowed, match="không được tự duyệt"):
        await office.desk.decide(ask, "u_head", "approved")
    await office.desk.decide(ask, "u_head2", "approved")


async def test_same_request_with_other_figures_is_refused(office, world):
    """Mạng chậm, nhân viên sửa số lượng rồi gửi lại: không được lặng lẽ giữ số cũ."""
    await office.order(discount=3, request_id="r1")
    with pytest.raises(NotAllowed, match="nội dung khác"):
        await office.order(discount=4, request_id="r1")


async def test_workflow_nobody_was_given_cannot_be_started(office, world, minh_phat):
    del minh_phat["roles"]["role_sales_admin"]["duties"]["duty_enter_order"]["workflow_id"]
    world.publish(minh_phat)
    with pytest.raises(NotAllowed, match="không có quyền bắt đầu"):
        await office.desk.start("wf_wholesale_order", "u_admin", "ou_trade_sales", {"message": "x"}, "r1")


async def test_owner_still_acts_when_the_unit_is_gone(engine, world, minh_phat):
    from core.catalog import load_catalog
    from core.compiler import compile_blueprint

    from engine import people

    program = compile_blueprint(minh_phat, load_catalog())
    with engine.connect() as c:
        assert people.is_owner(c, program, "u_owner", "ou_da_bo") and not people.is_owner(c, program, "u_head", "ou_da_bo")
        assert people.holders(c, program, "role_dept_head", "company", "ou_da_bo") == []


async def test_signals_are_sent_once(temporal, engine, world, new_office):
    """Quét bao nhiêu lần cũng chỉ nhắc một lần, vì Temporal giới hạn số signal của một hồ sơ."""
    from engine.desk import Desk
    from engine.worker import make_worker

    office = new_office(temporal, Desk(engine, temporal.client), world)
    async with make_worker(temporal.client, engine, world.sources):
        run_id = await office.order(discount=8)
        ask = str((await office.approval(run_id))["id"])
    await office.desk.decide(ask, "u_head", "approved")  # worker đã tắt
    await office.desk.cancel(run_id, "u_sale", "Đổi ý")
    for _ in range(3):
        await office.desk.sweep()
    events = [e async for e in temporal.client.get_workflow_handle(f"run-{run_id}").fetch_history_events()]
    assert sum(e.HasField("workflow_execution_signaled_event_attributes") for e in events) == 2


async def test_two_people_decide_at_once_and_it_expires(office, world):
    world.sql("INSERT INTO registry.app_user (id, name) VALUES ('u_head2', 'Dũng')")
    world.sql("INSERT INTO registry.user_role VALUES ('u_head2', 'role_dept_head', 'ou_trade_sales')")
    run_id = await office.order(discount=8)
    ask = str((await office.approval(run_id))["id"])

    def expire():
        with world.engine.begin() as c:
            return waits.look(c, waits.APPROVAL, ask, "expired")

    got = await asyncio.gather(office.desk.decide(ask, "u_head", "approved"), office.desk.decide(ask, "u_head2", "rejected", "Không"),
                               asyncio.to_thread(expire), return_exceptions=True)
    row = world.sql("SELECT status, decisions FROM runtime.approval WHERE id = :i", i=ask)[0]
    assert got[2].name == row["status"] if row["status"] == "expired" else len(row["decisions"]) == 1
    assert sum(x is None for x in got[:2]) == len(row["decisions"])
    assert all(x is None or isinstance(x, NotAllowed) for x in got[:2])
    with pytest.raises(NotAllowed, match="quá hạn" if row["status"] == "expired" else TAKEN):
        await office.desk.decide(ask, "u_head", "approved")


async def test_nobody_decides_in_time(office, world):
    run_id = await office.order(discount=8)
    ask = await office.approval(run_id)
    await office.env.sleep(49 * 3600)
    await office.status(run_id, "stopped")
    with pytest.raises(NotAllowed, match="quá hạn"):
        await office.desk.decide(str(ask["id"]), "u_head", "approved")
    assert world.rows("order") == []


async def test_approver_who_lost_the_role_is_refused(office, world):
    ask = str((await office.approval(await office.order(discount=8)))["id"])
    world.sql("DELETE FROM registry.user_role WHERE user_id = 'u_head'")
    with pytest.raises(NotAllowed, match="không chờ bạn"):
        await office.desk.decide(ask, "u_head", "approved")


async def test_nobody_can_approve_goes_to_exception(office, world):
    world.sql("UPDATE registry.app_user SET active = false WHERE id = 'u_head'")
    run_id = await office.order(discount=8)
    assert "Không có ai duyệt được: cần Trưởng phòng" in (await office.status(run_id, "exception"))["reason"]
    assert world.rows("order") == []


async def test_over_the_credit_limit_the_director_may_waive(office, world):
    """KH-1 có hạn mức 100 triệu. Một lần cho qua dùng cho mọi dòng của đơn."""
    items = [{"product_id": "SP-1", "quantity": 6}, {"product_id": "SP-2", "quantity": 6}]
    run_id = await office.order(customer="KH-1", items=items)
    ask = await office.approval(run_id)
    assert ask["rule_id"] == "rule_credit_limit" and world.rows("reservation") == []
    with pytest.raises(NotAllowed, match="lý do"):
        await office.desk.decide(str(ask["id"]), "u_director", "approved")
    await office.desk.decide(str(ask["id"]), "u_director", "approved", "Khách quen, trả tiền thứ sáu")
    await office.waiting_delivery(run_id)
    assert len(world.rows("reservation")) == 2
    assert len(world.sql("SELECT 1 FROM runtime.approval")) == 1
    text = [x.text for x in await office.desk.explain(run_id)]
    assert "Chờ Giám đốc công ty duyệt" in text and any(t.startswith("Đã được duyệt cho qua quy tắc “Không giữ hàng khi nợ") for t in text)


async def test_reminder_reaches_the_approver(office, world):
    run_id = await office.order(discount=8)
    await office.approval(run_id)
    assert not world.sql("SELECT 1 FROM runtime.notice")
    await office.env.sleep(47 * 3600)
    told = world.sql("SELECT to_user, text FROM runtime.notice")
    assert told and {t["to_user"] for t in told} == {"u_head"} and "đang chờ bạn" in told[0]["text"]


async def test_who_may_start(office, world):
    for user, unit in (("u_accountant", "ou_trade_sales"), ("u_sale", "ou_mfg_eng"), ("u_sale", "ou_khong_co")):
        with pytest.raises(NotAllowed):
            await office.desk.start("wf_quick_order", user, unit, {"customer_id": "KH-1", "items": [{}], "discount": 0}, str(uuid.uuid4()))
    assert not world.sql("SELECT 1 FROM runtime.workflow_run")


@pytest.mark.parametrize(("change", "said"), [
    ({"customer_id": ""}, "Chưa nhập Đại lý"),
    ({"discount": "nhiều"}, "Chiết khấu, ghi 0 nếu không có phải là số từ 0 đến 100"),
    ({"discount": 120}, "từ 0 đến 100"),
    ({"items": []}, "phải có ít nhất một dòng"),
    ({"gia_dac_biet": 1}, "Không có ô gia_dac_biet"),
])
async def test_start_data_must_match_the_declared_fields(office, world, change, said):
    data = {"customer_id": "KH-1", "items": [{"product_id": "SP-1", "quantity": 1}], "discount": 0, **change}
    with pytest.raises(NotAllowed, match=said):
        await office.desk.start("wf_quick_order", "u_sale", "ou_trade_sales", data, "r1")


async def test_task_data_must_match_the_declared_fields(office, world):
    """Việc kiểm tra đơn ở luồng bán buôn; bước AI trước đó do chủ bỏ qua."""
    run_id = await office.desk.start("wf_wholesale_order", "u_admin", "ou_trade_sales", {"message": "Lấy 2 máy bơm"}, "r1")
    await office.status(run_id, "exception")
    await office.desk.resolve(run_id, "u_owner", "skip", "Nhập tay")
    task = str((await office.task(run_id))["id"])
    good = {"customer_id": "KH-2", "items": [{"product_id": "SP-1", "quantity": 2}], "discount": 8}
    with pytest.raises(NotAllowed, match="Chưa nhập Đại lý"):
        await office.desk.complete_task(task, "u_admin", {**good, "customer_id": None})
    with pytest.raises(NotAllowed, match="không giao cho bạn"):
        await office.desk.complete_task(task, "u_sale", good)
    await office.desk.complete_task(task, "u_admin", good)
    with pytest.raises(NotAllowed, match=TAKEN):
        await office.desk.complete_task(task, "u_admin", good)

    ask = await office.approval(run_id)  # trả lại để sửa: việc mới kèm lời nhắn của người duyệt
    await office.desk.decide(str(ask["id"]), "u_head", "returned", "Giảm còn 5%")
    again = await office.task(run_id)
    assert again["note"] == "Giảm còn 5%" and again["visit"] == 2
    await office.desk.complete_task(str(again["id"]), "u_admin", {**good, "discount": 5})
    await office.waiting_delivery(run_id)
    assert world.sql("SELECT acting_user FROM runtime.tool_call WHERE tool = 'sales.create_order'") == [{"acting_user": "u_admin"}]


async def test_explain_names_rule_row_release_and_person(office, world):
    run_id = await office.order(discount=8)
    await office.desk.decide(str((await office.approval(run_id))["id"]), "u_head", "approved", "Khách quen")
    await office.deliver(await office.waiting_delivery(run_id))
    await office.status(run_id, "done")
    lines = await office.desk.explain(run_id)
    text = [f"{x.step}: {x.text}" if x.step else x.text for x in lines]
    assert text[0] == "Lan bắt đầu “Đơn nhân viên nhập tay”, theo bản phát hành số 1"
    assert "Xét chiết khấu: Quy tắc “Thẩm quyền duyệt chiết khấu” (Quy chế bán hàng, mục 4.2), dòng 3, bản phát hành số 1: cần Trưởng phòng duyệt" in text
    assert "Theo cấp của quy tắc: Bình duyệt: Khách quen" in text
    assert "Tạo đơn bán: Lan gọi sales.create_order: xong" in text
    assert text[-1] == "Hồ sơ hoàn tất"


async def test_clicks_survive_a_lost_signal(temporal, engine, world, new_office):
    """Lời nhắc tới luồng bị mất. Lần quét sau nhắc lại, và hồ sơ đi tiếp."""
    from engine.desk import Desk
    from engine.worker import make_worker

    class Deaf(Desk):
        async def _signal(self, *a):
            pass

    office = new_office(temporal, Deaf(engine, temporal.client), world)
    async with make_worker(temporal.client, engine, world.sources):
        run_id = await office.order(discount=8)
        await office.desk.decide(str((await office.approval(run_id))["id"]), "u_head", "approved")
        await temporal.sleep(60)
        assert world.rows("order") == []
        await Desk(engine, temporal.client).sweep()
        await office.waiting_delivery(run_id)


async def test_finishing_and_cancelling_a_task_at_once_never_deadlocks(world, engine):
    from concurrent.futures import ThreadPoolExecutor

    from engine.desk import Desk

    desk, run_id = Desk(engine, None), world.new_run()

    def close(task_id):
        with engine.begin() as c:
            return waits.look(c, waits.TASK, task_id, "cancelled")

    def finish(task_id):
        try:
            desk._complete(task_id, "u_admin", {})
        except NotAllowed as e:
            assert "đã bị hủy" in str(e)

    with ThreadPoolExecutor(8) as pool:
        ids = [str(uuid.uuid4()) for _ in range(40)]
        for i in ids:
            world.sql("INSERT INTO runtime.task (id, run_id, step, visit, attempt, kind, role_id, at, org_unit_id, fields) "
                      "VALUES (:i, :r, 'x', 1, 1, 'human', 'role_sales_admin', 'unit', 'ou_trade_sales', '{}')", i=i, r=run_id)
        for job in [pool.submit(f, i) for i in ids for f in (finish, close)]:
            job.result()
