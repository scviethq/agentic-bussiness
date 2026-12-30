"""Số liệu mẫu cho tài khoản thử: đủ mọi loại màn hình cần, chỉ đọc, không chạm phần mềm nào của doanh nghiệp.

Tính ra từ ngày hôm nay nên lúc nào mở cũng có việc của tuần này; mở lại trong ngày thì vẫn đúng các số đó.
`SampleAdapter` ghi thêm được, để người tập lên đơn rồi thấy đơn của mình.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import date, datetime, time, timedelta
from random import Random

import sqlalchemy as sa

from .base import LOCAL, equals, narrow
from .fake import FakeAdapter

CUSTOMERS = ["Đại lý Hòa Bình", "Đại lý Thành Công", "Cửa hàng Bình An", "Đại lý Tân Tiến", "Nhà phân phối Miền Đông", "Đại lý Phú Quý",
             "Cửa hàng Minh Tâm", "Đại lý Hưng Thịnh", "Cửa hàng Lộc Phát", "Đại lý An Khang", "Nhà phân phối Sông Hậu", "Đại lý Đại Lợi"]
PRODUCTS = [("Hàng mẫu A", 450_000), ("Hàng mẫu B", 1_200_000), ("Hàng mẫu C", 2_800_000), ("Hàng mẫu D", 760_000),
            ("Hàng mẫu E", 3_500_000), ("Hàng mẫu F", 95_000), ("Hàng mẫu G", 1_850_000), ("Hàng mẫu H", 640_000)]
BACK, AHEAD = 100, 21  # số ngày trước và sau hôm nay có số liệu
OVER_LIMIT = 8  # khách luôn vượt hạn mức nợ, để người tập thấy một đơn phải xin giám đốc cho qua


class DemoAdapter:
    can_find_by_key = False

    def refuses_to_write(self, entity: str, by: str | None = None) -> str | None:
        return "Số liệu mẫu này chỉ đọc được"

    def __init__(self, people: Iterable[str], at: datetime | None = None):
        self.people, self.at = sorted(people), at or datetime.now(LOCAL)

    def read(self, entity: str, **where) -> list[dict]:
        make = getattr(self, f"_{entity}", None)
        same = equals(where)
        rows = make() if make else []
        return narrow((r for r in rows if all(r.get(k) == v for k, v in same.items())), where)

    def write(self, entity: str, op: str, data: dict, *, key: str, by: str | None) -> dict:
        raise NotImplementedError("số liệu mẫu chỉ đọc")

    def find_by_key(self, entity: str, key: str) -> dict | None:
        raise NotImplementedError("số liệu mẫu chỉ đọc")

    # ---- từng loại dữ liệu

    def _customer(self) -> list[dict]:
        return [{"customer_id": f"KH-{i:02d}", "name": name} for i, name in enumerate(CUSTOMERS, 1)]

    def _product(self) -> list[dict]:
        return [{"product_id": f"SP-{i:02d}", "product_code": f"MAU-{i:02d}", "product_name": name, "price": price, "floor_price": price * 9 // 10}
                for i, (name, price) in enumerate(PRODUCTS, 1)]

    def _stock(self) -> list[dict]:
        rng, out = Random("kho"), []
        for i in range(1, len(PRODUCTS) + 1):
            for k, warehouse in enumerate(("Kho chính", "Kho cửa hàng")):
                on_hand = rng.randint(0, 80)
                held = min(on_hand, rng.randint(0, 12))
                soon = (self.at.date() + timedelta(days=rng.randint(2, 15))).isoformat()
                out.append({"product_id": f"SP-{i:02d}", "warehouse_id": warehouse, "on_hand": on_hand, "reserved": held, "available": on_hand - held,
                            "incoming_date": soon if k == 0 and on_hand < 20 else None})
        return out

    def _working_days(self) -> list[date]:
        days = (self.at.date() + timedelta(days=n) for n in range(-BACK, AHEAD + 1))
        return [d for d in days if d.weekday() < 6]

    def _visit(self) -> list[dict]:
        out = []
        for who in self.people:
            for d in self._working_days():
                rng = Random(f"thăm {who} {d}")
                for n, hour in enumerate(sorted(rng.sample((8, 9, 10, 13, 14, 15, 16), rng.randint(1, 3)))):
                    start = datetime.combine(d, time(hour, rng.choice((0, 30))), LOCAL)
                    end = start + timedelta(minutes=45)
                    done = end < self.at and rng.random() < 0.85
                    out.append({"id": f"TH-{d:%m%d}-{n}-{who[:8]}", "customer_id": f"KH-{rng.randint(1, len(CUSTOMERS)):02d}", "owner": who,
                                "start_at": start.isoformat(), "end_at": end.isoformat(), "done_at": end.isoformat() if done else None})
        return out

    def _order(self) -> list[dict]:
        out = []
        for who in self.people:
            for d in self._working_days():
                rng = Random(f"đơn {who} {d}")
                for n in range(rng.choice((0, 1, 1, 2))):
                    at = datetime.combine(d, time(rng.randint(8, 17), rng.randint(0, 59)), LOCAL)
                    if at > self.at:
                        continue
                    customer = rng.randrange(len(CUSTOMERS))
                    net = sum(rng.choice(PRODUCTS)[1] * rng.randint(1, 12) for _ in range(rng.randint(1, 3)))
                    due = d + timedelta(days=rng.randint(2, 6))
                    status = "cancelled" if rng.random() < 0.05 else "done" if due < self.at.date() and rng.random() < 0.95 else "confirmed"
                    code = f"DH-{at:%y%m%d}-{int(rng.random() * 900) + 100}{n}"
                    out.append({"order_id": f"{code}-{who[:8]}", "order_code": code, "customer_id": f"KH-{customer + 1:02d}", "customer_name": CUSTOMERS[customer],
                                "status": status, "revenue": net, "amount": net * 110 // 100, "amount_to_invoice": 0 if status != "confirmed" else net * 110 // 100,
                                "ordered_at": at.isoformat(), "promised_at": due.isoformat(), "seller": who})
        return out

    def _sales_target(self) -> list[dict]:
        months = sorted({d.replace(day=1) for d in self._working_days()})
        return [{"seller": who, "month": m.isoformat(), "amount": Random(f"chỉ tiêu {who}").randint(28, 40) * 10_000_000} for who in self.people for m in months]

    def _receivable(self) -> list[dict]:
        rng, out = Random("nợ"), []
        for i in range(1, len(CUSTOMERS) + 1):
            for _ in range(rng.randint(1, 3)):  # không có dòng nào thì quy tắc nợ coi là thiếu số liệu
                out.append({"customer_id": f"KH-{i:02d}", "amount": rng.randint(3, 90) * 1_000_000, "credit_limit": 20_000_000 if i == OVER_LIMIT else 400_000_000,
                            "due_date": (self.at.date() + timedelta(days=rng.randint(-110, 30))).isoformat()})
        return out


class SampleAdapter(FakeAdapter):
    """Số liệu mẫu cộng những gì tài khoản thử đã ghi. Mọi hệ thống trong bản thiết kế dùng chung một bộ này."""

    def __init__(self, db: sa.Engine, people: Iterable[str]):
        super().__init__(db.execution_options(isolation_level="AUTOCOMMIT"), "mẫu")
        self.demo = DemoAdapter(people)

    def read(self, entity: str, **where) -> list[dict]:
        if entity == "stock":
            return self._stock(where)
        return self.demo.read(entity, **where) + super().read(entity, **where)

    def _stock(self, where: dict) -> list[dict]:
        """Hàng người tập đã giữ được trừ dần từ kho đầu tiên còn hàng."""
        left: dict[str, int | float] = {}
        for r in super().read("reservation"):
            left[r["product_id"]] = left.get(r["product_id"], 0) + r["quantity"]
        out = []
        for row in self.demo.read("stock"):
            taken = min(left.get(row["product_id"], 0), row["available"])
            if taken:
                left[row["product_id"]] -= taken
            out.append({**row, "reserved": row["reserved"] + taken, "available": row["available"] - taken})
        same = equals(where)
        return narrow((r for r in out if all(r.get(k) == v for k, v in same.items())), where)

    def write(self, entity: str, op: str, data: dict, *, key: str, by: str | None) -> dict:
        if entity == "order" and op == "create":  # những gì phần mềm bán hàng thật tự điền
            customer = self.demo.read("customer", customer_id=data["customer_id"])
            data = {**data, "seller": by, "ordered_at": datetime.now(LOCAL).isoformat(timespec="seconds"),
                    "customer_name": customer[0]["name"] if customer else None}
        return super().write(entity, op, data, key=key, by=by)
