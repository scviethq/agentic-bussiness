"""Xếp lịch máy. Hàm thuần: không đọc giờ hệ thống, cùng đầu vào thì cùng kết quả.

Mỗi lệnh chạy một mạch trên một máy, qua đêm thì nghỉ ngoài giờ làm rồi làm tiếp. Ưu tiên theo thứ tự: tổng số ngày trễ
ít nhất, số lệnh trễ ít nhất, số lệnh phải dời ít nhất, rồi dời ít giờ nhất. Cách làm: bắt đầu từ thứ tự đang có và từ thứ tự theo hạn giao, rồi
chuyển từng lệnh sang chỗ khác, đổi chỗ từng cặp, cho tới khi không khá hơn nữa.

Bên trong, giờ của mỗi máy là số phút làm việc tính từ một mốc chung, bỏ hết đêm và ngày nghỉ.
"""

from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections.abc import Collection, Iterable
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from random import Random

WEEK = ("mon", "tue", "wed", "thu", "fri", "sat", "sun")
TRIES = 300_000  # số lần tính lại một máy, để bài toán lớn cũng dừng được
SHAKES = 30  # số lần xáo nhẹ rồi tìm lại, để không mắc ở một lịch chỉ tốt nhất quanh nó


@dataclass(frozen=True)
class Shift:
    """Giờ làm của một máy."""

    days: Collection[str] = WEEK
    start: time = time(0)
    hours: float = 24
    holidays: Collection[date] = ()


@dataclass(frozen=True)
class Job:
    id: str
    machine: str | None  # máy đang xếp
    start: datetime | None
    minutes: int  # số phút làm việc
    due: date | None = None
    can: tuple[str, ...] = ()  # máy làm được; trống là chỉ máy đang xếp
    end: datetime | None = None  # chỉ cần cho lệnh đứng yên
    fixed: bool = False  # đang làm hoặc sắp làm: giữ nguyên, lệnh khác phải tránh


@dataclass(frozen=True)
class Placed:
    job: Job
    machine: str
    start: datetime
    end: datetime
    moved: bool
    late_days: int
    why: str | None  # vì sao vẫn trễ: overdue, short, busy


