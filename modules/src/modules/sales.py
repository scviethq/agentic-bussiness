"""Bán hàng. Tiền tính bằng Decimal, chỉ làm tròn một lần ở kết quả cuối."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal

from .base import Read, ReadTool, ToolRefused, WriteTool, day, matches, month, names, now, period

PRODUCT = "product"
CANCELLED = {"cancelled", "cancel", "hủy", "đã hủy", "huỷ", "đã huỷ"}
NOT_SOLD = CANCELLED | {"draft", "sent", "nháp", "báo giá"}
CLOSED = CANCELLED | {"done", "delivered", "đã giao", "hoàn thành"}


def _is_number(x: object) -> bool:
    return isinstance(x, (int, float)) and not isinstance(x, bool)


def _quote(read: Read, args: dict) -> dict:
    items, discount = args["items"], args.get("discount") or 0
    if not items:
        raise ToolRefused("Đơn chưa có mặt hàng nào")
    if not _is_number(discount) or not 0 <= discount <= 100:
        raise ToolRefused(f"Chiết khấu phải từ 0 đến 100, đang là {discount}")
    keep = 1 - Decimal(str(discount)) / 100
    total, below = Decimal(0), False
    for i, line in enumerate(items, 1):
        if not isinstance(line, dict) or not line.get("product_id"):
            raise ToolRefused(f"Dòng {i} chưa có mã hàng")
        code, quantity = line["product_id"], line.get("quantity")
        if not _is_number(quantity) or quantity <= 0:
            raise ToolRefused(f"Dòng {i} ({code}): số lượng phải lớn hơn 0")
        found = read(PRODUCT, product_id=code)
        if not found or found[0].get("price") is None:
            raise ToolRefused(f"Dòng {i}: không có mặt hàng {code} trong bảng giá")
        unit = Decimal(str(found[0]["price"])) * keep
        floor = found[0].get("floor_price")
        below = below or floor is not None and unit < Decimal(str(floor))
        total += unit * Decimal(str(quantity))
    return {"total": int(total.quantize(Decimal(1), ROUND_HALF_UP)), "below_floor": below}


def _price_list(read: Read, args: dict) -> list[dict]:
    rows = read(PRODUCT, product_id=args.get("product_id"))
    return [{"product_id": r["product_id"], "price": r["price"]} for r in rows if matches(args.get("q"), r.get("product_name"), r.get("product_code"))]


def _open_order_value(read: Read, args: dict) -> dict:
    rows = read("order", customer_id=args["customer_id"])
    return {"amount": sum(r["amount_to_invoice"] for r in rows
                          if r["status"] != "cancelled" and r["order_id"] != args.get("exclude_order_id"))}


def _new_order(read: Read, args: dict) -> dict:
    return {"customer_id": args["customer_id"], "items": args["items"], "discount": args.get("discount") or 0,
            "note": args.get("note"), "status": "confirmed", "amount": _quote(read, args)["total"]}


def _state(order: dict) -> str:
    return (order.get("status") or "").strip().casefold()


def _list_orders(read: Read, args: dict) -> list[dict]:
    rows, today = read("order", ordered_at=period(args)), now().date()
    if args.get("late_only"):
        rows = [r for r in rows if (due := day(r.get("promised_at"))) and due < today and _state(r) not in CLOSED]
    known = names(read, {r["customer_id"] for r in rows if r.get("customer_id") and not r.get("customer_name")})
    keep = ("order_id", "amount", "ordered_at", "promised_at", "status")
    return sorted(({**{k: r.get(k) for k in keep}, "order_code": r.get("order_code") or r["order_id"], "customer_name": r.get("customer_name") or known.get(r.get("customer_id")) or r.get("customer_id")}
                   for r in rows), key=lambda r: (r["ordered_at"] or "", str(r["order_id"])), reverse=True)


def _sold(read: Read, first: date, last: date) -> list[dict]:
    return [r for r in read("order", ordered_at=(first.isoformat(), last.isoformat())) if _state(r) not in NOT_SOLD]


def _worth(order: dict) -> int | float:
    """Doanh số tính trước thuế; nguồn không tách thuế thì lấy giá trị đơn."""
    return next((order[k] for k in ("revenue", "amount") if order.get(k) is not None), 0)


def _target(read: Read, first: date, last: date) -> int | float | None:
    """None là chưa có chỉ tiêu, kể cả khi chưa nối được nơi giữ chỉ tiêu: doanh số vẫn phải xem được."""
    try:
        found = read("sales_target", month=(first.isoformat(), last.isoformat()))
    except ToolRefused:
        return None
    rows = [r["amount"] for r in found if r.get("amount") is not None]
    return sum(rows) if rows else None


def _kpi_progress(read: Read, args: dict) -> dict:
    if args.get("metric") not in (None, "revenue"):
        raise ToolRefused(f"Chưa tính được chỉ tiêu “{args['metric']}”, hiện mới có doanh số")
    first, last = month(args)
    return {"actual": sum(_worth(r) for r in _sold(read, first, last)), "target": _target(read, first, last)}


def _kpi_by_week(read: Read, args: dict) -> list[dict]:
    """Tuần từ thứ Hai. Chỉ tiêu tuần là phần của tháng chia theo số ngày của tuần đó nằm trong tháng."""
    first, last = month(args)
    target, orders, out, start = _target(read, first, last), _sold(read, first, last), [], first
    while start <= last:
        end = min(start + timedelta(days=6 - start.weekday()), last)
        share = None if target is None else round(target * ((end - start).days + 1) / last.day)
        out.append({"week": start.isoformat(), "actual": sum(_worth(r) for r in orders if start <= day(r["ordered_at"]) <= end), "target": share})
        start = end + timedelta(days=1)
    return out


TOOLS: dict[str, ReadTool | WriteTool] = {
    "sales.price_list": _price_list,
    "sales.list_orders": _list_orders,
    "sales.kpi_progress": _kpi_progress,
    "sales.kpi_by_week": _kpi_by_week,
    "sales.quote_order": _quote,
    "sales.open_order_value": _open_order_value,
    "sales.create_order": WriteTool(_new_order, lambda made: {"order_id": made["order_id"]}),
    "sales.cancel_order": WriteTool(lambda read, args: {"order_id": args["order_id"], "reason": args.get("reason")}, lambda made: {}),
}
