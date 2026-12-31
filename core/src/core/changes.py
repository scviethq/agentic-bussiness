"""So hai bản thiết kế, để người phát hành thấy mình sắp đổi gì ở bản đang chạy."""

from __future__ import annotations

from dataclasses import dataclass, field
from itertools import zip_longest
from typing import Any, Literal

from .catalog import load_catalog

IGNORED = {"$schema", "schema_version", "layout"}
SINGLE = {"business", "ai"}  # cả phần là một mục, không phải danh sách
MAX_DETAILS = 20

#: Tên các ô, viết cho người khai chứ không cho người lập trình. Thiếu ở đây thì hiện tên trong file.
FIELDS = {
    "name": "Tên", "label": "Tên", "description": "Mô tả", "code": "Mã", "no": "Số", "order": "Thứ tự", "kind": "Loại", "type": "Loại",
    "business_types": "Loại hình kinh doanh", "structure": "Cách tổ chức", "expected_users": "Số người dùng", "tax_code": "Mã số thuế", "parent_id": "Thuộc",
    "approval_policy": "Chủ doanh nghiệp", "owner_role_id": "Vai trò của chủ", "owner_self_approve": "Chủ tự duyệt hồ sơ mình lập", "second_approval_fallback": "Khi chỉ một người đổi được số",
    "working_time": "Giờ làm việc", "days": "Ngày", "start": "Bắt đầu", "end": "Kết thúc",
    "connection": "Kết nối", "platform": "Phần mềm", "adapter_version": "Phiên bản bộ nối", "data_location": "Nơi để dữ liệu", "external_roles": "Vai trò có sẵn trong phần mềm",
    "system_id": "Phần mềm", "org_unit_ids": "Đơn vị", "data": "Dữ liệu", "mode": "Cách lấy", "every": "Bao lâu một lần", "master": "Là nơi gốc", "table": "Bảng", "field": "Trường", "fields": "Các trường",
    "template": "Mẫu", "source_module_type": "Phân hệ gốc", "scope": "Phạm vi được xem", "enabled": "Đang dùng", "system_access": "Quyền", "external_role_ids": "Vai trò trong phần mềm", "module_access": "Quyền ở phân hệ",
    "tools": "Công cụ", "duties": "Việc", "menu": "Menu", "home": "Trang chủ", "group": "Nhóm", "hide_methods": "Nút giấu đi", "block": "Khối", "size": "Cỡ",
    "module_instance_id": "Phân hệ", "module_instance_ids": "Phân hệ", "writes": "Có ghi dữ liệu", "performed_by": "Ai làm", "agent_id": "Trợ lý AI", "workflow_id": "Luồng", "view_id": "Màn hình", "duty_id": "Việc", "rule_id": "Quy tắc", "role_id": "Vai trò",
    "manual": "Có người bấm", "assigned": "Khi được giao", "schedule": "Theo lịch", "event": "Khi", "month_day": "Ngày trong tháng", "time": "Giờ", "when": "Điều kiện", "required": "Bắt buộc", "input": "Đầu vào",
    "people": "Người trong bảng", "key": "Khóa", "ai": "Khi gửi AI", "person": "Người", "part": "Loại thông tin",
    "eq": "bằng", "ne": "khác", "gt": "lớn hơn", "gte": "từ", "lt": "nhỏ hơn", "lte": "tới", "in": "một trong",
    "unit": "Đơn vị tính", "default": "Mặc định", "min": "Nhỏ nhất", "max": "Lớn nhất", "options": "Các lựa chọn", "apply": "Áp dụng", "second_approval": "Cần người thứ hai xác nhận", "per_org_unit": "Khác nhau theo đơn vị",
    "left": "Bên trái", "right": "Bên phải", "op": "So sánh", "message": "Lời báo", "tool": "Công cụ", "with": "Dữ liệu đưa vào", "on_missing": "Khi thiếu số liệu", "max_age": "Số liệu cũ nhất",
    "add": "Cộng", "subtract": "Trừ", "multiply": "Nhân", "then": "Kết quả", "action": "Xử lý", "levels": "Các cấp duyệt", "at": "Cấp", "values": "Các số", "effective_from": "Có hiệu lực từ", "effective_to": "Hết hiệu lực",
    "source": "Nguồn", "document": "Văn bản", "clause": "Điều khoản", "facts": "Số liệu cần tra", "calc": "Phép tính", "rows": "Dòng", "on_tool": "Chặn ở công cụ", "effect": "Tác dụng", "waiver": "Cho qua", "replaces": "Thay cho", "approvers": "Người duyệt", "uses": "Số lần dùng",
    "expires_after": "Hết hạn sau", "remind_every": "Nhắc lại mỗi", "remind_after": "Nhắc sau", "cases": "Các nhánh", "next": "Bước tiếp", "first": "Bước đầu", "steps": "Bước", "ends": "Kết thúc", "result": "Kết quả", "undo": "Cách hoàn lại", "cancel_by": "Ai hủy được", "on": "Khi",
    "on_blocked": "Khi bị chặn", "return_to": "Trả về", "max_rounds": "Số vòng tối đa", "approved": "Được duyệt", "rejected": "Bị từ chối", "expired": "Hết hạn", "done": "Xong", "review_of": "Kiểm lại bước", "output": "Kết quả trả ra", "as": "Làm với tư cách", "for_each": "Lặp theo", "branches": "Các nhánh song song", "text": "Nội dung",
    "instructions": "Lời dặn", "instruction": "Lời dặn", "skills": "Kỹ năng", "limits": "Giới hạn", "model_profile": "Mức mô hình", "max_steps": "Số bước tối đa", "max_cost_vnd": "Chi phí tối đa (đồng)", "monthly_budget_vnd": "Ngân sách tháng (đồng)", "over_budget": "Khi vượt ngân sách",
    "conversation_retention_days": "Giữ hội thoại (ngày)", "call_log_retention_days": "Giữ nhật ký gọi AI (ngày)",
    "filters": "Bộ lọc", "blocks": "Khối", "methods": "Nút", "show": "Hiển thị", "title": "Tiêu đề", "format": "Kiểu số", "total": "Cộng tổng", "columns": "Cột", "value": "Số chính", "target": "Chỉ tiêu", "compare_to": "So với", "group_by": "Nhóm theo", "search_first": "Gõ tìm mới hiện",
    "shape": "Kiểu biểu đồ", "x": "Trục ngang", "series": "Dãy số", "limit_line": "Đường mức", "sources": "Nguồn", "match": "Ghép theo", "tolerance": "Lệch cho phép", "left_label": "Tên bên trái", "right_label": "Tên bên phải", "status": "Trạng thái", "row": "Hàng", "due": "Hạn", "column": "Cột", "column_order": "Thứ tự cột",
    "submit": "Nút gửi", "inputs": "Ô nhập", "run": "Làm gì", "confirm": "Câu hỏi lại", "direct_reason": "Lý do gọi thẳng", "ask_agent": "Hỏi AI", "open_view_id": "Mở màn hình", "export": "Tải bảng tính", "params": "Tham số", "expect": "Kết quả mong đợi", "answers": "Câu trả lời", "outcome": "Kết cục",
    "discount": "Chiết khấu", "order_value": "Giá trị đơn", "amount": "Số tiền", "customer_id": "Khách", "order_id": "Đơn", "product_id": "Mặt hàng", "quantity": "Số lượng", "date": "Ngày",
}
VALUES = {
    "read": "xem", "write": "xem và ghi", "allow": "cho phép", "deny": "cấm", "person": "người làm", "agent_draft": "AI soạn, người xác nhận", "agent": "AI tự làm", "live": "đọc trực tiếp", "synced": "chép về", "token": "thay bằng mã", "scan": "tìm rồi thay", "dynamic": "bảng quyết định", "hard": "quy tắc chặn", "hide": "giấu",
    "vietnam": "Việt Nam", "abroad": "nước ngoài", "unknown": "chưa rõ", "group": "mọi công ty", "company": "công ty", "branch": "chi nhánh", "unit": "đơn vị", "department": "phòng ban", "own": "hồ sơ của mình", "small": "nhỏ", "half": "nửa trang", "full": "cả trang",
    "auto": "tự cho qua", "approve": "xin duyệt", "reject": "từ chối", "block": "chặn", "require_approval": "xin duyệt", "delay_24h": "đợi 24 giờ", "immediately": "ngay", "on_start": "cho hồ sơ mới", "strong": "mạnh", "fast": "nhanh", "default": "mặc định", "stop": "dừng", "warn": "nhắc",
    "money": "tiền", "number": "số", "percent": "phần trăm", "date": "ngày", "text": "chữ", "this_week": "tuần này", "this_month": "tháng này", "this_quarter": "quý này", "last_month": "tháng trước", "last_week": "tuần trước", "this_year": "năm nay", "today": "hôm nay",
}
WRITTEN = {"name", "label", "description", "message", "title", "group", "instructions", "instruction", "document", "clause", "text", "code", "table", "field", "ask_agent", "confirm"}  # chữ người khai tự viết, để nguyên


