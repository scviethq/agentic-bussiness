"""Con số doanh nghiệp tự đặt trên bản chạy, chồng lên mặc định của bản phát hành.

Mỗi lần đổi chỉ ghi những con số đã đổi. Con số đang dùng là lần đổi có ngày hiệu lực mới nhất đã tới; đặt riêng cho
một đơn vị thì hơn đặt chung.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Literal

from .rules import OPS, ancestors
from .worktime import LOCAL

KINDS = {"number": (int, float), "percent": (int, float), "money": (int, float), "boolean": bool, "duration": str, "time": str}
SHAPES = {"duration": r"[1-9]\d{0,3}(m|h|d|wh|wd)", "time": r"([01]\d|2[0-3]):[0-5]\d"}


@dataclass(frozen=True)
class Setting:
    param: str
    org_unit_id: str | None  # trống là chung cho cả doanh nghiệp
    value: Any  # None: thôi đặt, dùng lại mức chung hoặc mặc định của bản phát hành
    effective_at: datetime
    version: int


@dataclass(frozen=True)
class Values:
    params: dict[str, Any]
    versions: dict[str, int]  # tham số lấy từ lần đổi nào; không có là đang theo mặc định
    fallen_back: list[str]  # tham số có số tự đặt mà bản phát hành này không nhận, nên dùng mặc định


def minutes(v: Any) -> Any:
    m = re.fullmatch(r"(\d+)(m|h|d|wh|wd)", v) if isinstance(v, str) else None
    return int(m[1]) * {"m": 1, "h": 60, "d": 1440, "wh": 60, "wd": 480}[m[2]] if m else v


def used(node: Any) -> set[str]:
    """Các tham số mà phần này của bản thiết kế nhắc tới."""
    if isinstance(node, dict):
        node = list(node.values())
    if isinstance(node, list):
        return {p for x in node for p in used(x)}
    return {node.removeprefix("$params.")} if isinstance(node, str) and node.startswith("$params.") else set()


def wrong(p: dict, value: Any) -> Literal["type", "range", "options"] | None:
    """Giá trị này sai ở đâu so với khai báo của tham số."""
    kind = KINDS.get(p["type"])
    if kind and (not isinstance(value, kind) or isinstance(value, bool) and p["type"] != "boolean"):
        return "type"
    if p["type"] in SHAPES and not re.fullmatch(SHAPES[p["type"]], value) or isinstance(value, float) and not math.isfinite(value):
        return "type"
    if isinstance(value, (int, float)) and not p.get("min", value) <= value <= p.get("max", value):
        return "range"
    if "options" in p and value not in p["options"] or p["type"] == "choice" and "options" not in p:
        return "options"
    return None


def holds(c: dict, params: dict) -> bool:
    """Hai tham số này có đúng ràng buộc giữa chúng không."""
    a, b = (minutes(params[c[k]]) for k in ("left", "right"))
    return (type(a) is type(b) or isinstance(a, (int, float)) and isinstance(b, (int, float))) and OPS[c["op"]](a, b)


def effective(doc: dict, settings: Iterable[Setting], *, started_at: datetime, now: datetime, org_unit_id: str | None) -> Values:
    """Con số một hồ sơ dùng. `on_start` lấy số có hiệu lực lúc hồ sơ bắt đầu, `immediately` lấy số lúc này."""
    declared = doc.get("params", {})
    picked = _pick(doc, settings, {pid: now if p["apply"] == "immediately" else started_at for pid, p in declared.items()}, org_unit_id)
    bad = {pid for pid, s in picked.items() if wrong(declared[pid], s.value) or _no_hours(doc, declared[pid], s.value)}
    while True:
        params = {pid: picked[pid].value if pid in picked and pid not in bad else p["default"] for pid, p in declared.items()}
        # Hai số trái nhau thì bỏ cả hai: mặc định của bản phát hành luôn hợp nhau, nên vòng này phải dừng.
        more = {c[k] for c in doc.get("param_checks", {}).values() if not holds(c, params) for k in ("left", "right")} & set(picked) - bad
        if not more:
            return Values(params, {pid: s.version for pid, s in picked.items() if pid not in bad}, sorted(bad))
        bad |= more


def live(settings: Iterable[Setting], at: datetime) -> list[Setting]:
    """Các lần đặt còn tác dụng từ `at` trở đi: ở mỗi chỗ là số đang dùng, và các số đã hẹn mà chưa ai đặt lại đúng lúc đó."""
    kept: dict[tuple, Setting] = {}
    for s in sorted(settings, key=lambda s: (s.effective_at, s.version)):
        kept[s.param, s.org_unit_id, s.effective_at if s.effective_at > at else None] = s
    return list(kept.values())


def problems(doc: dict, settings: Iterable[Setting], at: datetime) -> list[str]:
    """Vì sao bộ số này không dùng được với bản thiết kế này, xét từ `at` trở đi. Số đã bị thay thì không xét."""
    declared, settings = doc.get("params", {}), list(settings)
    asked = [s for s in live(settings, at) if s.param in declared and s.value is not None and (s.org_unit_id is None or s.org_unit_id in doc["org_units"])]
    out = []
    for s in asked:
        p = declared[s.param]
        if s.org_unit_id and not p.get("per_org_unit"):
            out.append(f"{p['label']}: tham số này không đặt riêng cho từng đơn vị được")
        elif why := wrong(p, s.value):
            out.append(f"{p['label']}: {say(p, s.value)} {_expected(p, why)}")
        elif _no_hours(doc, p, s.value):
            out.append(f"{p['label']}: {s.value} tính theo giờ làm việc mà doanh nghiệp chưa khai giờ làm việc")
    return list(dict.fromkeys(out)) or _contradictions(doc, asked, settings, at)


def _contradictions(doc: dict, asked: list[Setting], settings: list[Setting], at: datetime) -> list[str]:
    out, units, seen = [], doc["org_units"], set()
    for moment in sorted({at, *(s.effective_at for s in asked if s.effective_at > at)}):
        for cid, c in doc.get("param_checks", {}).items():
            where = [u for u in units if not holds(c, _values(doc, settings, moment, u))]
            if where and cid not in seen:
                seen.add(cid)
                which = "" if len(where) == len(units) else f" Vướng ở {', '.join(units[u]['name'] for u in where)}."
                when = f" Vướng từ {moment.astimezone(LOCAL):%H:%M ngày %d/%m/%Y}" if moment > at else ""
                out.append(c["message"] + which + when)
    return out


def _values(doc: dict, settings: list[Setting], moment: datetime, unit: str) -> dict:
    picked = _pick(doc, settings, dict.fromkeys(doc["params"], moment), unit)
    return {pid: picked[pid].value if pid in picked else p["default"] for pid, p in doc["params"].items()}


def _pick(doc: dict, settings: Iterable[Setting], moments: dict[str, datetime], unit: str | None) -> dict[str, Setting]:
    """Lần đổi đang áp dụng của từng tham số: đơn vị gần nhất có đặt riêng, rồi tới mức chung."""
    settings, out = list(settings), {}
    chain = [*(ancestors(doc["org_units"], unit) if unit in doc["org_units"] else []), None]
    for pid, moment in moments.items():
        found = (_latest(settings, pid, u, moment) for u in chain)
        if s := next((s for s in found if s and s.value is not None), None):
            out[pid] = s
    return out


def _latest(settings: list[Setting], param: str, unit: str | None, moment: datetime) -> Setting | None:
    due = [s for s in settings if s.param == param and s.org_unit_id == unit and s.effective_at <= moment]
    return max(due, key=lambda s: (s.effective_at, s.version), default=None)


def _no_hours(doc: dict, p: dict, value: Any) -> bool:
    return p["type"] == "duration" and value[-2:] in ("wh", "wd") and "working_time" not in doc["business"]


# ---- câu chữ


def say(p: dict, value: Any) -> str:
    """Giá trị viết cho người đọc: có đơn vị, số có dấu chấm hàng nghìn."""
    if isinstance(value, bool):
        return "có" if value else "không"
    if not isinstance(value, (int, float)):
        return f"“{value}”"
    text = f"{value:,}".replace(",", "_").replace(".", ",").replace("_", ".")
    unit = p.get("unit", "")
    return f"{text}{'' if unit == '%' or not unit else ' '}{unit}"


def _expected(p: dict, why: str) -> str:
    limits = " ".join(f"{word} {say({}, p[k])}" for word, k in (("từ", "min"), ("đến", "max")) if k in p)
    if why == "options":
        return f"không nằm trong danh sách chọn: {', '.join(str(x) for x in p.get('options', []))}"
    if why == "range":
        return f"nằm ngoài khoảng cho phép, {limits}"
    kinds = {"duration": "phải viết như 30m, 4h, 2d, hoặc 4wh, 2wd theo giờ làm việc", "time": "phải là giờ như 08:00", "boolean": "phải là có hoặc không"}
    return kinds.get(p["type"], f"phải là một con số{', ' + limits if limits else ''}")
