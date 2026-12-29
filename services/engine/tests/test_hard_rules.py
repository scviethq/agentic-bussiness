from concurrent.futures import ThreadPoolExecutor

import pytest

from engine.gateway import Call, Caller, Gateway

SALES = "ou_trade_sales"


@pytest.fixture
def gw(world):
    return Gateway(world.engine, world.sources)


@pytest.fixture
def deal(gw, world):
    """Một hồ sơ đơn hàng: tạo đơn, giữ hàng từng dòng, duyệt."""

    class Deal:
        def __init__(self, customer="KH-1", value=60_000_000, quantity=6):
            self.customer, self.value, self.run, self.order = customer, value, world.new_run(), None
            self.items = [{"product_id": "SP-1", "quantity": quantity}]

        def create(self, discount=0):
            r = gw.call(Call("sales.create_order", "mi_ban1", {"customer_id": self.customer, "items": self.items, "discount": discount},
                             f"{self.run}:order:1", Caller("u_sale", SALES, self.run, "order", 1)))
            self.order = r.data.get("order_id")
            return r

        def reserve(self, line=0, product="SP-1", quantity=1, value=None, attempt=1):
            return gw.call(Call("inventory.reserve", "mi_kho1", {"order_id": self.order, "customer_id": self.customer, "order_value": value or self.value,
                                                                 "product_id": product, "quantity": quantity},
                                f"{self.run}:reserve:1:{line}", Caller(None, SALES, self.run, "reserve", 1, attempt)))

    return Deal


def approve(world, approval_id, status="approved"):
    world.sql("UPDATE runtime.approval SET status = :s WHERE id = :i", s=status, i=approval_id)


def test_within_the_limit(deal):
    d = deal()
    d.create()
    assert d.reserve().status == "ok"


def test_second_order_after_the_first_is_blocked(deal, world):
    a, b = deal(), deal()
    a.create()
    assert a.reserve().status == "ok"
    b.create()
    r = b.reserve()
    assert r.status == "needs_approval" and r.rule_id == "rule_credit_limit" and "vượt hạn mức" in r.reason
    assert len(world.rows("reservation")) == 1


def test_two_orders_together_never_pass_the_limit(deal, world):
    a, b = deal(), deal()

    def go(d):
        d.create()
        return d.reserve().status

    with ThreadPoolExecutor(2) as pool:
        got = list(pool.map(go, (a, b)))
    assert got.count("ok") <= 1 and len(world.rows("reservation")) == got.count("ok")


def test_two_orders_for_the_last_items(deal, world):
    a, b = deal("KH-2"), deal("KH-2")
    a.create(), b.create()
    with ThreadPoolExecutor(2) as pool:
        got = list(pool.map(lambda d: d.reserve(quantity=10).data["reserved"], (a, b)))
    assert sorted(got) == [False, True] and len(world.rows("reservation")) == 1


def test_missing_debt_figure_blocks(deal):
    d = deal("KH-9")
    d.create()
    r = d.reserve()
    assert r.status == "blocked" and "debt" in r.reason and "accounting.customer_debt" in r.reason


def test_floor_price_needs_the_director_then_goes_through_once(deal, world):
    d = deal("KH-2")
    first = d.create(discount=20)
    assert first.status == "needs_approval" and world.rows("order") == []
    [a] = world.sql("SELECT rule_id, levels, status, command, facts, requested_by FROM runtime.approval")
    assert a["levels"] == [[{"role_id": "role_company_director", "at": "company"}]] and a["requested_by"] == "u_sale"
    assert a["command"]["args"]["discount"] == 20 and a["facts"] == {"below_floor": True}
    assert d.create(discount=20).approval_id == first.approval_id  # hỏi lại khi chưa ai duyệt: vẫn đúng hồ sơ duyệt đó
    approve(world, first.approval_id)
    assert d.create(discount=20).status == "ok" and d.create(discount=20).status == "ok" and len(world.rows("order")) == 1


