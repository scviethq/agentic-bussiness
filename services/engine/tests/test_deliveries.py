"""Hồ sơ của người thật chờ giao hàng: hỏi lại Odoo cho tới khi đơn đã giao."""
import pytest

from adapters import SourceDown
from engine import deliveries


class Orders:
    def __init__(self, status):
        self.status, self.asked = status, []

    def read(self, entity, **where):
        self.asked.append(where["order_id"])
        if self.status is None:
            raise SourceDown("x")
        return [{"order_id": o, "status": self.status} for o in where["order_id"]]


class Told:
    def __init__(self):
        self.got = []

    async def receive_event(self, id, name, module, payload, at):
        self.got.append((id, name, module, payload))


@pytest.fixture
def waiting(world, minh_phat, patched):
    """Kho và đơn cùng ở Odoo; một người thật và một người thử đang chờ giao hàng."""
    kho = {m: {**minh_phat["module_instances"][m], "system_id": "sys_3"} for m in ("mi_kho1",)}
    doc = {**minh_phat, "module_instances": {**minh_phat["module_instances"], **kho}}
    for e in doc["module_instances"]["mi_kho1"].get("data", {}).values():
        e.pop("system_id", None)
    world.publish(doc)
    world.sql("INSERT INTO registry.app_user (id, name, trial) VALUES ('u_thu', 'x', true)")
    for who, order in (("u_sale", "41"), ("u_thu", "42")):
        run = world.new_run(requester=who)
        world.sql("INSERT INTO runtime.event_wait (id, run_id, step, visit, attempt, name, module_instance_id, match) "
                  "VALUES (gen_random_uuid(), :r, 'wait', 1, 1, 'inventory.delivered', 'mi_kho1', CAST(:m AS jsonb))", r=run, m=f'{{"order_id": "{order}"}}')


async def test_delivered_order_wakes_the_run(engine, waiting):
    told, source = Told(), Orders("done")
    await deliveries.look(engine, told, {"sys_3": source})
    assert source.asked == [["41"]]  # không hỏi Odoo về hồ sơ thử
    assert told.got == [("đọc:sys_3:41", "inventory.delivered", "mi_kho1", {"order_id": "41"})]


@pytest.mark.parametrize("status", ["confirmed", None])
async def test_not_yet_or_not_reachable(engine, waiting, status):
    told = Told()
    await deliveries.look(engine, told, {"sys_3": Orders(status)})
    await deliveries.look(engine, told, {})
    assert told.got == []


async def test_warehouse_in_another_system_is_not_guessed(engine, world):
    source = Orders("done")
    world.sql("INSERT INTO runtime.event_wait (id, run_id, step, visit, attempt, name, module_instance_id, match) "
              "VALUES (gen_random_uuid(), :r, 'wait', 1, 1, 'inventory.delivered', 'mi_kho1', '{\"order_id\": \"41\"}')", r=world.new_run())
    await deliveries.look(engine, Told(), {"sys_3": source, "sys_1": source})
    assert source.asked == []
