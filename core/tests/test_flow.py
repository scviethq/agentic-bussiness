import asyncio
from copy import deepcopy

import pytest

from core.flow import Outcome, StepFailed, needed_fields, nested, run_flow
from core.simulate import Scripted

LINES = [{"product_id": f"SP-{i}", "quantity": 1} for i in range(3)]
ORDER = {"customer_id": "KH-1", "items": LINES, "discount": 3}
OK = {"quote": {"total": 50_000_000}, "order": {"order_id": "DH-1"}, "reserve": {"reserved": True}, "invoice": {"invoice_no": "HD-1"}}


@pytest.fixture
def play(minh_phat):
    """Chạy một luồng của Minh Phát với câu trả lời viết sẵn; `answers` đè lên đường chạy thẳng."""

    async def go(wf="wf_quick_order", start=None, change=None, **kw):
        answers = {**{k: Outcome("ok", v) for k, v in OK.items()}, "read": Outcome("ok", ORDER), "review": Outcome("done", ORDER, by="u_admin"),
                   "approve": Outcome("approved", by="u_boss"), "deliver": Outcome("received"), **kw.pop("answers", {})}
        definition = deepcopy(minh_phat["workflows"][wf])
        if change:
            change(definition)
        params = {k: p["default"] for k, p in minh_phat["params"].items()}
        fx = Scripted(answers, rules=minh_phat["rules"], params=params, **kw)
        begin = {"message": "x"} if wf == "wf_wholesale_order" else {**ORDER, **(start or {})}
        return fx, await run_flow(definition, begin, params, minh_phat["business"]["working_time"], fx)

    return go


steps = lambda r: [v.step for v in r.visits]


async def test_straight_run(play):
    fx, r = await play()
    assert (r.end, r.result) == ("done", "success")
    assert steps(r) == ["quote", "decide", "order", "reserve", "deliver", "invoice", "tell"]
    assert [(c.step, c.line, c.given.get("product_id")) for c in fx.calls if c.step == "reserve"] == [("reserve", i, f"SP-{i}") for i in range(3)]
    assert fx.sent == [("requester", "Đơn DH-1 đã giao và xuất hóa đơn HD-1.")]


async def test_deadline_counts_working_time(play):
    fx, _ = await play("wf_wholesale_order")
    assert fx.deadlines["review"].isoformat() == "2026-12-28T11:30:00+07:00"  # Scripted bắt đầu thứ Bảy 16:30, hạn 4wh


async def test_returned_for_changes_at_most_twice(play):
    fx, r = await play("wf_wholesale_order", start=None, answers={
        "review": Outcome("done", {**ORDER, "discount": 8}, by="u"), "approve": [Outcome("returned", reason="sửa lại giá")] * 3})
    assert steps(r).count("review") == 3 and r.result == "cancelled"
    assert fx.stuck_reasons == ["Theo cấp của quy tắc: đã trả lại 2 lần, không trả lại được nữa"]
    assert fx.notes == [None, "sửa lại giá", "sửa lại giá"]
    assert [v.n for v in r.visits if v.step == "review"] == [1, 2, 3]


async def test_undo_runs_backwards_line_by_line(play):
    fx, r = await play(answers={"reserve": [Outcome("ok", {"reserved": True}), Outcome("ok", {"reserved": True}), Outcome("blocked", reason="vượt hạn mức")]})
    assert (r.end, r.result) == ("stopped", "stopped")
    assert [(how, line) for how, line, _ in fx.undone] == [("inventory.release", 1), ("inventory.release", 0), ("sales.cancel_order", None)]
    assert fx.undone[0][2]["product_id"] == "SP-1" and fx.undone[2][2]["order_id"] == "DH-1"


async def test_rejected_order_was_never_written(play):
    fx, r = await play(start={"discount": 40}, answers={"approve": Outcome("rejected", by="u_boss", reason="giá thấp")})
    assert r.end == "stopped" and [c.step for c in fx.calls] == ["quote"] and fx.undone == []


async def test_cancel_waits_for_the_running_tool_then_undoes(play):
    fx, r = await play(cancel_during="order")
    assert steps(r)[-1] == "order" and r.result == "cancelled"
    assert [how for how, *_ in fx.undone] == ["sales.cancel_order"]


async def test_cancel_while_waiting(play):
    fx, r = await play(answers={"deliver": Outcome("cancelled")})
    assert r.result == "cancelled" and len(fx.undone) == 4


async def test_failed_undo_can_be_retried_or_left_to_a_person(play):
    fx, r = await play(answers={"deliver": Outcome("cancelled")}, undo_fails=2, decisions=[Outcome("retry"), Outcome("skip", reason="đã hủy tay")])
    assert r.result == "cancelled" and len(fx.undone) == 3 and all("Hoàn tác" in x for x in fx.stuck_reasons) and len(fx.stuck_reasons) == 2


