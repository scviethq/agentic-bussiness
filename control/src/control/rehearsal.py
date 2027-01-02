"""Danh mục công cụ cho các trang khai quy tắc, luồng; và thử một quy tắc bằng số liệu BA gõ vào."""

from __future__ import annotations

from typing import Any

from core.catalog import load_catalog
from core.refs import MissingValue
from core.rules import decide, triggered

from control.screens import COMPUTED, OWN

#: Tên đầu vào của công cụ, và các đầu ra không lấy thẳng từ trường nào.
NAMES = {
    **COMPUTED, "customer_id": "Khách", "order_id": "Đơn", "order_value": "Giá trị đơn", "product_id": "Mặt hàng", "quantity": "Số lượng", "items": "Các mặt hàng", "discount": "Chiết khấu",
    "note": "Ghi chú", "reason": "Lý do", "seller_id": "Người bán", "amount": "Số tiền", "date": "Ngày", "period": "Kỳ", "q": "Chữ cần tìm", "org_unit_id": "Đơn vị", "bank_line_id": "Dòng sao kê",
    "receipt_id": "Phiếu thu", "overdue_only": "Chỉ lấy quá hạn", "late_only": "Chỉ lấy đơn trễ", "start_at": "Bắt đầu", "end_at": "Kết thúc", "visit_id": "Lịch thăm", "job_id": "Lệnh sản xuất",
    "machine_id": "Máy", "planned_start": "Giờ bắt đầu", "due_date": "Hạn", "exclude_order_id": "Trừ đơn này ra", "metric": "Chỉ tiêu", "total": "Giá trị đơn", "below_floor": "Có dòng dưới giá sàn",
    "invoice_no": "Số hóa đơn", "reserved": "Đã giữ đủ hàng", "delivered_at": "Lúc giao",
    "planned_end": "Giờ kết thúc", "seen_start": "Giờ bắt đầu lúc xem", "moved": "Đã dời", "moves": "Các lệnh phải dời", "notes": "Ghi chú của máy", "move_count": "Số lệnh phải dời", "has_moves": "Có lệnh phải dời",
}


def _fields(raw: dict, tool: str = "") -> dict[str, dict]:
    entities, out = load_catalog().entities, {}
    for key, x in raw.items():
        f = entities[x["entity"]]["fields"][x["field"]] if "entity" in x else x
        out[key] = {"label": OWN.get((tool, key)) or f.get("label") or NAMES.get(key, key), "type": f["type"], "required": bool(x.get("required"))}
    return out


def tools() -> dict[str, dict]:
    """Mọi công cụ của các phân hệ, kể cả công cụ chỉ luồng mới gọi được."""
    return {name: {"label": t["label"], "module_type": name.split(".")[0], "risk": t["risk"], "inputs": _fields(t["input"]), "outputs": _fields(t["output"], name),
                   **({"undo": t["undo"]} if "undo" in t else {})}
            for name, t in load_catalog().tools.items()}


def events() -> dict[str, dict]:
    return {name: {"label": e["label"], "module_type": name.split(".")[0], "match": e["match"], "outputs": _fields(e["payload"])} for name, e in load_catalog().events.items()}


def try_rule(doc: dict, rule: dict, given: dict[str, Any], facts: dict[str, Any], params: dict[str, Any]) -> dict:
    """Quy tắc trả lời gì với bộ số này. Thiếu số nào thì `missing` ghi tên khóa của số ấy."""
    out: dict[str, Any] = {"action": None, "levels": [], "row": None, "values": {}, "triggered": None, "missing": None, "error": None}
    params = {k: p["default"] for k, p in doc.get("params", {}).items()} | params
    try:
        if rule["kind"] == "hard":
            out["triggered"] = triggered(rule, given, facts, params)
        else:
            got = decide(rule, given, facts, params)
            out |= {"action": got["action"], "row": got["row"], "levels": [[a["role_id"] for a in level] for level in got["levels"]],
                    "values": {k: got["values"][k] for k in rule["rows"][got["row"]]["then"].get("values", {})}}
    except MissingValue as e:
        out["missing"] = e.path.removeprefix("$").split(".", 1)[-1]
    except (TypeError, ValueError, ArithmeticError, LookupError, AttributeError):
        out["error"] = "Không so sánh được, có ô điền sai kiểu, ví dụ chữ nằm ở chỗ cần con số"
    return out
