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