async def test_retry_after_reaching_an_exception_end(play):
    short = [Outcome("ok", {"reserved": r}) for r in (True, False, True)]
    fx, r = await play(answers={"reserve": [*short, *[Outcome("ok", {"reserved": True})] * 3]}, decisions=[Outcome("retry")])
    assert r.end == "done"
    assert [(v.n, v.attempt) for v in r.visits if v.step == "reserve"] == [(1, 1), (1, 2)]
    assert "Giữ hàng" in fx.stuck_reasons[0]


async def test_lines_written_before_a_retry_are_undone_once(play):
    short = [Outcome("ok", {"reserved": r}) for r in (True, False, True)]
    fx, _ = await play(answers={"reserve": [*short, *[Outcome("ok", {"reserved": True})] * 3], "deliver": Outcome("cancelled")}, decisions=[Outcome("retry")])
    assert [line for how, line, _ in fx.undone] == [2, 1, 0, None]


async def test_blocked_without_on_blocked_is_stuck(play):
    fx, _ = await play(answers={"order": Outcome("blocked", reason="Đơn có mặt hàng bán dưới giá sàn.")}, change=lambda d: d["steps"]["order"].pop("on_blocked"))
    assert fx.stuck_reasons == ["Tạo đơn bán: Đơn có mặt hàng bán dưới giá sàn."]


async def test_failed_step_then_skip_with_data(play):
    fx, r = await play(answers={"quote": StepFailed("Phần mềm bán hàng đang ngừng")}, decisions=[Outcome("skip", {"total": 1000}, by="u_owner")])
    assert r.end == "done" and fx.stuck_reasons == ["Tính giá trị đơn: Phần mềm bán hàng đang ngừng"]


async def test_skip_needs_the_data_later_steps_read(play, minh_phat):
    fx, r = await play(answers={"quote": StepFailed("hỏng")}, decisions=[Outcome("skip"), Outcome("skip", {"total": 1})])
    assert r.end == "done" and "total" in fx.stuck_reasons[1]
    wf = minh_phat["workflows"]["wf_quick_order"]
    assert needed_fields(wf, "quote") == {"total"} and needed_fields(wf, "reserve") == {"all_reserved"}
    assert needed_fields(wf, "order") == {"order_id"} and needed_fields(wf, "tell") == set()


async def test_approval_cannot_be_skipped(play):
    fx, r = await play(start={"discount": 8}, answers={"approve": StepFailed("Chưa có ai giữ vai trò Trưởng phòng")}, decisions=[Outcome("skip"), Outcome("cancel")])
    assert r.result == "cancelled" and "không bỏ qua được" in fx.stuck_reasons[1]


async def test_more_than_200_lines_is_stuck_before_any_call(play):
    fx, _ = await play(start={"items": LINES * 67})
    assert "201" in fx.stuck_reasons[0] and not [c for c in fx.calls if c.step == "reserve"]


async def test_empty_list_is_stuck(play):
    fx, _ = await play(start={"items": []})
    assert "không có dòng nào" in fx.stuck_reasons[0]


BOTH = {
    "first": "both",
    "steps": {
        "both": {"type": "parallel", "branches": ["a", "b"], "join": "c"},
        "a": {"type": "tool", "tool": "x.a", "with": {}, "undo": "x.undo_a", "next": "c"},
        "b": {"type": "human_task", "role_id": "r", "expires_after": "1d", "on": {"done": "c", "expired": "no"}},
        "c": {"type": "tool", "tool": "x.c", "with": {"v": "$a.v", "w": "$b.w"}, "next": "yes"},
    },
    "ends": {"yes": {"result": "success"}, "no": {"result": "stopped", "undo": True}},
}


async def test_parallel_branches_join_once():
    fx = Scripted({"a": Outcome("ok", {"v": 1}), "b": Outcome("done", {"w": 2})})
    r = await run_flow(BOTH, {}, {}, None, fx)
    assert sorted(steps(r)) == ["a", "b", "both", "c"] and r.end == "yes"
    assert [c.given for c in fx.calls if c.step == "c"] == [{"v": 1, "w": 2}]


async def test_parallel_branch_that_ends_the_flow():
    fx = Scripted({"a": Outcome("ok", {"v": 1}), "b": Outcome("expired")})
    r = await run_flow(BOTH, {}, {}, None, fx)
    assert r.end == "no" and "c" not in steps(r) and [how for how, *_ in fx.undone] == ["x.undo_a"]


async def test_two_stuck_branches_are_asked_one_at_a_time():
    fx = Scripted({"a": [StepFailed("a hỏng"), Outcome("ok", {"v": 1})], "b": [StepFailed("b hỏng"), Outcome("done", {"w": 2})]},
                  decisions=[Outcome("retry"), Outcome("retry")])
    asking, most = 0, 0
    real = fx.stuck

    async def slow(v, reason, needs):
        nonlocal asking, most
        asking += 1
        most = max(most, asking)
        await asyncio.sleep(0.01)
        asking -= 1
        return await real(v, reason, needs)

    fx.stuck = slow
    r = await run_flow(BOTH, {}, {}, None, fx)
    assert r.end == "yes" and most == 1 and len(fx.stuck_reasons) == 2


