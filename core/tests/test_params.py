"""Con số doanh nghiệp tự đặt, chồng lên mặc định của bản phát hành."""

from datetime import datetime, timedelta

import pytest

from core.params import Setting, effective, problems
from core.worktime import LOCAL

FEB = lambda day, hour=0: datetime(2027, 2, day, hour, tzinfo=LOCAL)


def values(doc, settings, at, *, started=None, unit="ou_trade_sales"):
    return effective(doc, settings, started_at=started or at, now=at, org_unit_id=unit)


def put(param, value, at, version=1, unit=None):
    return Setting(param, unit, value, at, version)


def test_default_when_nothing_is_set(minh_phat):
    got = values(minh_phat, [], FEB(1))
    assert (got.params["self_approve_max"], got.versions, got.fallen_back) == (5, {}, [])


def test_the_business_number_beats_a_new_default(minh_phat, patch):
    newer = patch(minh_phat, [[["params", "self_approve_max", "default"], 7]])
    got = values(newer, [put("self_approve_max", 6, FEB(1), 3)], FEB(2))
    assert (got.params["self_approve_max"], got.versions) == (6, {"self_approve_max": 3})


def test_open_run_keeps_the_number_it_started_with(minh_phat):
    set_later = [put("self_approve_max", 7, FEB(5))]
    assert values(minh_phat, set_later, FEB(6), started=FEB(4)).params["self_approve_max"] == 5
    assert values(minh_phat, set_later, FEB(6), started=FEB(5)).params["self_approve_max"] == 7


def test_immediate_number_reaches_open_runs(minh_phat):
    assert values(minh_phat, [put("late_report_time", "07:00", FEB(5))], FEB(6), started=FEB(4)).params["late_report_time"] == "07:00"


def test_holiday_level_ends_without_undoing_other_changes(minh_phat):
    plan = [put("self_approve_max", 8, FEB(1), 1), put("self_approve_max", 5, FEB(10), 2), put("big_order", 300_000_000, FEB(5), 3)]
    assert values(minh_phat, plan, FEB(6)).params["self_approve_max"] == 8
    after = values(minh_phat, plan, FEB(11)).params
    assert (after["self_approve_max"], after["big_order"]) == (5, 300_000_000)


def test_later_version_wins_at_the_same_moment(minh_phat):
    assert values(minh_phat, [put("self_approve_max", 8, FEB(1), 2), put("self_approve_max", 6, FEB(1), 1)], FEB(2)).params["self_approve_max"] == 8


def test_nearest_unit_wins(minh_phat):
    mine = [put("head_approve_max", 12, FEB(1), 1, "ou_trade"), put("head_approve_max", 18, FEB(3), 2)]
    assert values(minh_phat, mine, FEB(4)).params["head_approve_max"] == 12
    assert values(minh_phat, mine, FEB(4), unit="ou_mfg_ws1").params["head_approve_max"] == 18


def test_going_back_to_the_default(minh_phat):
    mine = [put("head_approve_max", 12, FEB(1), 1, "ou_trade"), put("head_approve_max", 18, FEB(1), 2), put("head_approve_max", None, FEB(3), 3, "ou_trade")]
    assert values(minh_phat, mine, FEB(4)).params["head_approve_max"] == 18
    assert values(minh_phat, [*mine, put("head_approve_max", None, FEB(3), 4)], FEB(4)).params["head_approve_max"] == 15


@pytest.mark.parametrize("value", [11, -1, "7", True, float("nan"), [7]])
def test_bad_value_is_named(minh_phat, value):
    [said] = problems(minh_phat, [put("self_approve_max", value, FEB(1))], FEB(1))
    assert "Mức chiết khấu tự duyệt" in said and "từ 0 đến 10" in said


@pytest.mark.parametrize("value, ok", [("08:00", True), ("08:30", False)])
def test_choices(minh_phat, value, ok):
    said = problems(minh_phat, [put("late_report_time", value, FEB(1))], FEB(1))
    assert (said == []) is ok and (ok or "07:00, 08:00, 09:00" in said[0])


