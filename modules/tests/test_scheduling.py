"""Bộ xếp lịch máy."""
import time as clock
from datetime import date, datetime, time, timedelta
from itertools import permutations, product
from random import Random

import pytest

from modules.base import LOCAL
from modules.scheduling import Job, Shift, _cost, _add, _item, Line, plan

NOW = datetime(2027, 1, 4, 8, tzinfo=LOCAL)  # thứ hai
DAY = Shift(days=("mon", "tue", "wed", "thu", "fri", "sat"), start=time(8), hours=8)


def at(day: int, hour: int = 8, minute: int = 0) -> datetime:
    return datetime(2027, 1, day, hour, minute, tzinfo=LOCAL)


def go(*jobs, shifts=None, after=NOW):
    return {p.job.id: p for p in plan(jobs, shifts or {"A": DAY, "B": DAY}, after)}


def test_a_schedule_with_nothing_late_is_left_alone():
    got = go(Job("1", "A", at(5, 9), 120, date(2027, 1, 6)), Job("2", "A", at(5, 13), 60), Job("3", "B", at(7), 480, date(2027, 1, 7)))
    assert not any(p.moved for p in got.values()) and got["1"].start == at(5, 9) and got["1"].end == at(5, 11)


def test_an_urgent_job_goes_first_and_the_rest_moves_little():
    got = go(Job("lâu", "A", at(4), 960, date(2027, 1, 20)), Job("gấp", "A", at(6), 240, date(2027, 1, 4)), Job("xa", "A", at(12), 60, date(2027, 1, 12)))
    assert (got["gấp"].start, got["gấp"].end, got["gấp"].late_days) == (at(4), at(4, 12), 0)
    assert (got["lâu"].start, got["lâu"].end) == (at(4, 12), at(6, 12)) and not got["xa"].moved


def test_work_stops_outside_hours_sundays_and_holidays():
    got = go(Job("1", "A", None, 600, date(2027, 1, 30)), shifts={"A": Shift(DAY.days, DAY.start, 8, [date(2027, 1, 11)])}, after=at(9, 8))
    assert (got["1"].start, got["1"].end) == (at(9), at(12, 10))  # thứ bảy 9/1, chủ nhật nghỉ, thứ hai lễ


def test_a_job_may_change_machine_only_where_it_can_run():
    busy = Job("1", "A", at(4), 960, date(2027, 1, 5))
    assert go(busy, Job("2", "A", at(6), 480, date(2027, 1, 4), ("A", "B")))["2"].machine == "B"
    stuck = go(busy, Job("2", "A", at(6), 480, date(2027, 1, 4)))
    assert stuck["2"].machine == "A" and sum(p.late_days for p in stuck.values()) == 1


def test_fixed_jobs_are_walked_around():
    got = go(Job("đang làm", "A", at(4), 0, end=at(4, 10), fixed=True), Job("giữa", "A", at(4, 12), 0, end=at(4, 14), fixed=True),
             Job("vừa", "A", at(8), 120, date(2027, 1, 4)), Job("dài", "A", at(7), 240, date(2027, 1, 4)))
    assert "đang làm" not in got and (got["vừa"].start, got["vừa"].end) == (at(4, 10), at(4, 12)) and got["dài"].end == at(5, 10)


@pytest.mark.parametrize("job, why", [
    (Job("x", "A", at(5), 60, date(2027, 1, 2)), "overdue"),
    (Job("x", "A", at(5), 1000, date(2027, 1, 5)), "short"),
    (Job("x", "A", at(5), 480, date(2027, 1, 4)), "busy"),
])
def test_it_says_why_a_job_is_still_late(job, why):
    others = [Job(f"k{n}", "A", at(4), 480, date(2027, 1, 4)) for n in range(1)] if why == "busy" else []
    got = go(job, *others)
    assert [p.why for p in got.values() if p.late_days][0] == why


def test_same_question_same_answer():
    jobs = some(Random(5), 12, ("A", "B"))
    assert plan(jobs, {"A": DAY, "B": DAY}, NOW) == plan(list(reversed(jobs)), {"A": DAY, "B": DAY}, NOW)