def test_waiver_lasts_two_working_days(deal, world):
    from core.worktime import LOCAL, add_wait
    d = deal(value=200_000_000)
    d.create()
    d.reserve()
    [a] = world.sql("SELECT due_at, created_at FROM runtime.approval")
    want = add_wait(a["created_at"], "2wd", {"days": ["mon", "tue", "wed", "thu", "fri", "sat"], "start": "08:00", "end": "17:00"})
    assert abs((a["due_at"].astimezone(LOCAL) - want).total_seconds()) < 5


def test_one_approval_covers_every_line_of_the_order(deal, world):
    d = deal(value=200_000_000)
    d.create()
    approve(world, d.reserve(0).approval_id)
    assert [d.reserve(i, f"SP-{i + 1}").status for i in range(3)] == ["ok"] * 3
    assert len(world.sql("SELECT id FROM runtime.approval")) == 1


def test_approval_does_not_fit_another_run_or_other_figures(deal, world):
    a, b = deal(value=200_000_000), deal(value=200_000_000)
    a.create(), b.create()
    approve(world, a.reserve(0).approval_id)
    assert a.reserve(0).status == "ok"
    assert a.reserve(1, value=300_000_000).status == "needs_approval"
    assert b.reserve(0).status == "needs_approval"


@pytest.mark.parametrize("status", ["rejected", "expired"])
def test_refused_approval_blocks_until_someone_retries(deal, world, gw, status):
    d = deal(value=200_000_000)
    d.create()
    first = d.reserve()
    approve(world, first.approval_id, status)
    assert d.reserve().status == "blocked" and d.reserve().status == "blocked"
    gw.allow_again(d.run, "reserve", 1)
    again = d.reserve(attempt=2)
    assert again.status == "needs_approval" and again.approval_id != first.approval_id


def test_other_hard_rules_still_run_after_an_approval(deal, world, minh_phat):
    d = deal(value=200_000_000)
    d.create()
    approve(world, d.reserve().approval_id)
    minh_phat["rules"]["rule_small"] = {
        "name": "Không giữ quá 5 cái một dòng", "kind": "hard", "apply": "immediately", "on_tool": "inventory.reserve", "effect": "block", "message": "Quá 5 cái.",
        "input": {"quantity": {"type": "number", "required": True}}, "when": {"quantity": {"gt": 5}}}
    world.publish(minh_phat)  # quy tắc mới áp dụng ngay cho hồ sơ đang chạy
    r = d.reserve(quantity=6)
    assert (r.status, r.rule_id, r.reason) == ("blocked", "rule_small", "Quá 5 cái.") and world.rows("reservation") == []


def test_a_plain_block_is_not_offered_for_approval(deal, world, minh_phat):
    """Một quy tắc chặn hẳn thì thôi, không làm phiền giám đốc bằng quy tắc kia."""
    minh_phat["rules"]["rule_stop"] = {
        "name": "Ngừng bán", "kind": "hard", "apply": "immediately", "on_tool": "inventory.reserve", "effect": "block", "message": "Mặt hàng ngừng bán.",
        "input": {"product_id": {"type": "string", "required": True}}, "when": {"product_id": {"eq": "SP-1"}}}
    world.publish(minh_phat)
    d = deal(value=200_000_000)
    d.create()
    assert d.reserve().reason == "Mặt hàng ngừng bán." and world.sql("SELECT id FROM runtime.approval") == []


def test_trace_keeps_the_figures_and_the_release(deal, world):
    d = deal()
    d.create()
    d.reserve()
    [t] = world.sql("SELECT data FROM runtime.trace_step WHERE kind = 'hard_rule' AND step = 'reserve'")
    assert t["data"]["rule_id"] == "rule_credit_limit" and t["data"]["hit"] is False and t["data"]["release"] == 1
    assert t["data"]["facts"] == {"debt": 0, "open_orders": 0, "credit_limit": 100_000_000}
