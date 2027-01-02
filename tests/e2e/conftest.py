import importlib.util
import json
import os
import secrets
import shutil
import uuid
from pathlib import Path

import httpx
import pytest
import sqlalchemy as sa
from release_signing import generate_keypair
from sqlalchemy.orm import Session

from control import templates
from control.accounts import hash_password
from control.db import run_migrations
from control.models import User

from .harness import PORTS, REPO, Process, accepts, clean_up, docker, free_port, leftovers, wait_until

ORIGIN, ADMIN = "http://localhost:5173", "admin@example.vn"
ADMIN_URL = os.environ.get("TEST_PG_ADMIN_URL", "postgresql+psycopg://dev:dev@localhost:55433/postgres")


@pytest.fixture(scope="session")
def next_images():
    """Dựng lại từ :test của chính phiên này: image cũ không biết các bảng mới thêm."""
    spec = importlib.util.spec_from_file_location("broken_images", REPO / "bundle/tests/broken_images.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    module.build()


@pytest.fixture(scope="session")
def env(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("e2e")
    clean_up(tmp / "instances")
    db_name = f"test_e2e_{uuid.uuid4().hex[:12]}"
    admin = sa.create_engine(ADMIN_URL, isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        c.execute(sa.text(f'CREATE DATABASE "{db_name}"'))
    temporal = None
    try:
        url = ADMIN_URL.rsplit("/", 1)[0] + f"/{db_name}"
        run_migrations(url)
        temporal = docker("run", "-d", "--rm", "-p", "127.0.0.1:0:7233", "temporalio/temporal:1.10.2",
                          "server", "start-dev", "--ip", "0.0.0.0")
        address = docker("port", temporal, "7233").splitlines()[0]
        wait_until(lambda: "SERVING" in docker("exec", temporal, "temporal", "operator", "cluster", "health",
                                               check=False), timeout=60)
        password = secrets.token_urlsafe(16)
        engine = sa.create_engine(url)
        with Session(engine) as s:
            s.add(User(email=ADMIN, is_admin=True, password_hash=hash_password(password)))
            s.commit()
        engine.dispose()
        private, public = generate_keypair()
        shutil.copytree(templates.folder(), tmp / "templates")  # bản riêng, để test cho mẫu ra bản mới
        yield {**os.environ, "DATABASE_URL": url, "TEMPLATES_DIR": str(tmp / "templates"), "TEMPORAL_ADDRESS": address,
               "STUDIO_ORIGIN": ORIGIN,
               "SIGNING_PRIVATE_KEY": private, "SIGNING_PUBLIC_KEYS": public, "RUNTIME_DIR": str(tmp / "instances"),
               "PORT_RANGE": json.dumps(PORTS), "BUNDLE_VERSION": "test", "LOG_DIR": str(tmp), "TEST_PASSWORD": password}
    finally:
        clean_up(tmp / "instances")
        if temporal:
            docker("rm", "-fv", temporal, check=False)
        with admin.connect() as c:
            c.execute(sa.text(f'DROP DATABASE "{db_name}" WITH (FORCE)'))
        admin.dispose()
    assert leftovers() == []
    assert [p for p in range(PORTS[0], PORTS[1] + 1) if accepts(p)] == []


@pytest.fixture(scope="session")
def ai_url(env):
    """Cổng AI của Studio, chưa có khóa nên model giả trả lời."""
    port = free_port()
    p = Process(["uvicorn", "--factory", "ai_gateway.main:app", "--port", str(port)], {**env, "AI_SECRETS_DIR": str(Path(env["LOG_DIR"], "ai"))}, Path(env["LOG_DIR"], "ai.log"))
    try:
        wait_until(lambda: accepts(port), timeout=30, every=0.2)
        yield f"http://127.0.0.1:{port}"
    finally:
        p.kill()


@pytest.fixture
def control(env, ai_url):
    port = free_port()
    p = Process(["uvicorn", "--factory", "control.api:build_app", "--port", str(port)], {**env, "AI_URL": ai_url},
                Path(env["LOG_DIR"], "api.log"))
    p.http = httpx.Client(base_url=f"http://127.0.0.1:{port}/api", timeout=40,
                          headers={"Origin": ORIGIN})

    def ship(version: str) -> None:
        """Trung tâm khởi động lại với phiên bản bản chạy mới."""
        p.kill()
        p.env["BUNDLE_VERSION"] = version
        p.restart()
        wait_until(lambda: accepts(port), timeout=30, every=0.2)

    p.ship = ship
    try:
        wait_until(lambda: accepts(port), timeout=30, every=0.2)
        p.http.post("/login", json={"email": ADMIN, "password": env["TEST_PASSWORD"]}).raise_for_status()
        yield p
    finally:
        p.kill()
        p.http.close()


@pytest.fixture
def worker(env):
    p = Process(["control.worker"], env, Path(env["LOG_DIR"], "worker.log"))
    yield p
    p.kill()
