import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient

from instance_api.main import create_app


def test_health_reports_identity(client, settings):
    r = client.get("/api/health")
    assert r.status_code == 200
    # So từng trường, không so cả đối tượng: Task 2 thêm blueprint_versions vào đây.
    assert r.json().items() >= {"status": "ok", "instance_id": settings.instance_id,
                                "business_name": settings.business_name, "release_version": None}.items()


def test_health_repeats_deploy_id(settings):
    """Trung tâm dựa vào đây để biết container mới đã lên, kể cả khi số phiên bản không đổi."""
    with TestClient(create_app(settings.model_copy(update={"deploy_id": "lan-7"}))) as c:
        assert c.get("/api/health").json()["deploy_id"] == "lan-7"


@pytest.mark.parametrize("version, age, said", [("dev", 5, "ok"), ("dev", 90, "down"), ("0.0.1", 5, "down"), (None, 0, "down")])
def test_health_tells_whether_the_engine_is_alive(client, engine, version, age, said):
    """Nhịp cũ, hoặc nhịp của worker phiên bản khác, đều là bộ máy chưa chạy."""
    with engine.begin() as c:
        c.execute(sa.text("DELETE FROM runtime.worker_beat"))
        if version:
            c.execute(sa.text("INSERT INTO runtime.worker_beat (bundle_version, at) VALUES (:v, now() - make_interval(secs => :s))"), {"v": version, "s": age})
    health = client.get("/api/health").json()
    assert (health["status"], health["engine"], health["sources"]) == ("ok", said, "fake")


def test_page_answers_on_a_database_without_the_engine(client, engine):
    """Vừa khôi phục bản sao lưu lấy từ trước khi có bộ máy."""
    with engine.begin() as c:
        c.execute(sa.text("ALTER TABLE runtime.worker_beat RENAME TO tam"))
    try:
        assert client.get("/api/health").json()["engine"] == "down"
    finally:
        with engine.begin() as c:
            c.execute(sa.text("ALTER TABLE runtime.tam RENAME TO worker_beat"))
