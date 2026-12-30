"""Quy tắc nợ xét theo công nợ trong file Excel đã nạp."""
import json
import uuid

import pytest

from engine.sources import drop_abandoned

FILE_FEED = {"mode": "synced", "every": "1d", "master": True, "system_id": "sys_5"}


@pytest.fixture
def from_file(minh_phat, patched):
    """Minh Phát lấy công nợ từ Excel, mỗi ngày nạp một lần, dùng được trong 2 ngày."""
    facts = ["rules", "rule_credit_limit", "facts"]
    return patched(minh_phat, [[["module_instances", "mi_kt1", "data", "receivable"], FILE_FEED],
                               [[*facts, "debt", "max_age"], "2d"], [[*facts, "credit_limit", "max_age"], "2d"]])


@pytest.fixture
def load(world):
    """Đặt thẳng một lần nạp vào CSDL, như trang nạp file vừa nhận."""

    def go(*rows, age="0 hours"):
        world.sql("UPDATE mirror.load SET status = 'old'")
        i = str(uuid.uuid4())
        world.sql(f"INSERT INTO mirror.load (id, system_id, entity, status, rows, totals, mapping, loaded_by, loaded_at) "
                  f"VALUES (:i, 'sys_5', 'receivable', 'current', :n, '{{}}', '{{}}', 'x', now() - interval '{age}')", i=i, n=len(rows))
        for customer, amount, limit in rows:
            world.sql("INSERT INTO mirror.row VALUES (:i, CAST(:d AS jsonb))", i=i,
                      d=json.dumps({"customer_id": customer, "amount": amount, "credit_limit": limit}))

    return go


@pytest.fixture
async def shop(temporal, engine, database_url, world, publish, from_file, new_office):
    from engine.desk import Desk
    from engine.sources import Sources
    from engine.worker import make_worker

    publish(from_file)
    world.sql("UPDATE registry.app_user SET trial = true")  # người thật không đọc nguồn giả
    world.sources = sources = Sources(engine, database_url)
    for name, rows in {"sys_1": ("product", "stock"), "sys_3": ("customer",)}.items():
        assert all(sources[name].read(e) for e in rows)
    async with make_worker(temporal.client, engine, sources):
        yield new_office(temporal, Desk(engine, temporal.client), world)
    sources.close()


async def twenty_million(shop):
    return await shop.order(discount=0, customer="KH-1", items=[{"product_id": "SP-1", "quantity": 2}])


async def blocked(shop, run_id):
    """Đơn dừng lại, và lời kể nói vì sao."""
    await shop.status(run_id, "stopped")
    return "\n".join(x.text for x in await shop.desk.explain(run_id))


async def test_debt_rule_reads_the_file(shop, load):
    load(("KH-1", 90_000_000, 100_000_000))
    run_id = await twenty_million(shop)
    ask = (await shop.until(lambda: shop.world.sql("SELECT facts FROM runtime.approval WHERE run_id = :r AND rule_id = 'rule_credit_limit'", r=run_id)))[0]
    assert (ask["facts"]["debt"], ask["facts"]["credit_limit"]) == (90_000_000, 100_000_000)


async def test_new_file_replaces_the_old_one(shop, load):
    load(("KH-1", 90_000_000, 100_000_000))
    load(("KH-1", 10_000_000, 100_000_000))
    await shop.waiting_delivery(await twenty_million(shop))


async def test_debts_of_one_customer_add_up(shop, load):
    """File chi tiết theo hóa đơn: hai dòng của cùng một khách."""
    load(("KH-1", 50_000_000, 100_000_000), ("KH-1", 40_000_000, 100_000_000))
    run_id = await twenty_million(shop)
    await shop.until(lambda: shop.world.sql("SELECT 1 FROM runtime.approval WHERE run_id = :r", r=run_id))


async def test_stale_file_blocks(shop, load):
    load(("KH-1", 0, 100_000_000), age="49 hours")
    said = await blocked(shop, await twenty_million(shop))
    assert "File Công nợ phải thu nạp lúc" in said and "2d" in said and "nạp file mới" in said


async def test_customer_missing_from_the_file_blocks(shop, load):
    load(("KH-2", 0, 100_000_000))
    assert "không có dòng nào cho trường hợp này" in await blocked(shop, await twenty_million(shop))


async def test_nothing_loaded_yet_blocks(shop):
    assert "Chưa nạp file Công nợ phải thu lần nào" in await blocked(shop, await twenty_million(shop))


async def test_trial_with_a_customer_from_the_file(temporal, engine, database_url, publish, from_file):
    from engine import trial
    from engine.desk import Desk
    from engine.sources import Sources
    from engine.worker import make_worker
    import sqlalchemy as sa

    publish(from_file)
    sources = Sources(engine, database_url)
    sources.prepare()
    with engine.begin() as c:
        i = uuid.uuid4()
        c.execute(sa.text("INSERT INTO mirror.load (id, system_id, entity, status, rows, totals, mapping, loaded_by, loaded_at) "
                          "VALUES (:i, 'sys_5', 'receivable', 'current', 1, '{}', '{}', 'x', now())"), {"i": i})
        c.execute(sa.text("INSERT INTO mirror.row VALUES (:i, CAST(:d AS jsonb))"),
                  {"i": i, "d": json.dumps({"customer_id": "DL-9", "amount": 90_000_000, "credit_limit": 100_000_000})})
    async with make_worker(temporal.client, engine, sources):
        run = lambda **kw: trial.run(engine, Desk(engine, temporal.client), sources, "wf_quick_order", {"discount": 0}, 25, **kw)
        over, unknown = await run(customer_id="DL-9"), await run()
    text = lambda r: "\n".join(x.text for x in r.lines)
    assert over.status == "done" and "Giám đốc công ty" in text(over), text(over)
    assert unknown.status == "stopped" and "không có dòng nào" in text(unknown)
    sources.close()


def test_a_spreadsheet_is_never_written(world, publish, minh_phat, patched, database_url, engine):
    from engine.gateway import Call, Caller, Gateway
    from engine.sources import Sources
    from modules import ToolRefused

    publish(patched(minh_phat, [[["module_instances", "mi_ban1", "data", "order", "system_id"], "sys_5"]]))
    sources = Sources(engine, database_url)
    run = world.new_run()
    with pytest.raises(ToolRefused, match="chỉ đọc"):
        Gateway(engine, sources).call(Call("sales.create_order", "mi_ban1", {"customer_id": "KH-1", "items": [{"product_id": "SP-1", "quantity": 1}], "discount": 0},
                                           f"{run}:order:1", Caller("u_sale", "ou_trade_sales", run, "order", 1)))
    sources.close()


def test_files_read_but_never_accepted_are_dropped_after_an_hour(world):
    """Người nạp bỏ dở thì dữ liệu khách không nằm lại trong database và bản sao lưu."""
    for age, status in ((61, "checked"), (59, "checked"), (999, "current")):
        world.sql("INSERT INTO mirror.load (id, system_id, entity, status, rows, totals, mapping, loaded_by, checked_at) "
                  "VALUES (gen_random_uuid(), 'sys_5', 'receivable', :s, 0, '{}', '{}', 'lan@example.vn', now() - make_interval(mins => :a))", s=status, a=age)
    drop_abandoned(world.engine)
    assert sorted(r["status"] for r in world.sql("SELECT status FROM mirror.load")) == ["checked", "current"]
