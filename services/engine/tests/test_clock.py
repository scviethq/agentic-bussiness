"""Luồng bắt đầu theo lịch. Giờ đưa thẳng vào `tick`, không chờ đồng hồ thật."""
import asyncio
from datetime import datetime, timedelta

import pytest

from core.worktime import LOCAL
from engine import config
from engine.clock import Clock, state
from engine.config import Change

at = lambda s: datetime.fromisoformat(s).replace(tzinfo=LOCAL)
WED = "2026-12-30T"
DUTY = ["roles", "role_chief_accountant", "duties", "duty_debt_file", "start", "schedule"]

ANY_TIME = {"label": "Giờ gửi báo cáo", "type": "time", "default": "08:00", "apply": "immediately"}


class Desk:
    """Chỉ ghi lại hồ sơ nào được gọi chạy; CSDL thì thật."""

    def __init__(self):
        self.launched = []

    async def launch(self, run_id):
        self.launched.append(run_id)


@pytest.fixture
def desk():
    return Desk()


@pytest.fixture
def old_release(world):
    """Bản phát hành đã ở đây từ lâu, trước các ngày giờ trong test."""
    received(world, 1, "2026-12-01T00:00")


def received(world, seq, when):
    world.sql("UPDATE design.release SET received_at = :t WHERE seq = :s", s=seq, t=at(when))


@pytest.fixture
def clock(engine, desk, old_release):
    return Clock(engine, desk)


def slots(world, duty="duty_debt_file"):
    return world.sql("SELECT * FROM runtime.schedule_slot WHERE duty_id = :d ORDER BY planned_at, org_unit_id", d=duty)


async def ticks(clock, *moments):
    for m in moments:
        await clock.tick(at(m))


async def test_starts_when_due(clock, world, desk):
    await ticks(clock, WED + "07:29", WED + "07:29:30")
    assert slots(world) == []
    await ticks(clock, WED + "07:30:10", WED + "07:30:40", WED + "07:31:10")
    [slot] = slots(world)
    assert (slot["org_unit_id"], slot["planned_at"], slot["skipped_reason"]) == ("ou_trade", at(WED + "07:30"), None)
    [run] = world.sql("SELECT * FROM runtime.workflow_run")
    assert (run["workflow_id"], run["requester"], run["org_unit_id"], run["input"]) == ("wf_remind_debt_file", "u_accountant", "ou_trade", {})
    assert desk.launched == [str(run["id"])] == [str(slot["run_id"])]


async def test_a_new_day_runs_again(clock, world):
    await ticks(clock, WED + "07:00", WED + "07:30", "2026-12-31T07:30", "2027-01-03T07:30")  # Chủ nhật 3/1 không làm
    assert [f"{s['day']:%d/%m}" for s in slots(world) if s["run_id"]] == ["30/12", "31/12"]


async def test_first_tick_ever_looks_only_forward(clock, world):
    """Vừa nâng cấp lên phiên bản có lịch: không kể các lần trước đó là lỡ."""
    await ticks(clock, WED + "07:40", WED + "07:41")
    assert slots(world) == []


async def test_runs_once_with_two_workers(engine, world, old_release):
    desks = [Desk(), Desk()]
    clocks = [Clock(engine, d) for d in desks]
    await clocks[0].tick(at(WED + "07:29"))
    await asyncio.gather(*(c.tick(at(WED + "07:30:10")) for c in clocks * 3))
    assert len(world.sql("SELECT id FROM runtime.workflow_run")) == 1 == sum(len(d.launched) for d in desks)


async def test_catches_up_within_an_hour(clock, world):
    await ticks(clock, WED + "07:00", WED + "08:29")
    [slot] = slots(world)
    assert slot["run_id"] and slot["skipped_reason"] is None


