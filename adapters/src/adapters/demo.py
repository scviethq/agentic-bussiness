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
MACHINES = ("Máy dập 1", "Máy hàn 2", "Máy sơn 3", "Máy dập 4")
BACK, AHEAD = 100, 21  # số ngày trước và sau hôm nay có số liệu
CHANGEABLE = {"work_order"}  # dòng mẫu mà người tập sửa được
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

    def _ledger(self) -> list[dict]:
        """Hai năm, mỗi tháng một dòng cho một tài khoản. Nợ trừ có, nên doanh thu là số âm."""
        out, today = [], self.at.date()
        for back in range(24):
            n = today.year * 12 + today.month - 1 - back
            rng, first = Random(f"sổ {n}"), date(n // 12, n % 12 + 1, 1)
            sold = rng.randint(2_400, 3_600) * 1_000_000
            if back == 0:  # tháng này mới đi được một phần
                sold = sold * today.day // 31
            share = {"5111": -100, "5211": 1, "5151": -0.4, "632": rng.randint(66, 72), "635": 1.2, "641": rng.randint(8, 11), "642": rng.randint(6, 8)}
            out += [{"account": a, "amount": int(sold * p / 100), "booked_at": min(first + timedelta(days=27), today).isoformat()} for a, p in share.items()]
        return out

    def _takings(self) -> list[dict]:
        """Các khoản khách trả. Phần lớn khớp, còn lại thiếu phiếu, thiếu tiền hoặc lệch số."""
        out = []
        for d in self._working_days():
            rng = Random(f"thu {d}")
            for n in range(rng.randint(1, 4) if d <= self.at.date() else 0):
                kind, amount = rng.choice(("đủ",) * 8 + ("thiếu phiếu", "thiếu tiền", "lệch")), rng.randint(4, 120) * 500_000
                out.append({"code": f"PT-{d:%y%m%d}-{n + 1}", "day": d.isoformat(), "kind": kind, "amount": amount, "customer_id": f"KH-{rng.randint(1, len(CUSTOMERS)):02d}"})
        return out

    def _bank_line(self) -> list[dict]:
        return [{"id": f"GD-{t['code'][3:]}", "reference": t["code"] if t["kind"] != "thiếu phiếu" else "CHUYEN TIEN HANG", "amount": t["amount"] - (200_000 if t["kind"] == "lệch" else 0), "booked_at": t["day"]}
                for t in self._takings() if t["kind"] != "thiếu tiền"]

    def _receipt(self) -> list[dict]:
        return [{"id": t["code"], "receipt_code": t["code"], "customer_id": t["customer_id"], "amount": t["amount"], "booked_at": t["day"]} for t in self._takings() if t["kind"] != "thiếu phiếu"]

    def _work_order(self) -> list[dict]:
        """Mỗi máy làm nối tiếp trong giờ làm việc. Có lệnh trễ hẹn để người tập thấy cảnh báo."""
        out, days = [], self._working_days()
        for m, machine in enumerate(MACHINES):
            for n in range(0, len(days), 2):
                rng = Random(f"lệnh {machine} {days[n]}")
                start = datetime.combine(days[n], time(rng.choice((7, 8, 9))), LOCAL)
                end = datetime.combine(days[min(n + rng.randint(0, 1), len(days) - 1)], time(rng.choice((14, 16, 17))), LOCAL)
                state = "waiting" if start > self.at else "running" if end > self.at else rng.choice(("checking", "done", "done", "done")) if (self.at - end).days < 4 else "done"
                out.append({"id": f"LSX-{m + 1}{days[n]:%y%m%d}", "job_code": f"LSX-{m + 1}{days[n]:%m%d}", "product_name": rng.choice(PRODUCTS)[0], "machine_name": machine, "machine_options": "Máy dập 1, Máy dập 4" if "dập" in machine else None,
                            "planned_start": start.isoformat(), "planned_end": end.isoformat(), "status": state, "due_date": (end.date() + timedelta(days=rng.choice((-1, 1, 2, 3, 5)))).isoformat()})
        return out

    def _machine(self) -> list[dict]:
        return [{"name": name, "shift_start": "07:00", "hours_per_day": 10} for name in MACHINES]


class SampleAdapter(FakeAdapter):
    """Số liệu mẫu cộng những gì tài khoản thử đã ghi. Mọi hệ thống trong bản thiết kế dùng chung một bộ này."""

    def __init__(self, db: sa.Engine, people: Iterable[str]):
        super().__init__(db.execution_options(isolation_level="AUTOCOMMIT"), "mẫu")
        self.demo = DemoAdapter(people)

    def read(self, entity: str, **where) -> list[dict]:
        if entity == "stock":
            return self._stock(where)
        if entity in CHANGEABLE:
            changed = {r["id"]: r for r in super().read(entity)}
            rows = [changed.get(r["id"], r) for r in self.demo.read(entity)]
            return narrow((r for r in rows if all(r.get(k) == v for k, v in equals(where).items())), where)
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
        if op == "update" and not super().read(entity, id=data["id"]):  # lần đầu sửa một dòng mẫu: chép nó ra để sửa
            self.seed(entity, self.demo.read(entity, id=data["id"]))
        return super().write(entity, op, data, key=key, by=by)
