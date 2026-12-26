import pytest
import sqlalchemy as sa


def test_audit_entry_written_and_immutable(client, create_business, engine):
    create_business()
    with engine.connect() as c:
        actor, action, data = c.execute(sa.text("SELECT actor, action, data FROM audit.entry")).one()
    assert (actor, action) == ("admin@example.vn", "business.created") and data["slug"] == "duc-anh"
    for stmt in ["UPDATE audit.entry SET actor = 'x'", "DELETE FROM audit.entry"]:
        with pytest.raises(sa.exc.DBAPIError), engine.begin() as c:
            c.execute(sa.text(stmt))


def test_release_rows_are_immutable(create_business, engine):
    create_business()
    with engine.begin() as c:
        bid = c.execute(sa.text("SELECT id FROM registry.business")).scalar_one()
        c.execute(sa.text(
            "INSERT INTO design.release (business_id, version, doc, schema_version, content_hash, draft_revision, created_by) "
            "VALUES (:b, 1, '{}', '1.3', 'h', 1, 'admin@example.vn')"), {"b": bid})
    for stmt in ["UPDATE design.release SET version = 2", "DELETE FROM design.release"]:
        with pytest.raises(sa.exc.DBAPIError), engine.begin() as c:
            c.execute(sa.text(stmt))


def test_record_helper(session):
    from control.audit import record

    record(session, "admin@example.vn", "test.action", None, {"k": "Đ"})
    session.commit()
    assert session.execute(sa.text("SELECT action, data FROM audit.entry")).one() == ("test.action", {"k": "Đ"})
