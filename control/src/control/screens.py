"""Trang Màn hình của Studio: mẫu màn hình, công cụ đọc để chọn, và xem trước bằng số liệu mẫu."""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

import blueprint
from adapters import SourceRefused
from adapters.demo import DemoAdapter
from core.catalog import load_catalog
from core.checks.common import block_sources, feed_of
from core.periods import opening
from core.refs import MissingValue, resolve
from core.worktime import LOCAL
from modules import TOOLS, ToolRefused, WriteTool
from modules.pairs import pair_block

MAX_ROWS = 200
FILTERABLE = {"period", "q"}  # đầu vào mà trang tự nối được với bộ lọc
KEPT = {"export", "open_view_id", "workflow_id", "ask_agent"}  # nút ghi thẳng thì còn tùy công cụ đã làm chưa
#: Tên các con số do công cụ tính ra, không lấy thẳng từ trường nào.
COMPUTED = {
    "month": "Tháng", "week": "Tuần", "day": "Ngày", "revenue": "Doanh thu", "cost": "Chi phí", "line": "Chỉ tiêu", "this_period": "Kỳ này", "last_period": "Kỳ trước",
    "difference": "Chưa khớp", "overdue_amount": "Quá hạn", "overdue_last_week": "Quá hạn tuần trước", "bucket": "Tuổi nợ", "amount": "Số tiền", "overdue_days": "Quá hạn (ngày)",
    "status": "Trạng thái", "hours": "Giờ đã xếp", "capacity_hours": "Giờ máy chạy được", "actual": "Đã đạt", "target": "Chỉ tiêu", "org_unit": "Đơn vị", "orders": "Số đơn",
    "cash_in": "Thu", "cash_out": "Chi", "balance": "Số dư", "moved": "Phải dời", "late_days": "Trễ mấy ngày", "old_late_days": "Trễ mấy ngày theo lịch cũ", "why": "Vì sao vẫn trễ",
}
#: Cùng một trường của dữ liệu mà ở công cụ này mang nghĩa khác.
OWN = {("sales.open_order_value", "amount"): "Đơn chưa ra hóa đơn", ("accounting.cash_paid_total", "amount"): "Đã chi tiền mặt trong ngày",
       ("manufacturing.propose_schedule", "machine_name"): "Máy mới", ("manufacturing.propose_schedule", "planned_start"): "Bắt đầu mới", ("manufacturing.propose_schedule", "planned_end"): "Kết thúc mới",
       ("manufacturing.propose_schedule", "old_machine"): "Máy cũ", ("manufacturing.propose_schedule", "old_start"): "Bắt đầu cũ", ("manufacturing.propose_schedule", "old_end"): "Kết thúc cũ"}
FORMATS = {"money", "number", "percent", "date", "datetime"}


def read_tools() -> dict[str, dict]:
    """Công cụ đọc đã làm xong và chạy được mà không cần người dùng chọn gì trước."""
    known, out = load_catalog(), {}
    for name, tool in known.tools.items():
        need = {k for k, x in tool["input"].items() if x.get("required")}
        if name not in TOOLS or isinstance(TOOLS[name], WriteTool) or need - FILTERABLE:
            continue
        fields = {}
        for key, x in tool.get("rows", tool["output"]).items():
            f = known.entities[x["entity"]]["fields"][x["field"]] if "entity" in x else x
            kind = "person" if f.get("personal") == "name" else "status" if key == "status" else f["type"] if f["type"] in FORMATS else "text"
            fields[key] = {"label": OWN.get((name, key)) or f.get("label") or COMPUTED.get(key, key), "format": kind}
        out[name] = {"label": tool["label"], "module_type": name.split(".")[0], "filters": sorted(FILTERABLE & set(tool["input"])), "fields": fields}
    return out


