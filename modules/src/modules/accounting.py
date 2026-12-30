"""Kế toán."""

from __future__ import annotations

from .base import Read, ReadTool, WriteTool, day, names, now


def _customer_debt(read: Read, args: dict) -> dict:
    """Không có dòng công nợ nào thì trả trống, không trả 0: quy tắc nợ phải biết là thiếu số liệu."""
    rows = read("receivable", customer_id=args["customer_id"])
    if not rows or any(r.get("amount") is None for r in rows):
        return {"amount": None, "credit_limit": None}
    limits = {r["credit_limit"] for r in rows if r.get("credit_limit") is not None}  # hai hạn mức khác nhau thì không đoán
    return {"amount": sum(r["amount"] for r in rows), "credit_limit": limits.pop() if len(limits) == 1 else None}


AGES = ((0, "Chưa đến hạn"), (30, "Quá 1–30 ngày"), (60, "Quá 31–60 ngày"), (90, "Quá 61–90 ngày"), (float("inf"), "Quá trên 90 ngày"))
NO_DUE_DATE = "Không ghi hạn"


def _owed(read: Read) -> list[tuple[dict, int | None]]:
    """(dòng công nợ, số ngày quá hạn). None là không biết hạn, 0 là chưa đến hạn."""
    today = now().date()
    return [(r, None if (due := day(r.get("due_date"))) is None else max((today - due).days, 0)) for r in read("receivable") if r.get("amount")]


def _receivable_summary(read: Read, args: dict) -> dict:
    # Nguồn chỉ cho số nợ lúc này, nên chưa nói được tuần trước là bao nhiêu.
    return {"overdue_amount": sum(r["amount"] for r, late in _owed(read) if late), "overdue_last_week": None}


def _receivable_by_age(read: Read, args: dict) -> list[dict]:
    total = {name: 0 for _, name in AGES}
    for r, late in _owed(read):
        name = NO_DUE_DATE if late is None else next(n for top, n in AGES if late <= top)
        total[name] = total.get(name, 0) + r["amount"]
    return [{"bucket": k, "amount": v} for k, v in total.items()]


def _list_receivables(read: Read, args: dict) -> list[dict]:
    found: dict[str, dict] = {}
    for r, late in _owed(read):
        if args.get("overdue_only") and not late:
            continue
        one = found.setdefault(r["customer_id"], {"customer_id": r["customer_id"], "amount": 0, "overdue_days": None})
        one["amount"] += r["amount"]
        if late is not None:
            one["overdue_days"] = max(late, one["overdue_days"] or 0)
    known = names(read, set(found))
    return sorted(({**r, "customer_name": known.get(k) or k} for k, r in found.items()), key=lambda r: (-(r["overdue_days"] or 0), -r["amount"]))


TOOLS: dict[str, ReadTool | WriteTool] = {
    "accounting.customer_debt": _customer_debt,
    "accounting.receivable_summary": _receivable_summary,
    "accounting.receivable_by_age": _receivable_by_age,
    "accounting.list_receivables": _list_receivables,
    "accounting.issue_einvoice": WriteTool(lambda read, args: {"order_id": args["order_id"]}, lambda made: {"invoice_no": made["invoice_no"]}),
}
