import unicodedata
import uuid
from datetime import UTC, datetime, timedelta

import pytest
import sqlalchemy as sa

from control import accounts
from control.db import run_migrations
from control.models import User

NOW = datetime(2026, 12, 29, 9, 0, tzinfo=UTC)
PASSWORD = "mật khẩu mới của Lan"


@pytest.fixture
def user(session):
    u = User(email="lan@example.vn", name="Lan")
    session.add(u)
    session.commit()
    return u


def test_password_is_the_same_on_mac_and_windows():
    stored = accounts.hash_password(unicodedata.normalize("NFD", "Đường vào Studio"))
    assert accounts.verify_password(unicodedata.normalize("NFC", "Đường vào Studio"), stored)


def test_wrong_or_missing_password():
    assert not accounts.verify_password("sai mật khẩu rồi", accounts.hash_password("mật khẩu đúng đây"))
    assert not accounts.verify_password("gì cũng được", None)


def test_same_password_is_stored_differently_each_time():
    a, b = accounts.hash_password(PASSWORD), accounts.hash_password(PASSWORD)
    assert a != b and a.startswith("scrypt$32768$8$3$") and PASSWORD not in a


@pytest.mark.parametrize("password", ["ngắn quá", "a" * 201, "lan.nguyen-2026!", "LAN.NGUYEN là tôi đây"])
def test_weak_passwords_refused(password):
    with pytest.raises(ValueError):
        accounts.check_password_rules(password, "lan.nguyen@example.vn")


def test_good_password_accepted():
    accounts.check_password_rules(PASSWORD, "lan@example.vn")  # "Lan" ngắn dưới 4 chữ thì không xét


@pytest.mark.parametrize("raw,clean", [(" Lan@Example.VN ", "lan@example.vn"), ("a.b+c@x.io", "a.b+c@x.io")])
def test_clean_email(raw, clean):
    assert accounts.clean_email(raw) == clean


@pytest.mark.parametrize("raw", ["", "lan", "lan@", "lan@example", "a b@example.vn", "lan@example.vn\nx", "a@b@c.vn",
                                 "l" * 250 + "@example.vn"])
def test_bad_email_refused(raw):
    with pytest.raises(ValueError, match="Email"):
        accounts.clean_email(raw)


def test_link_works_once_and_closes_old_sessions(session, user):
    old, token = accounts.open_session(session, user, NOW), accounts.issue_link(session, user, now=NOW)
    assert accounts.redeem_link(session, token, PASSWORD, NOW) == user
    assert accounts.verify_password(PASSWORD, user.password_hash)
    assert accounts.redeem_link(session, token, "kẻ khác đặt lại nhé", NOW) is None
    assert accounts.session_user(session, old, NOW) is None
    assert accounts.verify_password(PASSWORD, user.password_hash)


def test_weak_password_does_not_use_up_the_link(session, user):
    token = accounts.issue_link(session, user, now=NOW)
    with pytest.raises(ValueError):
        accounts.redeem_link(session, token, "ngắn", NOW)
    assert accounts.redeem_link(session, token, PASSWORD, NOW) == user


def test_new_link_cancels_the_previous_one(session, user):
    first = accounts.issue_link(session, user, now=NOW)
    accounts.issue_link(session, user, now=NOW)
    assert accounts.redeem_link(session, first, PASSWORD, NOW) is None


@pytest.mark.parametrize("hours,works", [(71.9, True), (72.1, False)])
def test_link_expires_after_72_hours(session, user, hours, works):
    token = accounts.issue_link(session, user, now=NOW)
    assert (accounts.redeem_link(session, token, PASSWORD, NOW + timedelta(hours=hours)) is not None) == works


def test_link_of_a_disabled_user_does_nothing(session, user):
    token = accounts.issue_link(session, user, now=NOW)
    user.active = False
    assert accounts.redeem_link(session, token, PASSWORD, NOW) is None