@dataclass(frozen=True)
class Detail:
    where: str
    before: str | None  # None là trước đây chưa có
    after: str | None  # None là bỏ đi


@dataclass(frozen=True)
class Change:
    section: str
    name: str  # tên người đọc nhận ra; trống khi cả phần là một mục
    kind: Literal["added", "changed", "removed"]
    details: tuple[Detail, ...] = field(default=(), compare=False)
    more: int = field(default=0, compare=False)  # số chỗ đổi nữa không liệt kê


def changes(old: dict, new: dict, full: bool = False) -> list[Change]:
    """Mỗi mục đổi một dòng, theo thứ tự các phần trong bản mới. Vị trí hình vẽ không tính là đổi.

    `full`: kể hết từng ô, kể cả ô của mục mới thêm và chữ dài. Dùng khi người đọc chưa biết nội dung, vì không phải họ viết."""
    out, names = [], {**_names(old), **_names(new)}
    for section in dict.fromkeys([*new, *old]):
        if section in IGNORED:
            continue
        if section in SINGLE:
            before, after = ({"": d[section]} if section in d else {} for d in (old, new))
        else:
            before, after = old.get(section, {}), new.get(section, {})
        for key in dict.fromkeys([*after, *before]):
            if key not in before:
                found = tuple(_walk({}, after[key], (), names, "", True)) if full else ()
                out.append(Change(section, _name(key, after[key]), "added", found))
            elif key not in after:
                out.append(Change(section, _name(key, before[key]), "removed"))
            elif before[key] != after[key]:
                found = list(_walk(before[key], after[key], (), names, "", full))
                shown = len(found) if full else MAX_DETAILS
                out.append(Change(section, _name(key, after[key]), "changed", tuple(found[:shown]), max(len(found) - shown, 0)))
    return out


