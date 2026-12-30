import json
import os
import uuid
from contextlib import contextmanager

import pytest
import sqlalchemy as sa
from fastapi.routing import iter_route_contexts
from fastapi.testclient import TestClient
from release_signing import generate_keypair

from control import accounts
from control.api import create_app
from control.db import make_engine, make_session_factory, run_migrations
from control.models import User
from control.settings import Settings

ADMIN_URL = os.environ.get("TEST_PG_ADMIN_URL", "postgresql+psycopg://dev:dev@localhost:55433/postgres")
ORIGIN = "http://localhost:5173"
ADMIN = "admin@example.vn"


@contextmanager
def temporary_database():
    name = f"test_control_{uuid.uuid4().hex[:12]}"
    admin = sa.create_engine(ADMIN_URL, isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(sa.text(f'CREATE DATABASE "{name}"'))
    try:
        yield ADMIN_URL.rsplit("/", 1)[0] + f"/{name}"
    finally:
        with admin.connect() as c:
            c.execute(sa.text(f'DROP DATABASE "{name}" WITH (FORCE)'))
        admin.dispose()


@pytest.fixture(scope="session")
def database_url():
    with temporary_database() as url:
        run_migrations(url)
        yield url


@pytest.fixture
def empty_database_url():
    with temporary_database() as url:
        yield url


@pytest.fixture(scope="session")
def engine(database_url):
    e = make_engine(database_url)
    yield e
    e.dispose()


@pytest.fixture(autouse=True)
def clean(engine):
    # TRUNCATE không chạy trigger theo dòng, nên dọn được cả bảng chỉ-ghi-thêm giữa các test.
    with engine.begin() as c:
        c.execute(sa.text(
            'TRUNCATE registry.business, registry.instance, design.draft, design.release, design.deployment, '
            'identity."user", identity.business_member, audit.entry CASCADE'
        ))
        c.execute(sa.text("DELETE FROM registry.server WHERE key <> 'local'"))


@pytest.fixture(scope="session")
def signing_keys():
    return generate_keypair()


@pytest.fixture
def settings(database_url, signing_keys, tmp_path):
    return Settings(
        database_url=database_url,
        studio_origin=ORIGIN,
        signing_private_key=signing_keys[0],
        signing_public_keys=[signing_keys[1]],
        runtime_dir=tmp_path / "instances",
    )


class FakeStarter:
    def __init__(self):
        self.started: list[tuple[str, str]] = []
        self.fleets: list[tuple[list[str], str]] = []
        self.trials: list[tuple[str, str, dict]] = []
        self.asked: list[tuple[str, dict]] = []
        self.answers: dict = {}  # lệnh → câu trả lời của bản chạy
        self._errors: list[Exception] = []
        self._always: Exception | None = None

    def fail_with(self, error: Exception | None, times: int | None = None) -> None:
        """times=None: lỗi mãi cho tới khi gọi fail_with(None)."""
        self._always = error if times is None else None
        self._errors = [error] * (times or 0)

    def start(self, instance_id: str, operation: str) -> None:
        if self._always is not None:
            raise self._always
        if self._errors:
            raise self._errors.pop()
        self.started.append((instance_id, operation))

    backups: list[dict] = []

    def list_backups(self, instance_id: str) -> list[dict]:
        if self._always is not None:
            raise self._always
        return self.backups

    def ask(self, instance_id: str, command: str, args: dict) -> object:
        if self._always is not None:
            raise self._always
        if command != "trial":
            self.asked.append((command, args))
            return self.answers[command]
        self.trials.append((instance_id, args["workflow_id"], args["values"]))
        return {"status": "done", "lines": [{"at": "2026-12-29T09:30:00Z", "step": None, "text": "Hồ sơ hoàn tất"}]}

    def start_fleet(self, slugs: list[str], target: str) -> None:
        if self._always is not None:
            raise self._always
        self.fleets.append((slugs, target))


@pytest.fixture
def starter():
    return FakeStarter()


def every_route(app) -> list[tuple[str, str]]:
    return [(m, r.path) for r in iter_route_contexts(app.routes) for m in sorted(r.methods) if m != "HEAD"]


@pytest.fixture
def raw_client(settings, starter):
    """Trình duyệt đang mở Studio mà chưa đăng nhập."""
    with TestClient(create_app(settings, starter), headers={"Origin": ORIGIN}) as c:
        yield c


@pytest.fixture
def login_as(raw_client):
    """Trình duyệt của một người đã đăng nhập; chưa có tài khoản thì tạo."""
    def login(email: str, admin: bool = False) -> TestClient:
        with raw_client.app.state.session_factory.begin() as s:
            user = s.scalars(sa.select(User).where(User.email == email)).one_or_none()
            if user is None:
                user = User(email=email, name=email.split("@")[0].title(), is_admin=admin)
                s.add(user)
                s.flush()
            token = accounts.open_session(s, user)
        return TestClient(raw_client.app, headers={"Origin": ORIGIN}, cookies={"studio": token})

    return login


@pytest.fixture
def client(login_as):
    """Quản trị đã đăng nhập."""
    return login_as(ADMIN, admin=True)


@pytest.fixture
def session_factory(engine):
    return make_session_factory(engine)


@pytest.fixture
def session(session_factory):
    with session_factory() as s:
        yield s


@pytest.fixture
def create_business(client):
    def make(slug="duc-anh", name="Công ty Đức Anh", business_types=("wholesale",), modules=("sales", "inventory"), **extra):
        r = client.post("/api/businesses", json={"name": name, "slug": slug, "business_types": list(business_types),
                                                 "modules": list(modules), **extra})
        assert r.status_code == 201, r.text
        return r.json()

    return make


@pytest.fixture
def business(create_business):
    return create_business()


@pytest.fixture
def instance_id(business, session):
    return str(session.execute(sa.text("SELECT id FROM registry.instance")).scalar_one())


@pytest.fixture
def set_instance(engine, instance_id):
    """Đặt thẳng các cột của bản chạy duy nhất trong CSDL."""
    def setter(**columns):
        values = {k: json.dumps(v) if isinstance(v, dict) else v for k, v in columns.items()}
        with engine.begin() as c:
            c.execute(sa.text("UPDATE registry.instance SET " + ", ".join(f"{k} = :{k}" for k in columns)), values)

    return setter


@pytest.fixture
def set_status(set_instance):
    return lambda status, reason=None: set_instance(status=status, status_reason=reason, operation=None)


@pytest.fixture
def age_instance(engine):
    def age(seconds):
        with engine.begin() as c:
            c.execute(sa.text("UPDATE registry.instance SET updated_at = now() - make_interval(secs => :s)"),
                      {"s": seconds})

    return age
