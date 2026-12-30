from datetime import datetime

import pytest

from core.schedule import due, timetable
from core.worktime import LOCAL

at = lambda s: datetime.fromisoformat(s).replace(tzinfo=LOCAL)
days = lambda found: [f"{d:%Y-%m-%dT%H:%M}" for d in found]


@pytest.mark.parametrize("schedule, after, until, want", [
    ({"time": "08:00"}, "2026-12-30T07:59", "2027-01-01T08:00", ["2026-12-30T08:00", "2026-12-31T08:00", "2027-01-01T08:00"]),
    ({"time": "08:00"}, "2026-12-30T08:00", "2026-12-30T23:59", []),  # đầu khoảng không tính, cuối khoảng có tính
    ({"days": ["mon", "fri"], "time": "14:00"}, "2026-12-30T00:00", "2027-01-05T00:00", ["2027-01-01T14:00", "2027-01-04T14:00"]),
    ({"month_day": 28, "time": "08:00"}, "2027-02-01T00:00", "2027-03-31T00:00", ["2027-02-28T08:00", "2027-03-28T08:00"]),
    ({"month_day": "last", "time": "17:00"}, "2027-01-15T00:00", "2027-04-30T17:00",
     ["2027-01-31T17:00", "2027-02-28T17:00", "2027-03-31T17:00", "2027-04-30T17:00"]),
    ({"month_day": "last", "time": "17:00"}, "2028-02-01T00:00", "2028-03-01T00:00", ["2028-02-29T17:00"]),  # năm nhuận
    ({"month_day": "last", "days": ["mon"], "time": "17:00"}, "2027-01-01T00:00", "2027-06-01T00:00", ["2027-05-31T17:00"]),
])
def test_due_by_day_month_and_last_day(schedule, after, until, want):
    assert days(due(schedule, {}, at(after), at(until))) == want


def test_time_from_a_parameter():
    late = {"time": "$params.late_report_time"}
    assert days(due(late, {"late_report_time": "09:00"}, at("2026-12-30T00:00"), at("2026-12-31T00:00"))) == ["2026-12-30T09:00"]


def test_other_timezone_is_the_same_moment():
    """09:00 ở Việt Nam ngày 30 là 02:00 UTC ngày 30."""
    from datetime import UTC

    after, until = (datetime(2026, 12, 30, h, tzinfo=UTC) for h in (1, 2))
    assert days(due({"time": "09:00"}, {}, after, until)) == ["2026-12-30T09:00"]


def test_timetable(minh_phat):
    params = {k: p["default"] for k, p in minh_phat["params"].items()}
    found = {p.duty_id: p for p in timetable(minh_phat, params, at("2026-12-30T07:00"))}
    assert set(found) == {"duty_debt", "duty_debt_file", "duty_track_order", "duty_plan"}
    assert found["duty_debt_file"].next_at == at("2026-12-30T07:30") and found["duty_debt_file"].waiting_for is None
    assert found["duty_debt_file"].workflow_id == "wf_remind_debt_file"
    assert (found["duty_debt"].next_at, found["duty_debt"].waiting_for) == (at("2027-01-04T08:00"), "ai")
    assert found["duty_track_order"].next_at == at("2026-12-30T08:00")


def scheduled(doc, **duty):
    doc["roles"]["role_chief_accountant"]["duties"] = {"duty_x": {"name": "X", "module_instance_ids": ["mi_kt1"], "writes": False, "performed_by": "person",
                                                                  "start": {"schedule": {"time": "08:00"}}, **duty}}
    return next(p for p in timetable(doc, {}, at("2026-12-30T07:00")) if p.duty_id == "duty_x")


def test_what_a_duty_waits_for(minh_phat):
    doc = minh_phat
    doc["roles"] = {"role_chief_accountant": doc["roles"]["role_chief_accountant"]}
    assert scheduled(doc, view_id="view_receivables").waiting_for == "person"
    assert scheduled(doc, performed_by="agent", agent_id="agent_debt_watch").waiting_for == "ai"
    assert scheduled(doc, workflow_id="wf_wholesale_order").waiting_for == "ai"  # luồng có bước agent
    assert scheduled(doc, workflow_id="wf_quick_order").waiting_for == "input"  # luồng cần người nhập lúc bắt đầu
    assert scheduled(doc, workflow_id="wf_remind_debt_file").waiting_for is None


def test_disabled_role_has_no_timetable(minh_phat):
    minh_phat["roles"]["role_chief_accountant"]["enabled"] = False
    assert "duty_debt" not in {p.duty_id for p in timetable(minh_phat, {"late_report_time": "08:00"}, at("2026-12-30T07:00"))}
