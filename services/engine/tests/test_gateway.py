from concurrent.futures import ThreadPoolExecutor

import pytest

from adapters import ResultUnknown, SourceDown
from engine.gateway import Call, Caller, Denied, Gateway
from modules import ToolRefused

ONE = [{"product_id": "SP-1", "quantity": 1}]


@pytest.fixture
def gw(world):
    return Gateway(world.engine, world.sources)


@pytest.fixture
def order_call(world):
    run = world.new_run()

    def make(key="k1", user="u_sale", run_id=run, unit="ou_trade_sales", **args):
        given = {"customer_id": "KH-1", "items": ONE, "discount": 0, **args}
        return Call("sales.create_order", "mi_ban1", given, key, Caller(user, unit, run_id, "order", 1))

    return make


def test_read_tool_goes_across_two_sources(gw, world):
    who = Caller(None, "ou_trade_sales", world.new_run(), "quote", 1)
    r = gw.call(Call("sales.quote_order", "mi_ban1", {"customer_id": "KH-1", "items": ONE, "discount": 5}, "q", who))
    assert r.status == "ok" and r.data == {"total": 9_500_000, "below_floor": False}


def test_same_key_twice_writes_once(gw, world, order_call):
    assert gw.call(order_call()) == gw.call(order_call())
    assert len(world.rows("order")) == 1


def test_source_wrote_but_the_answer_was_lost(gw, world, order_call):
    world.fail("order", "create", "after", "unknown")
    with pytest.raises(ResultUnknown):
        gw.call(order_call())
    r = gw.call(order_call())
    [order] = world.rows("order")
    assert r.status == "ok" and r.data == {"order_id": order["order_id"]}


def test_write_after_restore_finds_the_old_document(gw, world, order_call):
    """Vừa khôi phục bản sao lưu lấy từ trước lệnh này: CSDL không nhớ gì, còn nguồn thì đã có đơn."""
    first = gw.call(order_call())
    world.sql("DELETE FROM runtime.tool_call")
    again = gw.call(order_call())
    assert again.data == first.data and again.wrote and len(world.rows("order")) == 1


def test_last_item_reserved_then_answer_lost(gw, world):
    """Hàng vừa giữ xong thì tồn đã hết: gọi lại không được trả lời là thiếu hàng."""
    run = world.new_run()
    made = gw.call(Call("sales.create_order", "mi_ban1", {"customer_id": "KH-2", "items": ONE}, "o", Caller("u_sale", "ou_trade_sales", run, "order", 1)))
    call = Call("inventory.reserve", "mi_kho1", {"order_id": made.data["order_id"], "customer_id": "KH-2", "order_value": 1, "product_id": "SP-1", "quantity": 10},
                "r", Caller(None, "ou_trade_sales", run, "reserve", 1))
    world.fail("reservation", "create", "after", "unknown")
    with pytest.raises(ResultUnknown):
        gw.call(call)
    assert gw.call(call).data == {"reserved": True} and len(world.rows("reservation")) == 1


def test_source_that_cannot_be_searched_goes_to_a_person(gw, world, order_call):
    world.sources["sys_3"].can_find_by_key = False
    world.fail("order", "create", "after", "unknown")
    with pytest.raises(ResultUnknown):
        gw.call(order_call())
    assert [gw.call(order_call()).status for _ in range(2)] == ["unknown", "unknown"] and len(world.rows("order")) == 1


def test_source_down_leaves_no_trace_of_a_write(gw, world, order_call):
    world.sources["sys_3"].can_find_by_key = False
    world.fail("order", "create", "before", "down")
    with pytest.raises(SourceDown):
        gw.call(order_call())
    assert gw.call(order_call()).status == "ok" and len(world.rows("order")) == 1


def test_same_key_with_other_arguments_is_an_error(gw, order_call):
    gw.call(order_call())
    with pytest.raises(Denied, match="lệnh khác"):
        gw.call(order_call(discount=5))


def test_two_threads_same_key_write_once(gw, world, order_call):
    with ThreadPoolExecutor(4) as pool:
        got = list(pool.map(lambda _: gw.call(order_call()), range(4)))
    assert len({r.data["order_id"] for r in got}) == 1 and len(world.rows("order")) == 1


def test_write_behind_a_rule_cannot_be_called_directly(gw, world, order_call):
    with pytest.raises(Denied, match="luồng"):
        gw.call(order_call(run_id=None))
    assert world.rows("order") == []


def test_direct_reason_lets_a_screen_write(gw, world, minh_phat, order_call):
    minh_phat["views"]["view_quick_order"]["methods"]["create"] = {
        "label": "Gửi đơn", "on": {"block": "form", "event": "submit"}, "run": {"tool": "sales.create_order"}, "direct_reason": "Odoo tự duyệt chiết khấu."}
    world.publish(minh_phat)
    assert gw.call(order_call(run_id=None)).status == "ok"


def test_workflow_only_tool_needs_a_run(gw):
    with pytest.raises(Denied):
        gw.call(Call("accounting.issue_einvoice", "mi_kt1", {"order_id": "DH-1"}, "i", Caller("u_accountant", "ou_trade")))


def test_nobody_without_a_run_is_not_the_system(gw):
    with pytest.raises(Denied):
        gw.call(Call("accounting.customer_debt", "mi_kt1", {"customer_id": "KH-1"}, "x", Caller(None, "ou_trade")))


