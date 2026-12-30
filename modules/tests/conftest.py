import pytest
from adapters.base import equals, narrow

from modules import TOOLS, NoWrite, WriteTool

DATA = {
    "product": [
        {"product_id": "SP-1", "product_code": "B1", "product_name": "Máy bơm 1", "price": 333_333, "floor_price": 320_000},
        {"product_id": "SP-2", "product_code": "B2", "product_name": "Máy bơm 2", "price": 1_000_000, "floor_price": None},
    ],
    "stock": [{"product_id": "SP-1", "warehouse_id": "K1", "available": 2, "reserved": 0, "incoming_date": None},
              {"product_id": "SP-1", "warehouse_id": "K2", "available": 3, "reserved": 1, "incoming_date": None}],
    "order": [
        {"order_id": "DH-1", "customer_id": "KH-1", "status": "confirmed", "amount": 100, "amount_to_invoice": 100, "ordered_at": "2026-12-15T08:00:00+07:00"},
        {"order_id": "DH-2", "customer_id": "KH-1", "status": "invoiced", "amount": 200, "amount_to_invoice": 0},
        {"order_id": "DH-3", "customer_id": "KH-1", "status": "cancelled", "amount": 400, "amount_to_invoice": 400},
        {"order_id": "DH-4", "customer_id": "KH-1", "status": "confirmed", "amount": 800, "amount_to_invoice": 800},
        {"order_id": "DH-5", "customer_id": "KH-2", "status": "confirmed", "amount": 1600, "amount_to_invoice": 1600},
    ],
    "receivable": [{"customer_id": "KH-1", "amount": 30, "credit_limit": 1000}, {"customer_id": "KH-1", "amount": 20, "credit_limit": 1000}],
    "visit": [{"id": "T-1", "customer_id": "KH-1", "start_at": "2026-12-30T08:00:00+07:00"}],
    "bank_line": [{"id": "G1", "reference": "PT-1", "amount": 100, "booked_at": "2026-12-15"}],
    "receipt": [{"id": "PT-1", "receipt_code": "PT-1", "amount": 100, "booked_at": "2026-12-15"}],
    "work_order": [{"id": "L1", "planned_start": "2026-12-15T08:00:00+07:00", "planned_end": "2026-12-15T10:00:00+07:00"}],
    "customer": [{"customer_id": "KH-1", "name": "Đại lý Bình Minh"}, {"customer_id": "KH-2", "name": "Đại lý Hoàng Hà"}],
}


def read(entity: str, **where) -> list[dict]:
    return narrow([r for r in DATA.get(entity, []) if all(r.get(k) == v for k, v in equals(where).items())], where)


@pytest.fixture
def ask():
    """Chạy một tool: tool đọc trả kết quả, tool ghi trả thứ sẽ ghi hoặc câu trả lời khi không ghi."""

    def run(name: str, **args):
        tool = TOOLS[name]
        if not isinstance(tool, WriteTool):
            return tool(read, args)
        got = tool.prepare(read, args)
        return got.answer if isinstance(got, NoWrite) else got

    return run