async def test_timer_and_subflow():
    flow = {"first": "t", "steps": {"t": {"type": "timer", "wait": "$params.w", "next": "s"},
                                    "s": {"type": "subflow", "workflow_id": "wf_x", "with": {"a": 1}, "next": {"field": "end", "cases": {"good": "yes"}, "default": "no"}}},
            "ends": {"yes": {"result": "success"}, "no": {"result": "stopped"}}}
    fx = Scripted({"s": Outcome("ok", {"end": "good"})})
    r = await run_flow(flow, {}, {"w": "2d"}, None, fx)
    assert r.end == "yes" and fx.deadlines["t"].isoformat() == "2026-12-28T16:30:00+07:00"


CHILD = {"first": "make", "steps": {"make": {"type": "tool", "tool": "x.make", "with": {}, "undo": "x.unmake", "next": "good"}},
         "ends": {"good": {"result": "success"}}}
PARENT = {"first": "s", "steps": {"s": {"type": "subflow", "workflow_id": "wf_c", "next": "t"},
                                  "t": {"type": "tool", "tool": "x.t", "with": {}, "on_blocked": "no", "next": "yes"}},
          "ends": {"yes": {"result": "success"}, "no": {"result": "stopped", "undo": True}}}


async def test_parent_undoes_what_the_child_wrote():
    fx = Scripted({"s.1/make": Outcome("ok", {"id": 7}), "t": Outcome("blocked")})

    async def subflow(v, step, given):
        return await run_flow(CHILD, given, {}, None, nested(fx, v))

    fx.subflow = subflow
    seen = []
    real = fx.undo

    async def undo(v, step, given, line, sure):
        seen.append(v.step)
        await real(v, step, given, line, sure)

    fx.undo = undo
    r = await run_flow(PARENT, {}, {}, None, fx)
    assert r.end == "no" and seen == ["s.1/make"] and fx.undone == [("x.unmake", None, {"id": 7})]


async def test_undo_through_two_levels_of_subflow():
    """Mỗi tầng chỉ thêm tên của mình một lần."""
    middle = {**PARENT, "ends": {"yes": {"result": "success"}, "no": {"result": "success"}}}
    flows = {"wf_c": middle, "wf_inner": CHILD}
    middle = flows["wf_c"] = {**middle, "steps": {**middle["steps"], "s": {**middle["steps"]["s"], "workflow_id": "wf_inner"}}}
    fx = Scripted({"s.1/s.1/make": Outcome("ok", {"id": 7}), "s.1/t": Outcome("ok"), "t": Outcome("blocked")})
    seen = []

    async def subflow(v, step, given):
        return await run_flow(flows[step["workflow_id"]], given, {}, None, nested(fx, v))

    async def undo(v, step, given, line, sure):
        seen.append(v.step)

    fx.subflow, fx.undo = subflow, undo
    assert (await run_flow(PARENT, {}, {}, None, fx)).end == "no"
    assert seen == ["s.1/s.1/make"]


async def test_skipping_into_an_exception_end_asks_again(play):
    """Chủ bỏ qua bước giữ hàng và nói thật là chưa đủ hàng: vẫn là hồ sơ kẹt, không phải luồng đã xong."""
    fx, r = await play(answers={"reserve": [Outcome("ok", {"reserved": x}) for x in (True, False, True)]},
                       decisions=[Outcome("skip", {"all_reserved": False}), Outcome("skip", {"all_reserved": True})])
    assert r.result == "success" and len(fx.stuck_reasons) == 2


async def test_reason_names_the_step_and_the_line(play):
    fx, _ = await play(answers={"reserve": [Outcome("ok", {"reserved": x}) for x in (True, False, True)]})
    assert fx.stuck_reasons == ["Giữ hàng từng dòng: chưa xong dòng 2 (SP-1, 1)"]
    fx, _ = await play(answers={"deliver": Outcome("expired")})
    assert fx.stuck_reasons == ["Chờ kho giao xong: quá hạn mà chưa có kết quả"]


async def test_write_without_an_answer_is_checked_when_undoing(play):
    fx, r = await play(answers={"order": StepFailed("nguồn đang ngừng")})
    assert r.result == "cancelled" and fx.undone == [] and fx.unsure == [("order", None)]


async def test_skipped_write_is_undone_with_what_the_owner_entered(play):
    fx, r = await play(answers={"order": StepFailed("không rõ"), "deliver": Outcome("cancelled")}, decisions=[Outcome("skip", {"order_id": "DH-9"})])
    how, line, given = fx.undone[-1]
    assert (how, given["order_id"], fx.unsure) == ("sales.cancel_order", "DH-9", [])


async def test_optional_field_left_out_is_empty(play):
    def add_note(d):
        d["start"]["manual"]["input"]["note"] = {"type": "string"}
        d["steps"]["order"]["with"]["note"] = "$start.note"

    fx, r = await play(change=add_note)
    assert r.result == "success" and next(c for c in fx.calls if c.step == "order").given["note"] is None
