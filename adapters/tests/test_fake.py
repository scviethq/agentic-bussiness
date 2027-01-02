import os
import uuid

import pytest
import sqlalchemy as sa

from adapters import ResultUnknown, SourceDown, SourceRefused
from adapters.fake import FakeAdapter

ADMIN_URL = os.environ.get("TEST_PG_ADMIN_URL", "postgresql+psycopg://dev:dev@localhost:55433/postgres")


@pytest.fixture(scope="module")
def url():
    name = f"test_fake_{uuid.uuid4().hex[:12]}"
    admin = sa.create_engine(ADMIN_URL, isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(sa.text(f'CREATE DATABASE "{name}"'))
    yield ADMIN_URL.rsplit("/", 1)[0] + f"/{name}"
    with admin.connect() as c:
        c.execute(sa.text(f'DROP DATABASE "{name}" WITH (FORCE)'))
    admin.dispose()


@pytest.fixture
def fake(url):
    f = FakeAdapter(url, f"sys_{uuid.uuid4().hex[:6]}")
    f.prepare()
    yield f
    f.close()


def test_fake_source_really_makes_duplicates(fake):
    """Nguồn giả KHÔNG tự chống trùng, nếu không thì các test chống ghi trùng ở cổng tool vô nghĩa."""
    a, b = (fake.write("order", "create", {"customer_id": "KH-1"}, key="k", by=None) for _ in range(2))
    assert a["order_id"] != b["order_id"] and len(fake.read("order")) == 2


def test_find_by_key_gives_what_the_write_returned(fake):
    made = fake.write("order", "create", {"customer_id": "KH-1"}, key="k1", by="Lan")
    assert fake.find_by_key("order", "k1") == made and fake.find_by_key("order", "k2") is None


def test_read_filters_and_ignores_empty_filters(fake):
    fake.seed("product", [{"product_id": "SP-1", "price": 5}, {"product_id": "SP-2", "price": 6}])
    assert [r["price"] for r in fake.read("product", product_id="SP-2", warehouse=None)] == [6]


def test_reserving_lowers_what_is_available_and_cancelling_gives_it_back(fake):
    fake.seed("stock", [{"product_id": "SP-1", "on_hand": 5}])
    for q in (2, 1):
        fake.write("reservation", "create", {"order_id": "DH-1", "product_id": "SP-1", "quantity": q}, key=f"k{q}", by=None)
    assert fake.read("stock")[0]["available"] == 2
    for _ in range(2):  # hủy hai lần không sao
        fake.write("reservation", "cancel", {"order_id": "DH-1", "product_id": "SP-1"}, key="c", by=None)
    assert fake.read("stock")[0]["available"] == 5 and fake.read("reservation") == []


def test_invoiced_order_has_nothing_left_to_invoice(fake):
    made = fake.write("order", "create", {"amount": 700}, key="k", by=None)
    assert fake.read("order")[0]["amount_to_invoice"] == 700
    fake.write("einvoice", "create", {"order_id": made["order_id"]}, key="i", by=None)
    assert fake.read("order")[0]["amount_to_invoice"] == 0


def test_faults_happen_as_many_times_as_asked(fake):
    fake.fail("order", "create", "before", "down", times=2)
    for _ in range(2):
        with pytest.raises(SourceDown):
            fake.write("order", "create", {}, key="k", by=None)
    assert fake.read("order") == []
    fake.write("order", "create", {}, key="k", by=None)
    fake.fail("order", "create", "after", "unknown")
    with pytest.raises(ResultUnknown):
        fake.write("order", "create", {}, key="k2", by=None)
    assert len(fake.read("order")) == 2
    fake.fail("order", "read", "before", "down")
    with pytest.raises(SourceDown):
        fake.read("order")
    fake.read("order")


def test_lists_and_day_ranges():
    from adapters.base import narrow

    rows = [{"n": 1, "at": "2026-12-31T23:30:00+07:00"}, {"n": 2, "at": "2026-12-31T18:00:00+00:00"}, {"n": 3, "at": "2027-01-01"}, {"n": 4, "at": None}, {"n": 5, "at": "hỏng"}]
    pick = lambda **where: [r["n"] for r in narrow(rows, where)]
    assert pick(at=("2026-12-31", "2026-12-31")) == [1]  # 18 giờ UTC đã là 1 giờ sáng hôm sau ở Việt Nam
    assert pick(at=("2027-01-01", None)) == [2, 3]
    assert (pick(n=[1, 4]), pick(n=[]), pick(n=None)) == ([1, 4], [], [1, 2, 3, 4, 5])


def test_update_changes_only_that_record(fake):
    fake.seed("work_order", [{"id": "L1", "machine_name": "A"}, {"id": "L2", "machine_name": "A"}])
    assert fake.write("work_order", "update", {"id": "L1", "machine_name": "B"}, key="k", by=None)["machine_name"] == "B"
    assert {r["id"]: r["machine_name"] for r in fake.read("work_order")} == {"L1": "B", "L2": "A"}
    with pytest.raises(SourceRefused):
        fake.write("work_order", "update", {"id": "L9", "machine_name": "B"}, key="k2", by=None)