def _name(key: str, item: object) -> str:
    if not key or not isinstance(item, dict):
        return key
    return next((x for n in ("name", "label", "message", "code") if (x := item.get(n)) and isinstance(x, str)), key)


def _names(doc: dict) -> dict[str, str]:
    """Định danh → tên BA đã đặt, để không hiện định danh ra ngoài."""
    out = {t: x["label"] for t, x in load_catalog().tools.items()}
    for section, items in doc.items():
        if section in IGNORED or section in SINGLE or not isinstance(items, dict):
            continue
        for key, item in items.items():
            out[key] = _name(key, item)
            if section == "params":
                out[f"$params.{key}"] = out[key]
            if isinstance(item, dict):
                for inner in ("duties", "external_roles"):
                    out.update({k: _name(k, x) for k, x in item.get(inner, {}).items()})
    return out


def _walk(old: Any, new: Any, path: tuple[str, ...], names: dict[str, str], key: str, full: bool = False):
    if full and old is None and new and (isinstance(new, dict) or isinstance(new, list) and any(isinstance(x, (dict, list)) for x in new)):
        old = type(new)()
    deep = isinstance(old, list) and isinstance(new, list) and any(isinstance(x, (dict, list)) for x in [*new, *old])
    if isinstance(old, dict) and isinstance(new, dict):
        for k in dict.fromkeys([*new, *old]):
            if old.get(k) != new.get(k) or (k in old) != (k in new):
                item = new.get(k, old.get(k))
                yield from _walk(old.get(k), new.get(k), (*path, _label(k, item, names)), names, k, full)
    elif deep and (full or len(old) == len(new)):
        for i, (a, b) in enumerate(zip_longest(old, new), 1):
            if a != b:
                yield from _walk(a, b, (*path, f"thứ {i}"), names, key, full)
    else:
        yield Detail(" › ".join(path), _say(old, names, key, full), _say(new, names, key, full))


def _label(key: str, item: Any, names: dict[str, str]) -> str:
    own = _name(key, item)
    return names.get(key) or (own if own != key else FIELDS.get(key, key))


def _say(value: Any, names: dict[str, str], key: str, full: bool = False) -> str | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return "có" if value else "không"
    if isinstance(value, (int, float)):
        return f"{value:,}".replace(",", " ").replace(".", ",").replace(" ", ".")
    if isinstance(value, str):
        text = value if key in WRITTEN else names.get(value) or VALUES.get(value, value)
        return text if full or len(text) <= 200 else text[:200] + "…"
    if isinstance(value, list):
        return ", ".join(_say(x, names, key) or "" for x in value) if value and not any(isinstance(x, (dict, list)) for x in value) else f"{len(value)} mục"
    if own := next((x for n in ("name", "label") if (x := value.get(n)) and isinstance(x, str)), None):
        return own
    if not value:
        return "có"
    if len(value) <= 4 and not any(isinstance(x, (dict, list)) for x in value.values()):
        return ", ".join(f"{_label(k, x, names)}: {_say(x, names, k)}" for k, x in value.items())
    return f"{len(value)} mục"
