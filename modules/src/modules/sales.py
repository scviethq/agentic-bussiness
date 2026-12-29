"""Bán hàng. Tiền tính bằng Decimal, chỉ làm tròn một lần ở kết quả cuối."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal

from .base import Read, ReadTool, ToolRefused, WriteTool, matches

PRODUCT = "product"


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


TOOLS: dict[str, ReadTool | WriteTool] = {
    "sales.price_list": _price_list,
    "sales.quote_order": _quote,
    "sales.open_order_value": _open_order_value,
    "sales.create_order": WriteTool(_new_order, lambda made: {"order_id": made["order_id"]}),
    "sales.cancel_order": WriteTool(lambda read, args: {"order_id": args["order_id"], "reason": args.get("reason")}, lambda made: {}),
}