def test_session_expires_when_idle(session, user):
    token = accounts.open_session(session, user, NOW)
    assert accounts.session_user(session, token, NOW + timedelta(hours=11, minutes=59)) == user
    assert accounts.session_user(session, token, NOW + timedelta(hours=23)) == user  # lần trước đã gia hạn
    assert accounts.session_user(session, token, NOW + timedelta(hours=35, minutes=1)) is None


def test_session_ends_after_7_days_however_busy(session, user):
    token = accounts.open_session(session, user, NOW)
    for hours in range(6, 7 * 24, 6):
        assert accounts.session_user(session, token, NOW + timedelta(hours=hours)) == user
    assert accounts.session_user(session, token, NOW + timedelta(days=7, seconds=1)) is None


def test_last_seen_is_written_at_most_once_a_minute(session, user):
    token = accounts.open_session(session, user, NOW)
    seen = lambda: session.execute(sa.text("SELECT last_seen_at FROM identity.session")).scalar_one()  # noqa: E731
    accounts.session_user(session, token, NOW + timedelta(seconds=30))
    assert seen() == NOW
    accounts.session_user(session, token, NOW + timedelta(seconds=61))
    assert seen() == NOW + timedelta(seconds=61)


def test_disabled_user_has_no_session(session, user):
    token = accounts.open_session(session, user, NOW)
    user.active = False
    assert accounts.session_user(session, token, NOW) is None


def test_close_one_session_or_all(session, user):
    a, b, c = (accounts.open_session(session, user, NOW) for _ in range(3))
    accounts.close_sessions(session, token=a)
    assert accounts.session_user(session, a, NOW) is None and accounts.session_user(session, b, NOW) == user
    accounts.close_sessions(session, user=user)
    assert accounts.session_user(session, b, NOW) is accounts.session_user(session, c, NOW) is None


@pytest.mark.parametrize("token", ["", "sai", "a" * 5000, "\x00"])
def test_garbage_tokens(session, user, token):
    assert accounts.session_user(session, token, NOW) is None
    assert accounts.redeem_link(session, token, PASSWORD, NOW) is None


def test_tokens_are_not_stored_in_clear(session, user):
    tokens = [accounts.open_session(session, user, NOW), accounts.issue_link(session, user, now=NOW)]
    session.flush()
    stored = str(session.execute(sa.text("SELECT s::text, l::text, u::text FROM identity.session s, "
                                         'identity.password_link l, identity."user" u')).all())
    assert all(len(t) >= 43 and t not in stored for t in tokens)


def test_migration_0004_keeps_people_and_lowers_email(empty_database_url):
    run_migrations(empty_database_url, "0003_server_proxy")
    engine, uid = sa.create_engine(empty_database_url), uuid.uuid4()
    with engine.begin() as c:
        c.execute(sa.text("""INSERT INTO identity."user" (id, email) VALUES (:i, 'Admin@Example.vn')"""), {"i": uid})
    run_migrations(empty_database_url)
    with engine.connect() as c:
        row = c.execute(sa.text('SELECT id, email, password_hash, is_admin, active FROM identity."user"')).one()
    assert tuple(row) == (uid, "admin@example.vn", None, False, True)
    with pytest.raises(sa.exc.IntegrityError), engine.begin() as c:
        c.execute(sa.text("""INSERT INTO identity."user" (email) VALUES ('Hoa@example.vn')"""))
    engine.dispose()


def test_many_logins_at_once_do_not_exhaust_memory(monkeypatch):
    """Mỗi lần băm giữ 32 MB; 30 lần cùng lúc sẽ vượt mem_limit của api và làm nó bị giết."""
    import threading
    import time
    from concurrent.futures import ThreadPoolExecutor

    running, most, lock = 0, 0, threading.Lock()

    def slow(*args, **kw):
        nonlocal running, most
        with lock:
            running += 1
            most = max(most, running)
        time.sleep(0.02)
        with lock:
            running -= 1
        return bytes(64)

    monkeypatch.setattr(accounts.hashlib, "scrypt", slow)
    with ThreadPoolExecutor(20) as pool:
        list(pool.map(lambda _: accounts.verify_password("x", None), range(20)))
    assert 1 < most <= 4
