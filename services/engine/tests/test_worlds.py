"""Ba loại hồ sơ không lẫn nhau: Studio chạy thử, tài khoản thử trên trang của doanh nghiệp, người thật."""
import pytest
import sqlalchemy as sa

from engine import people
from engine.gateway import Call, Caller, Gateway
from engine.sources import Sources, ViewSources
from modules import ToolRefused

SALES = "ou_trade_sales"


@pytest.fixture
def three(engine, world):
    """Mỗi loại một nhân viên kinh doanh, và một trưởng phòng thử."""
    with engine.begin() as c:
        for who, trial, account, role in (("thu:x", True, False, "role_sales_rep"), ("a_lan", True, True, "role_sales_rep"),
                                          ("a_binh", True, True, "role_dept_head"), ("thu:head", True, False, "role_dept_head")):
            c.execute(sa.text("INSERT INTO registry.app_user (id, name, trial) VALUES (:u, :u, :t)"), {"u": who, "t": trial})
            c.execute(sa.text("INSERT INTO registry.user_role VALUES (:u, :r, :o)"), {"u": who, "r": role, "o": SALES})
            if account:
                c.execute(sa.text("INSERT INTO registry.account (user_id, email) VALUES (:u, :e)"), {"u": who, "e": f"{who}@example.vn"})
    return world


@pytest.fixture
def sources(engine, database_url, three):
    s = Sources(engine, database_url)
    yield s
    s.close()


def ask(three, engine, sources, who, tool, module="mi_ban1", **args):
    run = three.new_run(requester=who)
    return run, Gateway(engine, sources.of_run(run)).call(Call(tool, module, args, f"{run}:x", Caller(None, SALES, run, "x", 1)))


def test_who_belongs_where(engine, three):
    program = three.program()
    with engine.connect() as c:
        assert [people.world_of(c, u) for u in ("thu:x", "a_lan", "u_sale")] == ["studio", "sample", "real"]
        found = [people.holders(c, program, "role_dept_head", "unit", SALES, w) for w in ("real", "sample", "studio")]
        assert found == [["u_head"], ["a_binh"], ["thu:head"]]
        assert people.eligible(c, program, [{"role_id": "role_dept_head", "at": "unit"}], SALES, {"a_lan"}) == ["a_binh"]


def test_sample_order_shows_up_on_the_screen(engine, three, sources):
    """Tài khoản thử lên đơn cho một khách mẫu: đơn hiện ở màn hình, kho mẫu giảm, phần mềm thật không có gì."""
    screen = ViewSources(engine, trial=True)["sys_3"]
    customer, product = screen.read("customer")[0], screen.read("product")[0]
    stock = lambda: sum(s["available"] for s in ViewSources(engine, trial=True)["sys_1"].read("stock", product_id=product["product_id"]))
    before = stock()
    run = three.new_run(requester="a_lan")
    gate = Gateway(engine, sources.of_run(run))
    items = [{"product_id": product["product_id"], "quantity": 1}]
    made = gate.call(Call("sales.create_order", "mi_ban1", {"customer_id": customer["customer_id"], "items": items, "discount": 0}, f"{run}:order", Caller("a_lan", SALES, run, "order", 1)))
    held = gate.call(Call("inventory.reserve", "mi_kho1", {"order_id": made.data["order_id"], "customer_id": customer["customer_id"], "order_value": product["price"],
                                                          "product_id": product["product_id"], "quantity": 1}, f"{run}:reserve", Caller(None, SALES, run, "reserve", 1)))
    assert made.status == held.status == "ok"
    mine = [o for o in screen.read("order", seller=["a_lan"]) if o["order_id"] == made.data["order_id"]]
    assert [(o["amount"], o["customer_name"], o["status"]) for o in mine] == [(product["price"], customer["name"], "confirmed")] and mine[0]["ordered_at"]
    assert stock() == before - 1
    assert three.rows("order") == []


def test_real_people_never_touch_sample_data(engine, three, sources):
    with pytest.raises(ToolRefused, match="Chưa có kết nối tới"):
        ask(three, engine, sources, "u_sale", "sales.quote_order", customer_id="KH-01", items=[{"product_id": "SP-01", "quantity": 1}])


def test_studio_trial_keeps_its_own_source(engine, three, sources):
    run = three.new_run(requester="thu:x")
    assert sources.of_run(run) is sources


def test_sample_customers_can_mostly_buy():
    """Đúng một khách mẫu vượt hạn mức nợ, các khách khác mua được."""
    from datetime import datetime

    from adapters.base import LOCAL
    from adapters.demo import CUSTOMERS, DemoAdapter

    for month in range(1, 13):
        demo = DemoAdapter(["a", "b", "c"], datetime(2027, month, 15, 10, tzinfo=LOCAL))
        free = 0
        for c in demo.read("customer"):
            owed = demo.read("receivable", customer_id=c["customer_id"])
            open_orders = sum(o["amount_to_invoice"] for o in demo.read("order", customer_id=c["customer_id"]) if o["status"] != "cancelled")
            assert owed, "không có dòng công nợ thì quy tắc nợ coi là thiếu số liệu và chặn"
            free += sum(r["amount"] for r in owed) + open_orders + 20_000_000 < owed[0]["credit_limit"]
        assert free == len(CUSTOMERS) - 1, (month, free)


def test_scheduled_run_goes_to_a_trial_account_first(engine, three):
    with engine.begin() as c:
        c.execute(sa.text("INSERT INTO registry.app_user (id, name, trial) VALUES ('0:studio', 'x', true)"))
        c.execute(sa.text("INSERT INTO registry.user_role VALUES ('0:studio', 'role_sales_rep', :o)"), {"o": SALES})
        assert people.first_holders(c, "role_sales_rep", True)[SALES] == "a_lan"
