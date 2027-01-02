"""Xếp lịch sản xuất từ lúc bấm nút tới lúc lịch mới nằm ở phần mềm nguồn."""
from datetime import date, datetime, time, timedelta

import pytest
import sqlalchemy as sa
from adapters.fake import FakeAdapter

from engine import views, work
from engine.desk import NotAllowed
from modules.base import LOCAL

START = "wf_plan_schedule", "u_plan", "ou_mfg", {}


def at(days, hour=8):
    return datetime.combine(date.today() + timedelta(days=days), time(hour), LOCAL).isoformat()


def job(n, days, due, **more):
    """Lệnh 8 tiếng, bắt đầu sau `days` ngày, hạn sau `due` ngày."""
    return {"id": f"L{n}", "job_code": f"LSX-{n}", "machine_name": "Máy dập 1", "planned_start": at(days), "planned_end": at(days, 16), "status": "waiting",
            "due_date": (date.today() + timedelta(days=due)).isoformat()} | more


@pytest.fixture
def plant(world, engine, database_url):
    """Xưởng có một máy chạy cả ngày, lệnh L1 kịp hạn và lệnh L2 trễ hai ngày."""
    with engine.begin() as c:
        c.execute(sa.text("INSERT INTO registry.app_user (id, name) VALUES ('u_plan', 'Kiên')"))
        c.execute(sa.text("INSERT INTO registry.user_role VALUES ('u_plan', 'role_planner', 'ou_mfg')"))
    world.sources["sys_2"] = source = FakeAdapter(database_url, "sys_2")
    source.seed("machine", [{"name": "Máy dập 1", "shift_start": "00:00", "hours_per_day": 24}])
    source.seed("work_order", [job(1, 4, 20), job(2, 6, 4)])
    return source


def orders(plant):
    return {r["id"]: r for r in plant.read("work_order")}


def told(world, run_id):
    return [r["text"] for r in world.sql("SELECT text FROM runtime.notice WHERE run_id = :r AND to_user = 'u_plan'", r=run_id)]


async def test_propose_review_apply(plant, office, world, engine):
    run_id = await office.desk.start(*START, "r1")
    task = await office.task(run_id)
    [t] = work.run_page(engine, world.sources, "u_plan", run_id)["tasks"]
    assert t["fields"] == [] and t["notes"][0].startswith("Dời 1 lệnh. Lệnh xong sau hạn: 0") and [b["key"] for b in t["blocks"]] == ["changes", "after", "before"]
    first = t["blocks"][0]["rows"][0]
    assert (first["id"], first["moved"], first["late_days"], first["old_late_days"]) == ("L2", True, 0, 2) and orders(plant)["L2"]["planned_start"] == at(6)
    assert "manufacturing." not in str(t)

    await office.desk.complete_task(str(task["id"]), "u_plan", {})
    with pytest.raises(NotAllowed):  # bấm hai lần
        await office.desk.complete_task(str(task["id"]), "u_plan", {})
    await office.status(run_id, "done")
    now = orders(plant)
    assert now["L2"]["planned_start"] == first["planned_start"] and now["L1"]["planned_start"] == at(4)
    assert told(world, run_id) == ["Đã ghi lịch mới cho 1 lệnh sản xuất."]
    assert world.sql("SELECT acting_user FROM runtime.tool_call WHERE run_id = :r", r=run_id) == [{"acting_user": "u_plan"}]


async def test_a_job_changed_meanwhile_is_left_alone(plant, office, world, engine):
    plant.seed("work_order", [job(3, 7, 4)])
    run_id = await office.desk.start(*START, "r1")
    task = await office.task(run_id)
    plant.write("work_order", "update", {"id": "L2", "planned_start": at(9), "planned_end": at(9, 16)}, key="x", by=None)
    await office.desk.complete_task(str(task["id"]), "u_plan", {})
    await office.status(run_id, "done")
    now = orders(plant)
    assert now["L2"]["planned_start"] == at(9) and now["L3"]["planned_start"] != at(7)
    assert "không dời được" in told(world, run_id)[0]
    assert any("LSX-2 vừa được đổi" in x["text"] for x in work.run_page(engine, world.sources, "u_plan", run_id)["lines"])


async def test_source_stops_halfway_then_comes_back(plant, office, world):
    plant.seed("work_order", [job(3, 7, 4)])
    run_id = await office.desk.start(*START, "r1")
    task = await office.task(run_id)
    plant.fail("work_order", "update", "after", "unknown")
    plant.fail("work_order", "update", "before", "down", times=2)
    await office.desk.complete_task(str(task["id"]), "u_plan", {})
    await office.status(run_id, "done")
    now = orders(plant)
    assert now["L2"]["planned_start"] != at(6) and now["L3"]["planned_start"] != at(7) and told(world, run_id) == ["Đã ghi lịch mới cho 2 lệnh sản xuất."]


async def test_nothing_to_move_asks_nobody(plant, office, world):
    plant.write("work_order", "update", {"id": "L2", "due_date": at(30)[:10]}, key="x", by=None)
    run_id = await office.desk.start(*START, "r1")
    await office.status(run_id, "done")
    assert "lịch giữ nguyên" in told(world, run_id)[0] and not world.sql("SELECT 1 FROM runtime.task WHERE run_id = :r", r=run_id)


def test_load_knows_the_machines(plant, world, engine, minh_phat, patched):
    look = lambda: views.read_block(engine, world.sources, views.Viewer("u_plan", False), "view_schedule", "load", {"week": [at(0)[:10], at(6)[:10]]})
    got = look()
    assert {r["capacity_hours"] for r in got.rows} == {0, 24} and got.notes == []
    world.publish(patched(minh_phat, [(("module_instances", "mi_sx1", "data", "machine"), None)]))
    got = look()
    assert {r["capacity_hours"] for r in got.rows} == {None} and got.notes == []  # không khai danh sách máy là chuyện bình thường


async def test_says_where_the_planner_is_missing(plant, office, world):
    """Giao vai trò ở tập đoàn mà luồng tìm người ở công ty: câu báo phải chỉ ra chỗ sửa."""
    world.sql("UPDATE registry.user_role SET org_unit_id = 'ou_group' WHERE user_id = 'u_plan'")
    for unit, why in (("ou_group", "không nằm trong công ty nào"), ("ou_mfg", "Chưa có ai giữ vai trò Kế hoạch sản xuất ở Công ty Sản xuất")):
        run_id = await office.desk.start(START[0], "u_plan", unit, {}, f"r-{unit}")
        await office.status(run_id, "exception")
        assert why in world.sql("SELECT reason FROM runtime.workflow_run WHERE id = :r", r=run_id)[0]["reason"]


def test_proposal_as_a_plain_screen_for_sources_that_cannot_be_written(plant, world, engine, minh_phat, patched):
    """Lệnh nằm trong Excel thì không có luồng ghi; thêm màn hình này vào menu là xem được đề xuất."""
    world.publish(patched(minh_phat, [(("roles", "role_planner", "menu", "view_schedule_proposal"), {"order": 9})]))
    got = views.read_block(engine, world.sources, views.Viewer("u_plan", False), "view_schedule_proposal", "changes", {})
    assert [r["id"] for r in got.rows if r["moved"]] == ["L2"] and got.notes[0].startswith("Dời 1 lệnh")
    assert orders(plant)["L2"]["planned_start"] == at(6)