class Line:
    """Trục giờ làm của một máy, và những đoạn đã có lệnh đứng yên."""

    def __init__(self, shift: Shift, first: date, days: int, after: datetime, zone):
        self.opens: list[datetime] = []
        self.total: list[int] = [0]  # số phút làm việc tính tới đầu mỗi ca
        open_days = set(shift.days) or set(WEEK)
        length = round(min(max(shift.hours, 0.5), 24) * 60)
        for n in range(days):
            d = first + timedelta(days=n)
            if WEEK[d.weekday()] in open_days and d not in shift.holidays:
                self.opens.append(datetime.combine(d, shift.start, zone))
                self.total.append(self.total[-1] + length)
        self.length = length
        self.busy: list[tuple[int, int]] = []
        self.zero = self.at(after)

    def at(self, t: datetime) -> int:
        """Số phút làm việc đã qua tới lúc `t`."""
        n = bisect_right(self.opens, t) - 1
        if n < 0:
            return 0
        return self.total[n] + min(int((t - self.opens[n]).total_seconds() // 60), self.length)

    def begins(self, p: int) -> datetime:
        n = min(bisect_right(self.total, p) - 1, len(self.opens) - 1)
        return self.opens[n] + timedelta(minutes=p - self.total[n])

    def ends(self, p: int) -> datetime:
        n = max(min(bisect_left(self.total, p), len(self.opens)) - 1, 0)
        return self.opens[n] + timedelta(minutes=p - self.total[n])

    def block(self, a: datetime, b: datetime) -> None:
        if (x := self.at(a)) < (y := self.at(b)):
            self.busy = sorted([*self.busy, (x, y)])

    def fit(self, p: int, minutes: int) -> int:
        """Chỗ sớm nhất từ `p` đủ dài cho một lệnh."""
        for a, b in self.busy:
            if p + minutes <= a:
                break
            p = max(p, b)
        return p

    def back(self, p: int, want: int, minutes: int) -> int:
        """Lùi lệnh đang ở `p` về gần `want` nhất, không đụng lệnh đứng yên."""
        for a, _ in self.busy:
            if a >= p + minutes:
                return min(want, a - minutes)
        return want


@dataclass
class _Item:
    job: Job
    can: tuple[str, ...]
    was: dict[str, int] = field(default_factory=dict)  # máy đang xếp → chỗ cũ trên trục của máy đó
    near: dict[str, int] = field(default_factory=dict)  # máy → giờ cũ, tính trên trục của máy đó
    due: dict[str, int] = field(default_factory=dict)  # máy → phút làm việc cuối cùng còn kịp hạn


Cost = tuple[int, int, int, int]


def plan(jobs: Iterable[Job], shifts: dict[str, Shift], after: datetime, tries: int = TRIES) -> list[Placed]:
    """Xếp mọi lệnh không đứng yên, sớm nhất là từ `after`. Lệnh không có máy nào làm được thì bỏ qua."""
    jobs = list(jobs)
    free = [j for j in jobs if not j.fixed and (j.can or j.machine) and j.minutes > 0]
    names = sorted({m for j in free for m in (j.can or (j.machine,))} | {j.machine for j in jobs if j.machine})
    shift = lambda m: shifts.get(m) or Shift()
    first = min([after, *(j.start for j in jobs if j.start)]).astimezone(after.tzinfo).date() - timedelta(days=1)
    far = max([after, *(j.end for j in jobs if j.end), *(j.start for j in jobs if j.start)]).astimezone(after.tzinfo).date()
    least = min((min(max(shift(m).hours, 0.5), 24) * 60 for m in names), default=60)
    spare = (sum(j.minutes for j in free) // least + 2) * 7 // max(min((len(set(shift(m).days)) or 7 for m in names), default=7), 1)
    days = (far - first).days + int(spare) + 30 + max((len(shift(m).holidays) for m in names), default=0)
    lines = {m: Line(shift(m), first, days, after, after.tzinfo) for m in names}
    for j in jobs:
        if j.fixed and j.machine and j.start and j.end:
            lines[j.machine].block(j.start, j.end)

    items = {j.id: _item(j, lines) for j in free}
    best = _search(items, lines, tries)
    out = []
    for m in names:
        for i, p in _place(best.get(m, []), items, lines[m], m):
            item, j, line = items[i], items[i].job, lines[m]
            same = item.was.get(m) == p
            start, end = (j.start if same and j.start else line.begins(p)), line.ends(p + j.minutes)
            late = max((end.date() - j.due).days, 0) if j.due else 0
            out.append(Placed(j, m, start, end, not same, late, _why(item, lines) if late else None))
    return sorted(out, key=lambda x: (x.start, x.machine, x.job.id))


def _item(j: Job, lines: dict[str, Line]) -> _Item:
    item = _Item(j, tuple(dict.fromkeys(j.can or (j.machine,))))
    if j.machine in item.can and j.start and (at := lines[j.machine].at(j.start)) >= lines[j.machine].zero and j.start >= lines[j.machine].opens[0]:
        item.was[j.machine] = at
    for m in item.can:
        if j.start:
            item.near[m] = max(lines[m].at(j.start), lines[m].zero)
        if j.due:
            item.due[m] = lines[m].at(datetime.combine(j.due, time(23, 59), lines[m].opens[0].tzinfo))  # xong lúc 0 giờ là đã sang ngày sau
    return item


def _why(item: _Item, lines: dict[str, Line]) -> str:
    """Lệnh một mình một máy mà vẫn trễ thì lỗi không ở chỗ xếp."""
    j = item.job
    alone = [lines[m].fit(lines[m].zero, j.minutes) + j.minutes for m in item.can]
    if all(lines[m].begins(lines[m].zero).date() > j.due for m in item.can):
        return "overdue"
    return "short" if all(end > item.due[m] for m, end in zip(item.can, alone, strict=True)) else "busy"


def _place(order: list[str], items: dict[str, _Item], line: Line, machine: str) -> list[tuple[str, int]]:
    """Xếp sát từ đầu theo thứ tự, rồi lùi dần từ cuối để lệnh nào còn kịp thì về đúng chỗ cũ, không được thì về gần đó."""
    at, p = [], line.zero
    for i in order:
        p = line.fit(p, items[i].job.minutes)
        at.append(p)
        p += items[i].job.minutes
    limit = None
    for n in range(len(order) - 1, -1, -1):
        item, minutes, p = items[order[n]], items[order[n]].job.minutes, at[n]
        want = item.near.get(machine)
        if want is not None and want > p:
            most = want if limit is None else min(want, limit - minutes)
            if (due := item.due.get(machine)) is not None:
                # Còn kịp hạn thì đừng lùi tới mức trễ; đã trễ thì làm sớm chừng nào tốt chừng ấy.
                most = min(most, (due - minutes) // 15 * 15)
            at[n] = max(p, line.back(p, most, minutes))
        limit = at[n]
    return list(zip(order, at, strict=True))


def _cost(order: list[str], items: dict[str, _Item], line: Line, machine: str) -> Cost:
    days = late = moved = far = 0
    for i, p in _place(order, items, line, machine):
        item = items[i]
        end, due = p + item.job.minutes, item.due.get(machine)
        if due is not None and end > due:
            late += 1
            days += (line.ends(end).date() - item.job.due).days
        if item.was.get(machine) != p:
            moved += 1
            far += abs(item.near.get(machine, p) - p)
    return days, late, moved, far


def _add(costs: Iterable[Cost]) -> Cost:
    a = b = c = d = 0
    for w, x, y, z in costs:
        a, b, c, d = a + w, b + x, c + y, d + z
    return a, b, c, d


def _search(items: dict[str, _Item], lines: dict[str, Line], tries: int) -> dict[str, list[str]]:
    left = [tries]

    def cost(m: str, order: list[str]) -> Cost:
        left[0] -= 1
        return _cost(order, items, lines[m], m)

    def climb(now: dict[str, list[str]], costs: dict[str, Cost], parts: int = 3) -> None:
        """Chuyển từng lệnh, đổi chỗ từng cặp. Khá hơn là nhận ngay. Lệnh đang trễ được xét trước. `parts`: so mấy tiêu chí đầu."""
        better = True
        while better and left[0] > 0:
            better = False
            where = {i: m for m, order in now.items() for i in order}
            hurry = sorted(where, key=lambda i: (items[i].job.due or date.max, i))
            for i in hurry:
                a = next(m for m, order in now.items() if i in order)
                if costs[a][0] == 0 and costs[a][2] == 0:
                    continue  # máy này không trễ, không phải dời: không có gì để sửa
                for b in items[i].can:
                    for got in _options(now, i, a, b, items):
                        if left[0] <= 0:
                            return
                        new = {m: cost(m, order) for m, order in got.items()}
                        if _add(new.values())[:parts] < _add(costs[m] for m in got)[:parts]:
                            now.update(got)
                            costs.update(new)
                            better = True
                            break
                    else:
                        continue
                    break

    def started(key) -> tuple[dict[str, list[str]], dict[str, Cost]]:
        now: dict[str, list[str]] = {m: [] for m in lines}
        for i in sorted(items, key=key):
            now[items[i].job.machine if items[i].job.machine in items[i].can else min(items[i].can, key=lambda m: (sum(items[x].job.minutes for x in now[m]), m))].append(i)
        return now, {m: cost(m, order) for m, order in now.items()}

    far = lambda i: items[i].job.start.timestamp() if items[i].job.start else float("inf")
    due = lambda i: items[i].job.due or date.max
    found = []
    for key in (lambda i: (far(i), due(i), i), lambda i: (due(i), far(i), i)):
        now, costs = started(key)
        climb(now, costs)
        found.append((_add(costs.values()), now, costs))
    best, now, costs = min(found, key=lambda x: x[0])
    rng = Random(len(items))
    for _ in range(SHAKES):
        if best[0] == 0 or left[0] <= 0:
            break  # không còn lệnh trễ: xáo nữa chỉ để bớt một lệnh phải dời, không đáng
        trial = {m: list(order) for m, order in now.items()}
        for _ in range(3):
            i = rng.choice(sorted(items))
            next(order for order in trial.values() if i in order).remove(i)
            order = trial[rng.choice(items[i].can)]
            order.insert(rng.randint(0, len(order)), i)
        new = {m: cost(m, order) for m, order in trial.items()}
        climb(trial, new)
        if (got := _add(new.values())) < best:
            best, now, costs = got, trial, new
    left[0] = max(left[0], tries // 10)  # dời ít giờ đi là việc sau cùng, không được ăn vào phần tìm cách bớt trễ
    climb(now, costs, 4)
    return now


def _options(now: dict[str, list[str]], i: str, a: str, b: str, items: dict[str, _Item]) -> Iterable[dict[str, list[str]]]:
    """Mọi cách đặt lệnh `i` của máy `a` vào máy `b`, và mọi cách đổi chỗ nó với một lệnh ở `b`."""
    rest = [x for x in now[a] if x != i]
    into = rest if a == b else now[b]
    was = now[a].index(i)
    for n in range(len(into) + 1):
        if a == b and n == was:
            continue
        put = [*into[:n], i, *into[n:]]
        yield {a: put} if a == b else {a: rest, b: put}
    for n, other in enumerate(now[b]):
        if other == i or a not in items[other].can:
            continue
        if a == b:
            order = list(now[a])
            order[was], order[n] = other, i
            yield {a: order}
        else:
            yield {a: [*now[a][:was], other, *now[a][was + 1:]], b: [*now[b][:n], i, *now[b][n + 1:]]}