def test_user_without_write_access_is_denied_and_logged(gw, world, order_call):
    with pytest.raises(Denied, match="Thu"):
        gw.call(order_call(user="u_accountant"))
    [entry] = world.sql("SELECT actor, action, data FROM audit.entry")
    assert (entry["actor"], entry["action"], entry["data"]["tool"]) == ("u_accountant", "tool.denied", "sales.create_order")
    assert world.rows("order") == []


def test_reading_needs_access_too(gw):
    debt = lambda user: gw.call(Call("accounting.customer_debt", "mi_kt1", {"customer_id": "KH-1"}, "x", Caller(user, "ou_trade")))
    assert debt("u_accountant").data["credit_limit"] == 100_000_000
    with pytest.raises(Denied):
        debt("u_sale")


def test_permission_removed_in_a_newer_release_applies_at_once(gw, world, minh_phat, order_call):
    minh_phat["roles"]["role_sales_rep"]["system_access"]["sys_3"]["tools"] = {"sales.create_order": "deny"}
    minh_phat["roles"]["role_sales_rep"]["menu"] = {}
    minh_phat["roles"]["role_sales_rep"].pop("home", None)
    minh_phat["roles"]["role_sales_rep"].pop("duties", None)
    call = order_call()  # hồ sơ bắt đầu ở bản 1
    world.publish(minh_phat)
    with pytest.raises(Denied):
        gw.call(call)


@pytest.mark.parametrize("change, said", [({"customer_id": None}, "customer_id"), ({"la": 1}, "la")])
def test_missing_or_unknown_arguments(gw, order_call, change, said):
    with pytest.raises(ToolRefused, match=said):
        gw.call(order_call(**change))


def test_declared_tool_without_code_says_so(gw, world):
    with pytest.raises(ToolRefused, match="chưa làm"):
        gw.call(Call("sales.revenue_summary", "mi_ban1", {}, "x", Caller(None, "ou_trade_sales", world.new_run(), "s", 1)))


def test_allow_again_keeps_what_was_written(gw, world):
    run = world.new_run()
    who = lambda step: Caller(None if step == "reserve" else "u_sale", "ou_trade_sales", run, step, 1)
    order = gw.call(Call("sales.create_order", "mi_ban1", {"customer_id": "KH-2", "items": ONE}, "o", who("order"))).data["order_id"]
    line = lambda i, q: gw.call(Call("inventory.reserve", "mi_kho1", {"order_id": order, "customer_id": "KH-2", "order_value": 1, "product_id": f"SP-{i}", "quantity": q}, f"r{i}", who("reserve")))
    assert [line(1, 1).data, line(2, 11).data] == [{"reserved": True}, {"reserved": False}]
    world.source("stock").seed("stock", [{"product_id": "SP-2", "warehouse_id": "K2", "on_hand": 20}])
    assert line(2, 11).data == {"reserved": False}  # chưa ai bấm thử lại thì giữ câu trả lời cũ
    gw.allow_again(run, "reserve", 1)
    assert [line(1, 1).data, line(2, 11).data] == [{"reserved": True}] * 2
    assert sorted(r["quantity"] for r in world.rows("reservation")) == [1, 11]


def test_every_write_leaves_a_trace(gw, world, order_call):
    call = order_call()
    gw.call(call)
    [step] = world.sql("SELECT step, visit, kind, data FROM runtime.trace_step WHERE kind = 'tool'")
    assert (step["step"], step["data"]["tool"], step["data"]["by"]) == ("order", "sales.create_order", "u_sale")
    assert [e["action"] for e in world.sql("SELECT action FROM audit.entry")] == ["tool.write"]


def test_half_made_document_is_finished_not_skipped(gw, world, order_call, monkeypatch):
    """Nguồn mới có bản nháp: phải gọi ghi lần nữa để làm nốt, không coi là xong."""
    source, wrote = type(world.source("order")), []
    real = source.write
    monkeypatch.setattr(source, "find_by_key", lambda self, entity, key: {"order_id": "DH-1", "unfinished": True} if entity == "order" else None)
    monkeypatch.setattr(source, "write", lambda self, entity, op, data, **kw: wrote.append(entity) or real(self, entity, op, data, **kw))
    assert gw.call(order_call()).status == "ok" and wrote == ["order"]


def test_refusal_by_the_source_leaves_nothing_started(gw, world, order_call, monkeypatch):
    from adapters import SourceRefused

    def no(*a, **k):
        raise SourceRefused("Odoo không cho ghi")

    monkeypatch.setattr(type(world.source("order")), "write", no)
    with pytest.raises(ToolRefused, match="không cho ghi"):
        gw.call(order_call())
    assert world.sql("SELECT 1 FROM runtime.tool_call WHERE tool = 'sales.create_order'") == []


def test_stock_already_held_by_the_source_is_not_short(gw, world):
    """Odoo giữ hàng ngay khi xác nhận đơn, nên tồn đã trừ rồi."""
    run = world.new_run()
    left = sum(s["available"] for s in world.source("stock").read("stock", product_id="SP-1"))
    ask = lambda step: gw.call(Call("inventory.reserve", "mi_kho1", {"order_id": "DH-9", "customer_id": "KH-2", "order_value": 1, "product_id": "SP-1", "quantity": left}, f"{run}:{step}", Caller(None, "ou_trade_sales", run, step, 1)))
    assert ask("a").data == {"reserved": True}
    again = ask("b")
    assert again.data == {"reserved": True} and not again.wrote
