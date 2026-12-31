"""Kế toán."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, timedelta

from .base import Read, ReadTool, ToolRefused, WriteTool, day, names, now, period
from .pairs import pair


def _customer_debt(read: Read, args: dict) -> dict:
    """Không có dòng công nợ nào thì trả trống, không trả 0: quy tắc nợ phải biết là thiếu số liệu."""
    rows = read("receivable", customer_id=args["customer_id"])
    if not rows or any(r.get("amount") is None for r in rows):
        return {"amount": None, "credit_limit": None}
    limits = {r["credit_limit"] for r in rows if r.get("credit_limit") is not None}  # hai hạn mức khác nhau thì không đoán
    return {"amount": sum(r["amount"] for r in rows), "credit_limit": limits.pop() if len(limits) == 1 else None}


AGES = ((0, "Chưa đến hạn"), (30, "1–30 ngày"), (60, "31–60 ngày"), (90, "61–90 ngày"), (float("inf"), "Trên 90 ngày"))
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


# ---- sổ cái. Số tiền ghi nợ trừ có, nên doanh thu là số âm.

LINES = (("Doanh thu bán hàng", ("511",)), ("Các khoản giảm trừ", ("521",)), ("Giá vốn hàng bán", ("632",)), ("Doanh thu tài chính", ("515",)), ("Chi phí tài chính", ("635",)),
         ("Chi phí bán hàng", ("641",)), ("Chi phí quản lý doanh nghiệp", ("642",)), ("Thu nhập khác", ("711",)), ("Chi phí khác", ("811",)), ("Thuế thu nhập doanh nghiệp", ("821",)))
INCOME = ("511", "521", "515", "711")  # 521 làm giảm doanh thu
COST = ("632", "635", "641", "642", "811", "821")


def _earned(rows: Iterable[dict], accounts: tuple[str, ...]) -> int | float:
    """Phần làm tăng lãi của các tài khoản này; chi phí ra số âm."""
    return -sum(r["amount"] for r in rows if str(r.get("account") or "").strip().startswith(accounts))


def _ledger(read: Read, args: dict, first: date, last: date) -> list[dict]:
    if args.get("org_unit_id"):
        raise ToolRefused("Sổ cái chưa chia theo từng công ty. Hãy chọn Tất cả")
    return [r for r in read("ledger", booked_at=(first.isoformat(), last.isoformat())) if r.get("amount") is not None]


def _span(args: dict) -> tuple[date, date]:
    days = period(args)
    if days is None:
        raise ToolRefused("Hãy chọn kỳ cần xem")
    return day(days[0]), day(days[1])


def _month(d: date, by: int = 0) -> date:
    n = d.year * 12 + d.month - 1 + by
    return date(n // 12, n % 12 + 1, 1)


def _before(first: date, last: date) -> tuple[date, date]:
    """Kỳ liền trước: trọn tháng thì lùi trọn tháng, còn lại thì lùi đúng số ngày."""
    if first.day == 1 and (last + timedelta(days=1)).day == 1:
        months = (last.year - first.year) * 12 + last.month - first.month + 1
        return _month(first, -months), first - timedelta(days=1)
    return first - (last - first) - timedelta(days=1), first - timedelta(days=1)


def _profit_by_month(read: Read, args: dict) -> list[dict]:
    first, last = _span(args)
    rows, out, at = _ledger(read, args, first, last), [], _month(first)
    while at <= last and (at <= now().date() or not out):  # tháng chưa tới thì chưa có gì để vẽ
        mine = [r for r in rows if _month(day(r["booked_at"])) == at]
        out.append({"month": at.isoformat(), "revenue": _earned(mine, INCOME), "cost": -_earned(mine, COST)})
        at = _month(at, 1)
    return out


def _income_statement(read: Read, args: dict) -> list[dict]:
    first, last = _span(args)
    now_rows, old_rows = _ledger(read, args, first, last), _ledger(read, args, *_before(first, last))
    row = lambda line, accounts, sign=1: {"line": line, "this_period": sign * _earned(now_rows, accounts), "last_period": sign * _earned(old_rows, accounts)}
    named = {line: row(line, accounts, 1 if accounts[0] in ("511", "515", "711") else -1) for line, accounts in LINES}
    return [named["Doanh thu bán hàng"], named["Các khoản giảm trừ"], named["Giá vốn hàng bán"], row("Lợi nhuận gộp", ("511", "521", "632")),
            *(named[k] for k in ("Doanh thu tài chính", "Chi phí tài chính", "Chi phí bán hàng", "Chi phí quản lý doanh nghiệp", "Thu nhập khác", "Chi phí khác")),
            row("Lợi nhuận trước thuế", ("511", "521", "632", "515", "635", "641", "642", "711", "811")), named["Thuế thu nhập doanh nghiệp"],
            row("Lợi nhuận sau thuế", INCOME + COST)]


# ---- tiền về ngân hàng và phiếu thu


def _incoming(read: Read, args: dict) -> list[dict]:
    first, last = _span(args)
    return [r for r in read("bank_line", booked_at=(first.isoformat(), last.isoformat())) if (r.get("amount") or 0) > 0]


def _receipts(read: Read, args: dict) -> list[dict]:
    first, last = _span(args)
    return read("receipt", booked_at=(first.isoformat(), last.isoformat()))


def _list_bank_lines(read: Read, args: dict) -> list[dict]:
    return [{k: r.get(k) for k in ("id", "reference", "amount", "booked_at")} for r in _incoming(read, args)]


def _list_receipts(read: Read, args: dict) -> list[dict]:
    return [{k: r.get(k) for k in ("id", "receipt_code", "amount")} for r in _receipts(read, args)]


def _match_difference_by_day(read: Read, args: dict) -> list[dict]:
    """Dòng chưa ghép được tính cả số tiền, ghép được mà lệch thì tính phần lệch. Xếp vào ngày tiền về, không có thì ngày của phiếu."""
    first, last = _span(args)
    total = {first + timedelta(days=n): 0 for n in range((last - first).days + 1)}
    for r in pair(_incoming(read, args), _receipts(read, args), [("reference", "receipt_code")]):
        a, b = r["left"], r["right"]
        total[day((a or b)["booked_at"])] += abs(((a or {}).get("amount") or 0) - ((b or {}).get("amount") or 0))
    return [{"day": d.isoformat(), "difference": v} for d, v in total.items()]


TOOLS: dict[str, ReadTool | WriteTool] = {
    "accounting.profit_by_month": _profit_by_month,
    "accounting.income_statement": _income_statement,
    "accounting.list_bank_lines": _list_bank_lines,
    "accounting.list_receipts": _list_receipts,
    "accounting.match_difference_by_day": _match_difference_by_day,
    "accounting.customer_debt": _customer_debt,
    "accounting.receivable_summary": _receivable_summary,
    "accounting.receivable_by_age": _receivable_by_age,
    "accounting.list_receivables": _list_receivables,
    "accounting.issue_einvoice": WriteTool(lambda read, args: {"order_id": args["order_id"]}, lambda made: {"invoice_no": made["invoice_no"]}),
}
