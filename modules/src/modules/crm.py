"""Khách hàng."""

from __future__ import annotations

from .base import Read, ReadTool, WriteTool, matches


def _find_customer(read: Read, args: dict) -> list[dict]:
    return [{"customer_id": c["customer_id"], "customer_name": c["name"]} for c in read("customer")
            if matches(args["q"], c["name"], c["customer_id"])]


TOOLS: dict[str, ReadTool | WriteTool] = {"crm.find_customer": _find_customer}