async def test_too_late_to_catch_up(clock, world, desk):
    await ticks(clock, WED + "07:00", WED + "08:31")
    [slot] = slots(world)
    assert slot["run_id"] is None and "tắt lúc tới giờ" in slot["skipped_reason"] and desk.launched == []


async def test_down_for_days(clock, world):
    """Tắt từ thứ Tư tới thứ Bảy 07:45: hai ngày lỡ được ghi lại, hôm nay chạy bù."""
    await ticks(clock, WED + "08:00", "2027-01-02T07:45")
    assert [(f"{s['day']:%d/%m}", bool(s["run_id"])) for s in slots(world)] == [("31/12", False), ("01/01", False), ("02/01", True)]


@pytest.fixture
def by_parameter(world, minh_phat, patched, old_release):
    """Giờ nhắc nạp file lấy từ con số doanh nghiệp tự đặt."""
    world.publish(patched(minh_phat, [[DUTY, {"time": "$params.late_report_time"}], [["params", "late_report_time"], ANY_TIME]]))
    received(world, 2, "2026-12-02T00:00")

    def move(to, when):
        """Đặt giờ mới, có hiệu lực từ `when`."""
        no = config.propose(world.engine, [Change("late_report_time", None, to)], by="lan@example.vn", others=True, reason="Đổi giờ",
                            base=config.state(world.engine).base)
        world.sql("ALTER TABLE config.version DISABLE TRIGGER version_kept")
        world.sql("UPDATE config.version SET effective_at = :t WHERE no = :n", n=no, t=at(when))
        world.sql("ALTER TABLE config.version ENABLE TRIGGER version_kept")

    return move


async def test_moving_the_time_does_not_run_twice(clock, world, by_parameter):
    await ticks(clock, WED + "07:59", WED + "08:00")
    by_parameter("09:00", WED + "08:30")
    await ticks(clock, WED + "08:59", WED + "09:00")
    assert len(slots(world)) == 1
    await ticks(clock, "2026-12-31T08:30", "2026-12-31T09:00")
    assert [s["planned_at"] for s in slots(world)] == [at(WED + "08:00"), at("2026-12-31T09:00")]


async def test_moving_to_a_time_already_past_still_runs_that_day(clock, world, by_parameter):
    """Lịch 8:00, lúc 7:20 đổi thành 7:00: hôm nay chưa chạy nên chạy luôn, đúng một lần."""
    await ticks(clock, WED + "06:50")
    by_parameter("07:00", WED + "07:20")
    await ticks(clock, WED + "07:20:30", WED + "07:21", WED + "08:00", WED + "09:30", "2026-12-31T07:00")
    assert [(s["planned_at"], bool(s["run_id"])) for s in slots(world)] == [(at(WED + "07:00"), True), (at("2026-12-31T07:00"), True)]


async def test_moving_to_a_time_long_past_is_written_down(clock, world, by_parameter):
    """Quá 1 giờ thì không chạy, nhưng phải thấy lý do. Dời tiếp sang giờ chưa tới thì hôm nay vẫn chạy."""
    by_parameter("15:00", "2026-12-29T00:00")
    await ticks(clock, WED + "06:50")
    by_parameter("07:00", WED + "10:00")
    await ticks(clock, WED + "10:00:30")
    [slot] = slots(world)
    assert slot["run_id"] is None and "đổi" in slot["skipped_reason"]
    by_parameter("16:00", WED + "10:10")
    await ticks(clock, WED + "10:10:30", WED + "16:00")
    [slot] = slots(world)
    assert (slot["planned_at"], slot["skipped_reason"]) == (at(WED + "16:00"), None) and slot["run_id"]


async def test_moving_after_the_day_already_ran_does_nothing(clock, world, by_parameter):
    await ticks(clock, WED + "07:59", WED + "08:00")
    by_parameter("07:50", WED + "08:20")
    await ticks(clock, WED + "08:20:30", WED + "09:00")
    assert [s["planned_at"] for s in slots(world)] == [at(WED + "08:00")] and len(world.sql("SELECT 1 FROM runtime.workflow_run")) == 1


