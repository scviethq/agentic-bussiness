"""Đổi con số trên bản chạy: ai được đổi, bao giờ có hiệu lực, và hồ sơ nào theo số nào."""

import json
from datetime import UTC, datetime, timedelta

import pytest
import sqlalchemy as sa

from engine import config
from engine.config import Change, Conflict
from engine.desk import NotAllowed

LAN, BINH = "lan@example.vn", "binh@example.vn"
HEAD_5 = [Change("self_approve_max", None, 7)]


@pytest.fixture
def put(world):
    """Đề nghị đổi, như Studio gửi sang."""

    def go(changes, by=LAN, others=True, effective_at=None, base=None, reason="Chạy khuyến mãi", **kw):
        base = config.state(world.engine).base if base is None else base
        return config.propose(world.engine, changes, by=by, others=others, reason=reason, effective_at=effective_at, base=base, **kw)

    return go


def number(world, param="self_approve_max"):
    return next(p for p in config.state(world.engine).params if p.param == param)


def version(world, no):
    return next(v for v in config.state(world.engine).versions if v.no == no)


def test_nothing_set_yet(world):
    state = config.state(world.engine)
    assert (state.base, state.versions, state.holidays) == (0, [], [])
    assert state.org_units["ou_trade_sales"] == "Phòng Kinh doanh"
    assert (number(world).value, number(world).default, number(world).version) == (5, 5, None)


def test_number_that_needs_two_people_waits(world, put):
    no = put(HEAD_5)
    assert version(world, no).status == "waiting" and number(world).value == 5
    config.decide(world.engine, no, by=BINH, approve=True, note="")
    assert (number(world).value, number(world).version) == (7, no)


def test_nobody_confirms_their_own_change(world, put):
    no = put(HEAD_5)
    with pytest.raises(NotAllowed, match="người khác"):
        config.decide(world.engine, no, by=LAN, approve=True, note="")
    config.decide(world.engine, no, by=LAN, approve=False, note="Nhầm số")  # tự rút lại thì được
    assert version(world, no).status == "rejected" and number(world).value == 5


def test_a_refusal_says_why(world, put):
    no = put(HEAD_5)
    with pytest.raises(NotAllowed, match="lý do"):
        config.decide(world.engine, no, by=BINH, approve=False, note=" ")
    config.decide(world.engine, no, by=BINH, approve=False, note="Cao quá")
    with pytest.raises(NotAllowed, match="đã có người"):
        config.decide(world.engine, no, by=BINH, approve=True, note="")
    assert version(world, no).decision_note == "Cao quá"


def test_number_without_the_mark_applies_at_once(world, put):
    no = put([Change("big_order", None, 300_000_000)])
    assert version(world, no).status == "applied" and number(world, "big_order").value == 300_000_000


@pytest.mark.parametrize("fallback", ["block", "delay_24h"])
def test_only_one_person_follows_the_policy(world, publish, minh_phat, patched, put, fallback):
    publish(patched(minh_phat, [[["business", "approval_policy", "second_approval_fallback"], fallback]]))
    if fallback == "block":
        with pytest.raises(NotAllowed, match="người thứ hai"):
            put(HEAD_5, others=False)
        return
    no = put(HEAD_5, others=False)
    v = version(world, no)
    assert v.status == "applied" and number(world).value == 5
    assert timedelta(hours=23, minutes=59) < v.effective_at - datetime.now(UTC) <= timedelta(hours=24)


def test_effective_date_is_never_in_the_past(world, put):
    with pytest.raises(NotAllowed, match="đã qua"):
        put(HEAD_5, effective_at=datetime.now(UTC) - timedelta(days=1))
    no = put(HEAD_5, effective_at=datetime.now(UTC) + timedelta(milliseconds=300))
    world.sql("SELECT pg_sleep(0.5)")
    config.decide(world.engine, no, by=BINH, approve=True, note="")
    v = version(world, no)
    assert v.effective_at >= v.decided_at - timedelta(seconds=1)


def test_a_number_set_for_a_later_day(world, put):
    later = datetime.now(UTC) + timedelta(days=3)
    no = put([Change("big_order", None, 300_000_000)], effective_at=later)
    assert number(world, "big_order").value == 200_000_000 and version(world, no).effective_at == later


def test_second_editor_is_told_the_number_moved(world, put):
    put([Change("big_order", None, 300_000_000)], base=0)
    with pytest.raises(Conflict, match="Vừa có người đổi"):
        put([Change("big_order", None, 250_000_000)], base=0)


def test_a_number_waiting_for_someone_is_not_proposed_twice(world, put):
    put(HEAD_5)
    with pytest.raises(NotAllowed, match="đang chờ xác nhận"):
        put([Change("self_approve_max", None, 6)], by=BINH)