def view_templates() -> list[dict]:
    """Các màn hình của bản ví dụ, bỏ định danh phân hệ để đặt được vào doanh nghiệp khác."""
    doc, out = blueprint.load_example("minh-phat"), []
    for view_id, v in doc["views"].items():
        module = doc["module_instances"][v["module_instance_id"]]["type"]
        methods = {k: m for k, m in v.get("methods", {}).items() if KEPT & set(m["run"]) or isinstance(TOOLS.get(m["run"].get("tool")), WriteTool)}
        view = {k: x for k, x in v.items() if k not in ("module_instance_id", "methods")}
        view["template"] = f"{module}.{view_id.removeprefix('view_')}"
        out.append({"id": view_id, "module_type": module, "view": {**view, **({"methods": methods} if methods else {})},
                    "workflow_ids": sorted({m["run"]["workflow_id"] for m in methods.values() if "workflow_id" in m["run"]})})
    return out


def preview(doc: dict, view_id: str, now: datetime | None = None) -> dict:
    """Màn hình vẽ bằng số liệu mẫu, bộ lọc ở giá trị lúc mở. Khối nào không tính được thì nói lý do, các khối khác vẫn hiện."""
    now = now or datetime.now(LOCAL)
    view, source = doc["views"][view_id], DemoAdapter(["mau-1", "mau-2", "mau-3"], now)
    filters = {k: opening(f, now.date()) for k, f in view.get("filters", {}).items()}
    params = {k: p.get("default") for k, p in doc.get("params", {}).items()}
    blocks = []
    for key, b in sorted(view["blocks"].items(), key=lambda i: i[1]["order"]):
        shown = {"key": key, "kind": b["kind"], "title": b.get("title"), "size": b.get("size", "full"), "show": b["show"], "ready": True, "rows": [], "more": False, "reason": None, "missing": _missing(doc, view, b)}
        try:
            shown["rows"] = _rows(b, source, {"filters": filters, "params": params})
        except (ToolRefused, SourceRefused) as e:
            shown["reason"] = str(e)
        except MissingValue:
            shown["reason"] = "Khối này còn thiếu bộ lọc hoặc tham số"
        except Exception:
            logging.exception("Không xem trước được %s.%s", view_id, key)
            shown["reason"] = "Chưa tính được khối này với số liệu mẫu"
        shown["more"], shown["rows"] = len(shown["rows"]) > MAX_ROWS, shown["rows"][:MAX_ROWS]
        blocks.append(shown)
    return {"label": view["label"], "range": next((filters[k] for k, f in view.get("filters", {}).items() if f["type"] == "date_range"), None), "blocks": blocks}


def _missing(doc: dict, view: dict, block: dict) -> list[str]:
    """Loại dữ liệu khối này cần mà chưa phân hệ nào khai lấy ở đâu. Số mẫu vẫn vẽ được, nhưng bản chạy thì trống."""
    known = load_catalog()
    need = [(src.get("module_instance_id", view["module_instance_id"]), e) for _, src in block_sources(block) for e in known.tools.get(src["tool"], {}).get("reads", [])]
    return list(dict.fromkeys(known.entities[e]["label"] for m, e in need if not feed_of(doc, m, e)))


def _rows(block: dict, source: DemoAdapter, scope: dict[str, Any]) -> list[dict]:
    sides = dict(block_sources(block))
    if not sides:
        raise ToolRefused("Biểu mẫu nhập liệu, mở trên bản chạy mới thấy" if block["kind"] == "form" else "Khối này chỉ xem được trên bản chạy")
    found = {}
    for side, src in sides.items():
        tool = TOOLS.get(src["tool"])
        if tool is None or isinstance(tool, WriteTool):
            raise ToolRefused("Phần số liệu này sẽ có ở bản sau")
        data = tool(source.read, {k: v for k, v in resolve(src.get("with", {}), scope).items() if v is not None})
        found[side] = data if isinstance(data, list) else data["rows"] if "rows" in data else [data]
    return pair_block(block["show"], found["left"], found["right"]) if block["kind"] == "compare" else found["one"]
