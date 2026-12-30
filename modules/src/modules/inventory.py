"""Kho."""

from __future__ import annotations

from .base import NoWrite, Read, ReadTool, WriteTool, matches


def _check_stock(read: Read, args: dict) -> list[dict]:
    products = {p["product_id"]: p for p in read("product", product_id=args.get("product_id"))
                if matches(args.get("q"), p.get("product_name"), p.get("product_code"))}
    return [{"product_id": s["product_id"], "product_code": p.get("product_code"), "product_name": p.get("product_name"),
             "reserved": s.get("reserved"), "available": s.get("available"), "incoming_date": s.get("incoming_date"), "warehouse": s.get("warehouse_id")}
            for s in read("stock", product_id=args.get("product_id")) if (p := products.get(s["product_id"]))]


def _reserve(read: Read, args: dict) -> dict | NoWrite:
    # Có phần mềm tự giữ hàng ngay khi xác nhận đơn. Lúc đó tồn đã trừ rồi, so tiếp với tồn sẽ báo thiếu oan.
    if sum(r.get("quantity") or 0 for r in read("reservation", order_id=args["order_id"], product_id=args["product_id"])) >= args["quantity"]:
        return NoWrite({"reserved": True})
    available = sum(s.get("available") or 0 for s in read("stock", product_id=args["product_id"]))
    if available < args["quantity"]:
        return NoWrite({"reserved": False})
    return {k: args[k] for k in ("order_id", "product_id", "quantity")}


TOOLS: dict[str, ReadTool | WriteTool] = {
    "inventory.check_stock": _check_stock,
    "inventory.reserve": WriteTool(_reserve, lambda made: {"reserved": True}),
    "inventory.release": WriteTool(lambda read, args: {k: args[k] for k in ("order_id", "product_id") if args.get(k)}, lambda made: {}),
}