@pytest.mark.parametrize("changes, said", [
    ([], "Chưa đổi"), ([Change("khong_co", None, 1)], "không có"), ([Change("head_approve_max", "ou_la", 12)], "đơn vị"),
    ([Change("self_approve_max", None, 11)], "từ 0 đến 10"), ([Change("self_approve_max", None, 6)] * 2, "hai lần")])
def test_what_cannot_be_proposed(world, put, changes, said):
    with pytest.raises(NotAllowed, match=said):
        put(changes)


def test_two_changes_that_contradict(world, put):
    """Mỗi đề nghị đứng một mình thì hợp lệ; xác nhận cái thứ hai mới thành trái nhau."""
    first, second = put([Change("self_approve_max", None, 9)]), put([Change("head_approve_max", None, 8)])
    config.decide(world.engine, first, by=BINH, approve=True, note="")
    with pytest.raises(NotAllowed, match="phải nhỏ hơn"):
        config.decide(world.engine, second, by=BINH, approve=True, note="")


def test_an_old_problem_does_not_block_other_changes(world, publish, minh_phat, patched, put):
    """Quay về bản cũ làm một số nằm ngoài khoảng: số khác vẫn đổi được."""
    config.decide(world.engine, put([Change("self_approve_max", None, 8)]), by=BINH, approve=True, note="")
    publish(patched(minh_phat, [[["params", "self_approve_max", "max"], 6]]))
    assert (number(world).value, number(world).fallen_back) == (5, True)
    put([Change("big_order", None, 300_000_000)])


def test_the_same_command_twice_makes_one_version(world, put):
    assert put(HEAD_5, base=0, request_id="a") == put(HEAD_5, base=0, request_id="a") == 1


def test_applied_version_cannot_be_changed(world, put):
    no = put([Change("big_order", None, 300_000_000)])
    for text in ("UPDATE config.version SET reason = 'x'", "DELETE FROM config.version", "UPDATE config.param_value SET value = '1'",
                 "DELETE FROM config.param_value", f"INSERT INTO config.param_value VALUES ({no}, 'x', NULL, '1')"):
        with pytest.raises(sa.exc.DBAPIError, match="không sửa"):
            world.sql(text)


def test_units_have_their_own_number(world, put):
    config.decide(world.engine, put([Change("head_approve_max", "ou_trade", 12)]), by=BINH, approve=True, note="")
    p = number(world, "head_approve_max")
    assert p.value == 15 and [(u.org_unit_id, u.value) for u in p.units if u.held] == [("ou_trade", 12)]
    config.decide(world.engine, put([Change("head_approve_max", "ou_trade", None)]), by=BINH, approve=True, note="")
    assert number(world, "head_approve_max").units == []


def test_a_unit_shows_the_number_it_really_uses(world, put):
    """Phòng Kinh doanh không đặt riêng nên theo Công ty Thương mại, không theo mức chung."""
    config.decide(world.engine, put([Change("head_approve_max", "ou_trade", 12)]), by=BINH, approve=True, note="")
    units = {u.org_unit_id: (u.value, u.held) for u in number(world, "head_approve_max").units}
    assert (units["ou_trade"], units["ou_trade_sales"]) == ((12, True), (12, False)) and "ou_mfg" not in units


def test_scheduled_numbers_are_shown_in_order(world, put):
    """Tết đặt 8 rồi về 5: màn hình phải thấy cả hai để gửi được lần thứ hai."""
    tet, after = datetime(2099, 2, 1, tzinfo=UTC), datetime(2099, 2, 10, tzinfo=UTC)
    for value, moment in ((8, tet), (5, after)):
        config.decide(world.engine, put([Change("self_approve_max", None, value)], effective_at=moment), by=BINH, approve=True, note="")
    p = number(world)
    assert (p.value, p.held) == (5, True) and [(x.value, x.effective_at) for x in p.planned] == [(8, tet), (5, after)]
    config.decide(world.engine, put([Change("self_approve_max", None, 5)], effective_at=tet), by=BINH, approve=True, note="")
    assert number(world).planned == []  # đặt lại đúng lúc hẹn là bỏ hẹn


def test_a_number_the_release_rejects_can_still_be_cleared(world, publish, minh_phat, patched, put):
    config.decide(world.engine, put([Change("self_approve_max", None, 8)]), by=BINH, approve=True, note="")
    publish(patched(minh_phat, [[["params", "self_approve_max", "max"], 6]]))
    assert (number(world).fallen_back, number(world).held) == (True, True)
    config.decide(world.engine, put([Change("self_approve_max", None, None)]), by=BINH, approve=True, note="")
    assert (number(world).fallen_back, number(world).held) == (False, False)