@pytest.mark.parametrize("value, ok", [("3d", True), ("2wd", True), ("0d", False), ("99999d", False), ("2 ngày", False)])
def test_waits(minh_phat, patch, value, ok):
    minh_phat = patch(minh_phat, [[["params", "approval_deadline", "options"], None]])
    assert (problems(minh_phat, [put("approval_deadline", value, FEB(1))], FEB(1)) == []) is ok


def test_working_days_need_working_hours(minh_phat, patch):
    doc = patch(minh_phat, [[["business", "working_time"], None], [["params", "approval_deadline", "options"], None]])
    assert "giờ làm việc" in problems(doc, [put("approval_deadline", "2wd", FEB(1))], FEB(1))[0]


def test_unit_only_where_declared(minh_phat):
    [said] = problems(minh_phat, [put("self_approve_max", 6, FEB(1), 1, "ou_trade")], FEB(1))
    assert "không đặt riêng cho từng đơn vị" in said


def test_two_numbers_that_contradict_later(minh_phat):
    """Tự duyệt 8 từ mai, Trưởng phòng 7 từ kia: hôm nay chưa sai, ngày kia thì sai."""
    later = [put("self_approve_max", 8, FEB(2), 1), put("head_approve_max", 7, FEB(3), 2)]
    assert problems(minh_phat, later, FEB(1)) == ["Mức tự duyệt phải nhỏ hơn mức Trưởng phòng duyệt. Vướng từ 00:00 ngày 03/02/2027"]


def test_contradiction_inside_one_unit(minh_phat):
    mine = [put("self_approve_max", 8, FEB(1), 1), put("head_approve_max", 7, FEB(1), 2, "ou_trade")]
    [said] = problems(minh_phat, mine, FEB(1))
    assert "Công ty Thương mại" in said


def test_numbers_already_replaced_do_not_matter(minh_phat):
    """Số cũ nằm ngoài khoảng của bản mới, nhưng đã bị thay từ lâu."""
    assert problems(minh_phat, [put("self_approve_max", 40, FEB(1), 1), put("self_approve_max", 6, FEB(2), 2)], FEB(3)) == []


@pytest.mark.parametrize("instead", [6, None])
def test_a_scheduled_number_that_was_replaced_does_not_matter(minh_phat, instead):
    """Hẹn 40 từ mùng 5, rồi đặt lại đúng lúc đó: số 40 sẽ không bao giờ được dùng."""
    assert problems(minh_phat, [put("self_approve_max", 40, FEB(5), 1), put("self_approve_max", instead, FEB(5), 2)], FEB(1)) == []
    assert problems(minh_phat, [put("self_approve_max", 40, FEB(5), 1), put("self_approve_max", 6, FEB(4), 2)], FEB(1))  # khác lúc thì vẫn dùng tới


def test_what_the_new_release_dropped_does_not_matter(minh_phat):
    gone = [put("khong_con", 1, FEB(1), 1), put("head_approve_max", 12, FEB(1), 2, "ou_da_bo")]
    assert problems(minh_phat, gone, FEB(2)) == []
    assert "khong_con" not in values(minh_phat, gone, FEB(2)).params


def test_old_release_falls_back(minh_phat, patch):
    old = patch(minh_phat, [[["params", "self_approve_max", "max"], 6]])
    got = values(old, [put("self_approve_max", 8, FEB(1))], FEB(2))
    assert (got.params["self_approve_max"], got.versions, got.fallen_back) == (5, {}, ["self_approve_max"])


def test_old_release_falls_back_on_a_contradiction(minh_phat):
    got = values(minh_phat, [put("self_approve_max", 9, FEB(1), 1), put("head_approve_max", 8, FEB(1), 2)], FEB(2))
    assert (got.params["self_approve_max"], got.params["head_approve_max"], got.fallen_back) == (5, 15, ["head_approve_max", "self_approve_max"])


def test_future_number_is_not_used_yet(minh_phat):
    assert values(minh_phat, [put("big_order", 300_000_000, FEB(5))], FEB(5) - timedelta(seconds=1)).params["big_order"] == 200_000_000
