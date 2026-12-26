def test_health_reports_identity(client, settings):
    r = client.get("/api/health")
    assert r.status_code == 200
    # So từng trường, không so cả đối tượng: Task 2 thêm blueprint_versions vào đây.
    assert r.json().items() >= {"status": "ok", "instance_id": settings.instance_id,
                                "business_name": settings.business_name, "release_version": None}.items()
