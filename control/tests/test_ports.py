import socket
import uuid
from contextlib import contextmanager

import pytest
import sqlalchemy as sa

from control.ports import NoFreePort, allocate_port, is_port_free

RANGE = (20000, 20999)


@contextmanager
def listening(port: int):
    with socket.socket() as s:
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("127.0.0.1", port))
        s.listen()
        yield


@pytest.fixture
def make_instance(create_business, session):
    def make(slug):
        create_business(slug=slug)
        return session.execute(sa.text(
            "SELECT i.id FROM registry.instance i JOIN registry.business b ON b.id = i.business_id WHERE b.slug = :s"
        ), {"s": slug}).scalar_one()

    return make


@pytest.fixture
def instance(make_instance):
    return make_instance("duc-anh")


def stored_port(session, instance_id) -> int | None:
    return session.execute(sa.text("SELECT port FROM registry.instance WHERE id = :i"), {"i": instance_id}).scalar_one()


def test_allocate_is_stable(session, instance):
    p = allocate_port(session, instance, RANGE)
    session.commit()
    assert allocate_port(session, instance, RANGE) == p == stored_port(session, instance)


def test_port_kept_while_own_instance_runs(session, instance):
    p = allocate_port(session, instance, RANGE)
    with listening(p):
        assert allocate_port(session, instance, RANGE, own_running=True) == p


def test_port_replaced_when_taken_by_other(session, instance):  # Điểm soát 9
    p = allocate_port(session, instance, RANGE)
    with listening(p):
        q = allocate_port(session, instance, RANGE, own_running=False)
    assert q != p and stored_port(session, instance) == q


def test_two_instances_get_different_ports(session, make_instance):
    a, b = make_instance("cong-ty-a"), make_instance("cong-ty-b")
    pa = allocate_port(session, a, RANGE)
    session.commit()
    pb = allocate_port(session, b, RANGE)
    session.commit()
    assert pa != pb


def test_skips_port_taken_by_other_process(session, instance):  # Điểm soát 3
    with listening(20000):
        assert allocate_port(session, instance, (20000, 20001)) == 20001


def test_range_exhausted_raises(session, make_instance):
    a, b = make_instance("cong-ty-a"), make_instance("cong-ty-b")
    allocate_port(session, a, (20000, 20000))
    session.commit()
    with pytest.raises(NoFreePort):
        allocate_port(session, b, (20000, 20000))


def test_unknown_instance_raises(session):
    with pytest.raises(LookupError):
        allocate_port(session, uuid.uuid4(), RANGE)


def test_is_port_free():
    with listening(20000):
        assert not is_port_free(20000)
    assert is_port_free(20000)