async def test_a_change_between_the_time_and_the_tick_does_not_lose_it(clock, world, minh_phat, patched, by_parameter):
    """8:00 đã tới, 8:00:10 có người đặt lại giờ, 8:00:30 mới quét."""
    await ticks(clock, WED + "07:59:50")
    by_parameter("08:00", WED + "08:00:10")
    await ticks(clock, WED + "08:00:30")
    assert [bool(s["run_id"]) for s in slots(world)] == [True]


async def test_new_release_that_moves_the_time_still_runs_that_day(clock, world, minh_phat, patched):
    await ticks(clock, WED + "07:00")
    world.publish(patched(minh_phat, [[[*DUTY, "time"], "07:05"]]))
    received(world, 2, WED + "07:20")
    await ticks(clock, WED + "07:20:30", WED + "07:30")
    assert [(s["planned_at"], bool(s["run_id"])) for s in slots(world)] == [(at(WED + "07:05"), True)]


async def test_new_release_does_not_run_past_slots(clock, world, minh_phat, patched):
    """Phát hành lúc 9:00 với lịch 8:50: từ mai. Bộ máy đang tắt nên lần quét đầu sau đó là 9:10."""
    await ticks(clock, WED + "08:00")
    world.publish(patched(minh_phat, [[[*DUTY, "time"], "08:50"]]))
    received(world, 2, WED + "09:00")
    await ticks(clock, WED + "09:10", "2026-12-31T08:50")
    assert [s["planned_at"] for s in slots(world)] == [at("2026-12-31T08:50")]


async def test_release_right_after_the_slot_does_not_lose_it(clock, world, minh_phat):
    """Bản mới giữ nguyên lịch này, tới đúng lúc giữa giờ hẹn và lần quét."""
    await ticks(clock, WED + "07:29:50")
    world.publish(minh_phat)
    received(world, 2, WED + "07:30:05")
    await ticks(clock, WED + "07:30:20")
    assert len(slots(world)) == 1


async def test_nobody_holds_the_role(clock, world, desk):
    world.sql("DELETE FROM registry.user_role WHERE user_id = 'u_accountant'")
    await ticks(clock, WED + "07:29", WED + "07:30")
    [slot] = slots(world)
    assert slot["run_id"] is None and "Kế toán trưởng" in slot["skipped_reason"] and desk.launched == []


async def test_one_run_for_each_unit(clock, world):
    """Hai người cùng đơn vị thì một hồ sơ, đứng tên người có mã nhỏ nhất; đơn vị khác thì hồ sơ khác."""
    world.sql("INSERT INTO registry.app_user (id, name) VALUES ('u_a', 'An'), ('u_z', 'Yên')")
    world.sql("INSERT INTO registry.user_role VALUES ('u_a', 'role_chief_accountant', 'ou_trade'), ('u_z', 'role_chief_accountant', 'ou_mfg')")
    await ticks(clock, WED + "07:29", WED + "07:30")
    assert {(r["org_unit_id"], r["requester"]) for r in world.sql("SELECT * FROM runtime.workflow_run")} == {("ou_trade", "u_a"), ("ou_mfg", "u_z")}


async def test_agent_duty_waits_for_ai(clock, world):
    await ticks(clock, WED + "07:59", WED + "08:00")
    assert slots(world, "duty_track_order") == []


async def test_flow_that_needs_input_is_not_started(clock, world, minh_phat, patched):
    world.publish(patched(minh_phat, [[[*DUTY[:4], "workflow_id"], "wf_quick_order"]]))
    received(world, 2, "2026-12-02T00:00")
    await ticks(clock, WED + "07:29", WED + "07:30")
    assert slots(world) == [] and world.sql("SELECT 1 FROM runtime.workflow_run") == []


