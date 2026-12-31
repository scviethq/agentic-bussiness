"""Chạy thử một đơn từ Studio: người giả, hàng giả, bấm hộ."""
import copy
import json
from pathlib import Path

import pytest
import sqlalchemy as sa

from engine import trial
from engine.desk import Desk, NotAllowed

EXAMPLES = Path(__file__).resolve().parents[3] / "schemas" / "blueprint" / "v1" / "examples"
ORDER = "wf_quick_order"


class Live:
    def __init__(self, engine, client, sources):
        self.engine, self.sources, self.desk = engine, sources, Desk(engine, client)

    async def trial(self, workflow_id=ORDER, limit=25, **values):
        return await trial.run(self.engine, self.desk, self.sources, workflow_id, values, limit)

    def sql(self, text):
        with self.engine.connect() as c:
            return c.execute(sa.text(text)).all()


@pytest.fixture
async def live(temporal, engine, database_url):
    from adapters.fake import FakeSources
    from engine.worker import make_worker

    sources = FakeSources(database_url)
    sources.prepare()
    async with make_worker(temporal.client, engine, sources):
        yield Live(engine, temporal.client, sources)
    sources.close()


def said(result):
    return "\n".join(x.text for x in result.lines)


@pytest.mark.parametrize("discount, who", [(3, None), (8, "Trưởng phòng"), (16, "Giám đốc công ty")])
async def test_trial_of_minh_phat(live, publish, minh_phat, discount, who):
    publish(minh_phat)
    r = await live.trial(discount=discount)
    assert r.status == "done", said(r)
    assert ("duyệt: Đồng ý, chạy thử" in said(r)) == (who is not None)
    if who:
        assert f"cần {who} duyệt" in said(r) and f"Người thử: {who} duyệt" in said(r)
    assert "Người thử: Nhân viên kinh doanh bắt đầu “Đơn nhân viên nhập tay”, theo bản phát hành số 1" in said(r)


async def test_trial_uses_the_newest_release(live, publish, minh_phat):
    publish(minh_phat)
    first = await live.trial(discount=6)
    newer = copy.deepcopy(minh_phat)
    newer["params"]["self_approve_max"]["default"] = 7
    publish(newer)
    second = await live.trial(discount=6)
    assert "cần Trưởng phòng duyệt" in said(first) and "bản phát hành số 2: đi tiếp, không cần duyệt" in said(second)
    assert (first.status, second.status) == ("done", "done")


@pytest.mark.parametrize("amount, asks", [(500_000, False), (5_000_000, True)])
async def test_trial_works_for_the_small_shop(live, publish, amount, asks):
    publish(json.loads((EXAMPLES / "cua-hang-nho.json").read_text(encoding="utf-8")))
    r = await live.trial("wf_spend", amount=amount)
    assert r.status == "done", said(r)
    assert "Người thử: Thu ngân bắt đầu" in said(r) and ("Người thử: Chủ cửa hàng duyệt" in said(r)) == asks
    assert f"Đã chi {amount:,} cho".replace(",", ".") in said(r)


async def test_second_trial_adds_no_people_and_no_goods(live, publish, minh_phat):
    publish(minh_phat)
    count = "SELECT (SELECT count(*) FROM registry.app_user), (SELECT count(*) FROM fake_source.record WHERE key IS NULL)"
    await live.trial(discount=3)
    before = live.sql(count)
    assert (await live.trial(discount=3)).status == "done" and live.sql(count) == before
    assert live.sql("SELECT DISTINCT trial FROM registry.app_user") == [(True,)]


async def test_same_command_twice_is_one_run(live, publish, minh_phat):
    publish(minh_phat)
    for _ in range(2):
        await trial.run(live.engine, live.desk, live.sources, ORDER, {"discount": 3}, request_id="lenh-1")
    assert live.sql("SELECT count(*) FROM runtime.workflow_run") == [(1,)]


def test_fifty_trials_do_not_run_out_of_stock():
    used = {x["product_id"]: x["quantity"] for x in trial.ITEMS}
    price = {p["product_id"]: p["price"] for p in trial.SAMPLES["product"]}
    for s in trial.SAMPLES["stock"]:
        assert s["on_hand"] >= 50 * used.get(s["product_id"], 0)
    assert trial.SAMPLES["receivable"][0]["credit_limit"] >= 50 * sum(price[p] * n for p, n in used.items())


async def test_trial_is_off_once_real_people_exist(live, publish, minh_phat):
    publish(minh_phat)
    with live.engine.begin() as c:
        c.execute(sa.text("INSERT INTO registry.app_user (id, name) VALUES ('u1', 'Lan')"))
    assert (await live.trial(discount=3)).status == "done"  # quản trị vừa được mời, chưa giữ vai trò nào
    with live.engine.begin() as c:
        c.execute(sa.text("INSERT INTO registry.user_role VALUES ('u1', 'role_sales_rep', 'ou_trade_sales')"))
    with pytest.raises(NotAllowed, match="đã có người dùng thật"):
        await live.trial(discount=3)
    assert live.sql("SELECT count(*) FROM runtime.workflow_run") == [(1,)]


async def test_trial_that_is_stuck_is_cancelled(live, publish, minh_phat):
    del minh_phat["module_instances"]["mi_kho1"]["data"]["product"]
    publish(minh_phat)
    r = await live.trial(discount=3)
    assert r.status == "cancelled" and "Bản thiết kế chưa khai “Mặt hàng” lấy ở phần mềm nào" in said(r)
    assert live.sql("SELECT status FROM runtime.workflow_run") == [("cancelled",)]


async def test_trial_that_takes_too_long_is_cancelled(live, publish, minh_phat):
    publish(minh_phat)
    r = await live.trial(discount=3, limit=0)
    assert r.status == "cancelled" and "Chưa xong sau 0 giây" in said(r)
    assert live.sql("SELECT status FROM runtime.workflow_run") == [("cancelled",)]


@pytest.mark.parametrize("workflow_id, values, why", [
    (ORDER, {}, "Chưa nhập Chiết khấu"), (ORDER, {"discount": 101}, "từ 0 đến 100"), (ORDER, {"discount": 3, "la": 1}, "Không có ô la"),
    ("wf_wholesale_order", {}, "không chạy thử được"), ("wf_nope", {}, "không chạy thử được")])
async def test_wrong_request(live, publish, minh_phat, workflow_id, values, why):
    publish(minh_phat)
    with pytest.raises(NotAllowed, match=why):
        await live.trial(workflow_id, **values)
    assert live.sql("SELECT 1 FROM runtime.workflow_run") == []


async def test_nobody_may_start(live, publish, minh_phat):
    for role in minh_phat["roles"].values():
        role.pop("menu", None)
    publish(minh_phat)
    with pytest.raises(NotAllowed, match="Chưa vai trò nào"):
        await live.trial(discount=3)


async def test_only_a_trial_run_can_be_abandoned(live, publish, minh_phat, world):
    run_id = world.new_run()
    with pytest.raises(NotAllowed, match="chạy thử"):
        await live.desk.abandon(run_id, "thử")


async def test_story_names_the_version_the_studio_shows(live, publish, minh_phat):
    """Dùng lại bản 1 là lần gửi thứ ba, nhưng trên Studio nó vẫn là bản 1."""
    for _ in range(3):
        publish(minh_phat)
    with live.engine.begin() as c:
        c.execute(sa.text("UPDATE design.release SET version = 1 WHERE seq = 3"))
    r = await live.trial(discount=8)
    assert "bản phát hành số 1: cần Trưởng phòng duyệt" in said(r) and "số 3" not in said(r)