def test_holidays_are_one_list(world):
    one = config.set_holidays(world.engine, {"2027-02-05": "Tết", "2027-02-08": "Tết"}, by=LAN, reason="Tết", base=0)
    config.set_holidays(world.engine, {"2027-02-08": "Tết"}, by=LAN, reason="Bớt một ngày", base=one)
    assert [(str(d), n) for d, n in config.state(world.engine).holidays] == [("2027-02-08", "Tết")]
    with pytest.raises(NotAllowed, match="2027-02-30"):
        config.set_holidays(world.engine, {"2027-02-30": "Sai"}, by=LAN, reason="x", base=2)


# ---- hồ sơ dùng con số nào


def apply(world, put, changes):
    no = put(changes)
    if version(world, no).status == "waiting":
        config.decide(world.engine, no, by=BINH, approve=True, note="")
    return no


async def test_six_percent_follows_the_new_number(office, world, put):
    run_id = await office.order(discount=6)
    await office.approval(run_id)
    no = apply(world, put, HEAD_5)
    second = await office.order(discount=6)
    await office.waiting_delivery(second)
    said = " ".join(x.text for x in await office.desk.explain(second))
    assert f"cấu hình số {no}" in said and "không cần duyệt" in said
    assert "cấu hình" not in " ".join(x.text for x in await office.desk.explain(run_id))


async def test_waiting_run_keeps_its_number(office, world, put):
    """Hồ sơ cũ mà hỏi lại quy tắc, như sau khi trả lại để sửa, thì vẫn theo mức cũ."""
    run_id = await office.order(discount=6)
    await office.approval(run_id)
    apply(world, put, HEAD_5)
    ask = lambda r: config.values(world.engine, world.program(), run_id=r).params["self_approve_max"]
    later = world.new_run()
    assert (ask(run_id), ask(later)) == (5, 7)


async def test_hard_rule_uses_the_number_too(office, world, publish, minh_phat, patched, put):
    """Hạn mức nợ so với một con số doanh nghiệp đặt."""
    publish(patched(minh_phat, [
        [["params", "extra_limit"], {"label": "Cho nợ thêm", "type": "money", "default": 0, "min": 0, "max": 500_000_000, "apply": "immediately"}],
        [["rules", "rule_credit_limit", "when"], {"exposure": {"gt": "$params.extra_limit"}}]]))
    apply(world, put, [Change("extra_limit", None, 500_000_000)])
    run_id = await office.order(customer="KH-1", items=[{"product_id": "SP-1", "quantity": 1}])
    await office.waiting_delivery(run_id)
    [hard] = world.sql("SELECT data FROM runtime.trace_step WHERE run_id = :r AND kind = 'hard_rule' AND data->>'rule_id' = 'rule_credit_limit'", r=run_id)
    assert hard["data"]["config"] == [1] and hard["data"]["hit"] is False


async def test_immediate_number_reaches_a_running_flow(office, world, publish, minh_phat, patched, put):
    """Hồ sơ đang kẹt ở bước trước. Đổi thời hạn rồi mới gỡ: bước duyệt theo thời hạn mới."""
    publish(patched(minh_phat, [[["params", "approval_deadline", "apply"], "immediately"]]))
    world.fail("product", "read", "before", "down", times=5)
    run_id = await office.order(discount=8)
    await office.status(run_id, "exception")
    apply(world, put, [Change("approval_deadline", None, "24h")])
    await office.desk.resolve(run_id, "u_owner", "retry", "Đã bật lại")
    ask = await office.approval(run_id)
    assert timedelta(hours=20) < ask["due_at"] - ask["created_at"] < timedelta(hours=30)


async def test_deadline_skips_a_holiday(office, world, publish, minh_phat, patched):
    doc = patched(minh_phat, [[["workflows", "wf_quick_order", "steps", "approve", "expires_after"], "2wd"]])
    publish(doc)
    before = await office.approval(await office.order(discount=8))
    off = {str((datetime.now(UTC) + timedelta(days=n)).date()): "Nghỉ" for n in range(1, 11)}
    config.set_holidays(world.engine, off, by=LAN, reason="Nghỉ", base=0)
    after = await office.approval(await office.order(discount=8))
    assert after["due_at"] - before["due_at"] > timedelta(days=7)


def test_run_input_reads_back_from_0_4_0():
    """Đầu vào lưu từ 0.4.0 không có `holidays` và `live`."""
    from engine.workflow import RunInput

    old = {"run_id": "r", "definition": {}, "subflows": {}, "release_seq": 1, "params": {}, "working_time": None, "start": {}, "requester": "u", "org_unit_id": "o"}
    assert (RunInput(**json.loads(json.dumps(old))).holidays, RunInput(**old).live) == ([], [])