async def test_trial_people_only_while_there_is_no_one_real(clock, world):
    world.sql("INSERT INTO registry.app_user (id, name, trial) VALUES ('thu:a', 'Người thử', true)")
    world.sql("INSERT INTO registry.user_role VALUES ('thu:a', 'role_chief_accountant', 'ou_mfg')")
    await ticks(clock, WED + "07:29", WED + "07:30")
    assert [r["requester"] for r in world.sql("SELECT requester FROM runtime.workflow_run")] == ["u_accountant"]
    world.sql("UPDATE registry.app_user SET active = false WHERE NOT trial")
    await ticks(clock, "2026-12-31T07:30")
    assert "thu:a" not in [r["requester"] for r in world.sql("SELECT requester FROM runtime.workflow_run")]  # người thật nghỉ việc vẫn là đã có người thật
    world.sql("UPDATE registry.app_user SET active = true, trial = true")
    await ticks(clock, "2027-01-01T07:30")
    assert "thu:a" in [r["requester"] for r in world.sql("SELECT requester FROM runtime.workflow_run")]


async def test_before_the_first_release(engine, desk):
    clock = Clock(engine, desk)
    await clock.tick(at(WED + "07:29"))
    await clock.tick(at(WED + "07:30"))
    assert desk.launched == []


async def test_one_broken_duty_does_not_stop_the_others(clock, world, minh_phat, patched, monkeypatch):
    """Lỗi ở một việc thì ghi lại và làm tiếp việc khác."""
    twin = minh_phat["roles"]["role_chief_accountant"]["duties"]["duty_debt_file"]
    world.publish(patched(minh_phat, [[[*DUTY[:3], "duty_a"], {**twin, "name": "Hỏng"}]]))
    received(world, 2, "2026-12-02T00:00")
    real = clock._open

    def broken(c, release, plan, *rest):
        if plan.duty_id == "duty_a":
            raise RuntimeError("hỏng")
        return real(c, release, plan, *rest)

    monkeypatch.setattr(clock, "_open", broken)
    await ticks(clock, WED + "07:29", WED + "07:30")
    assert len(slots(world)) == 1 and "Lỗi" in slots(world, "duty_a")[0]["skipped_reason"]


async def test_what_studio_shows(clock, world):
    await ticks(clock, WED + "07:29", WED + "07:30")
    seen = state(world.engine, at(WED + "10:00"))
    file = next(p for p in seen.duties if p.duty_id == "duty_debt_file")
    assert (file.name, file.role, file.next_at) == ("Nhắc nạp file công nợ", "Kế toán trưởng", at("2026-12-31T07:30"))
    [past] = seen.past
    assert (past.name, past.unit, past.planned_at, past.status, past.skipped_reason) == (
        "Nhắc nạp file công nợ", "Công ty Thương mại", at(WED + "07:30"), "starting", None)


async def test_studio_is_told_when_a_unit_has_its_own_time(world, by_parameter, clock, minh_phat, patched):
    find = lambda: next(p for p in state(world.engine, datetime.now(LOCAL)).duties if p.duty_id == "duty_debt_file")
    assert find().units_differ is False
    world.publish(patched(minh_phat, [[DUTY, {"time": "$params.late_report_time"}], [["params", "late_report_time"], {**ANY_TIME, "per_org_unit": True}]]))
    config.propose(world.engine, [Change("late_report_time", "ou_mfg", "09:00")], by="lan@example.vn", others=True, reason="x", base=config.state(world.engine).base)
    assert find().units_differ is True


async def test_runs_to_the_end(office, world, old_release):
    clock = Clock(world.engine, office.desk)
    await ticks(clock, WED + "07:29", WED + "07:30")
    run_id = str(slots(world)[0]["run_id"])
    await office.status(run_id, "done")
    assert [n["to_user"] for n in world.sql("SELECT to_user FROM runtime.notice")] == ["u_accountant"]
    assert "theo lịch" in (await office.desk.explain(run_id))[0].text
