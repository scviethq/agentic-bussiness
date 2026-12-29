"""Kế toán."""

from __future__ import annotations

from .base import Read, ReadTool, WriteTool


def _customer_debt(read: Read, args: dict) -> dict:
    """Không có dòng công nợ nào thì trả trống, không trả 0: quy tắc nợ phải biết là thiếu số liệu."""
    rows = read("receivable", customer_id=args["customer_id"])
    if not rows or any(r.get("amount") is None for r in rows):
        return {"amount": None, "credit_limit": None}
    return {"amount": sum(r["amount"] for r in rows),
            "credit_limit": next((r["credit_limit"] for r in rows if r.get("credit_limit") is not None), None)}


TOOLS: dict[str, ReadTool | WriteTool] = {
    "accounting.customer_debt": _customer_debt,
    "accounting.issue_einvoice": WriteTool(lambda read, args: {"order_id": args["order_id"]}, lambda made: {"invoice_no": made["invoice_no"]}),
}
