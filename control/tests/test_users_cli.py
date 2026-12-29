import re

import pytest
import sqlalchemy as sa

from control import accounts, users
from control.models import User

LINK = re.compile(r"https://studio\.example\.vn/#/dat-mat-khau/([\w-]{43,})")


@pytest.fixture
def cli(database_url, monkeypatch, capsys):
    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setenv("STUDIO_ORIGIN", "https://studio.example.vn")

    def run(*args):
        code = users.main(list(args))
        return code, capsys.readouterr()

    return run


def token_in(out) -> str:
    return LINK.search(out.out)[1]


def people(session):
    session.expire_all()
    return session.scalars(sa.select(User).order_by(User.email)).all()


def test_same_person_with_capital_letters(cli, session):
    assert cli("invite", " Lan@Example.VN", "--name", "Lan")[0] == 0
    assert cli("invite", "lan@example.vn")[0] == 0
    assert [(u.email, u.name, u.is_admin) for u in people(session)] == [("lan@example.vn", "Lan", False)]


def test_invite_gives_a_working_link(cli, session):
    _, out = cli("invite", "lan@example.vn")
    assert accounts.redeem_link(session, token_in(out), "mật khẩu mới của Lan").email == "lan@example.vn"


def test_invite_again_gives_a_new_link_and_keeps_admin(cli, session):
    first = token_in(cli("invite", "sep@example.vn", "--admin")[1])
    second = token_in(cli("invite", "sep@example.vn")[1])
    assert first != second and people(session)[0].is_admin


def test_invite_brings_back_a_disabled_admin(cli, session):
    """Đường cứu khi không còn ai vào được."""
    cli("invite", "sep@example.vn", "--admin")
    assert cli("disable", "sep@example.vn")[0] == 0 and not people(session)[0].active
    cli("invite", "sep@example.vn", "--admin")
    assert people(session)[0].active


def test_disable_closes_sessions(cli, session):
    cli("invite", "lan@example.vn")
    token = accounts.open_session(session, people(session)[0])
    session.commit()
    cli("disable", "LAN@example.vn")
    assert people(session)[0].active is False and accounts.session_user(session, token) is None


def test_list_shows_no_secret(cli, session):
    cli("invite", "lan@example.vn", "--name", "Lan")
    _, out = cli("list")
    assert "lan@example.vn" in out.out and "Lan" in out.out and "scrypt" not in out.out and "dat-mat-khau" not in out.out


@pytest.mark.parametrize("args,message", [(("invite", "lan"), "Email"), (("disable", "khong-co@example.vn"), "Không có")])
def test_mistakes_are_explained(cli, args, message):
    code, out = cli(*args)
    assert code == 1 and message in out.err


def test_actions_are_recorded(cli, session):
    cli("invite", "lan@example.vn")
    cli("disable", "lan@example.vn")
    rows = session.execute(sa.text("SELECT actor, action, data->>'email' FROM audit.entry ORDER BY id")).all()
    assert [tuple(r) for r in rows] == [("cli", "user.invited", "lan@example.vn"), ("cli", "user.disabled", "lan@example.vn")]