def some(rng: Random, n: int, machines: tuple[str, ...]) -> list[Job]:
    out = []
    for i in range(n):
        can = tuple(sorted(rng.sample(machines, rng.randint(1, len(machines)))))
        out.append(Job(f"L{i:03d}", rng.choice(can), at(4) + timedelta(hours=rng.randint(0, 24 * 6)), rng.choice((60, 120, 240, 480, 700)),
                       date(2027, 1, 4) + timedelta(days=rng.randint(0, 5)), can))
    return out


def least(jobs: list[Job], machines: tuple[str, ...]) -> tuple[int, int]:
    """Thử hết mọi cách chia máy và mọi thứ tự: (tổng ngày trễ, số lệnh trễ) ít nhất."""
    lines = {m: Line(DAY, date(2027, 1, 3), 90, NOW, LOCAL) for m in machines}
    items = {j.id: _item(j, lines) for j in jobs}
    best = None
    for split in product(*(j.can for j in jobs)):
        total = []
        for m in machines:
            mine = [j.id for j, where in zip(jobs, split, strict=True) if where == m]
            total.append(min(_cost(list(order), items, lines[m], m)[:2] for order in permutations(mine)))
        best = min(best or (9999, 0), _add((*x, 0, 0) for x in total)[:2])
    return best


def test_close_to_trying_everything():
    """60 bài nhỏ. Tổng ngày trễ phải bằng cách thử hết mọi thứ tự."""
    worse = []
    for seed in range(60):
        rng = Random(seed)
        machines = ("A",) if seed % 2 else ("A", "B")
        jobs = some(rng, 6 if seed % 2 else 5, machines)
        got = plan(jobs, {"A": DAY, "B": DAY}, NOW)
        mine = (sum(p.late_days for p in got), sum(p.late_days > 0 for p in got))
        if mine[0] > least(jobs, machines)[0]:
            worse.append((seed, mine, least(jobs, machines)))
    assert worse == []


def test_nothing_overlaps_and_every_job_is_there():
    machines = tuple("ABCDE")
    jobs = some(Random(1), 60, machines)
    got = plan(jobs, dict.fromkeys(machines, DAY), NOW)
    assert {p.job.id for p in got} == {j.id for j in jobs} and all(p.machine in p.job.can and p.start >= NOW for p in got)
    for m in machines:
        mine = sorted((p.start, p.end) for p in got if p.machine == m)
        assert all(a[1] <= b[0] for a, b in zip(mine, mine[1:], strict=False))


def test_three_hundred_jobs_in_time():
    machines = tuple(f"M{n:02d}" for n in range(20))
    rng = Random(3)
    jobs = [Job(f"L{i}", (m := rng.choice(machines)), at(5) + timedelta(hours=rng.randint(0, 24 * 14)), rng.choice((120, 240, 480, 960)),
                date(2027, 1, 5) + timedelta(days=rng.randint(0, 14)), tuple(sorted({m, rng.choice(machines), rng.choice(machines)}))) for i in range(300)]
    began = clock.monotonic()
    got = plan(jobs, dict.fromkeys(machines, DAY), NOW)
    took = clock.monotonic() - began
    print(f"{took:.1f}s", sum(p.late_days for p in got), sum(p.late_days > 0 for p in got), sum(p.moved for p in got))
    assert len(got) == 300 and took < 10


def test_done_at_midnight_is_the_next_day():
    [p] = plan([Job("a", "A", at(4, 8), 24 * 60, date(2027, 1, 4))], {"A": Shift()}, at(4))
    assert p.end == at(5) and p.late_days == 1


def test_moves_as_little_as_needed():
    """Trễ một ngày thì dời sớm lên một ngày, không nhảy về đầu lịch dù ở đó cũng trống."""
    placed = plan([Job("a", "A", at(20, 8), 480, date(2027, 1, 19))], {"A": DAY}, at(4))
    assert [(p.start.date(), p.late_days) for p in placed] == [(date(2027, 1, 19), 0)]
