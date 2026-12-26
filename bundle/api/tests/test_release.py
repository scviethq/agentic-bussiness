import blueprint


def post(client, body):
    return client.post("/internal/release", json=body)


def health(client):
    return client.get("/api/health").json()


def test_accepts_signed_release(client, signer):
    r = post(client, signer(seq=1, version=1))
    assert (r.status_code, r.json()) == (200, {"version": 1})
    assert health(client)["release_version"] == 1


def test_stores_signature_and_key_id(client, signer, engine):
    body = signer(seq=1, version=1)
    post(client, body)
    with engine.connect() as c:
        row = c.exec_driver_sql("SELECT seq, version, signature, key_id, payload FROM design.release").one()
    assert row == (1, 1, body["signature"], body["key_id"], body["payload"])


def test_health_lists_readable_versions(client):
    assert health(client)["blueprint_versions"] == blueprint.READABLE_VERSIONS


def test_same_release_twice_is_ok(client, signer, engine, rows):
    body = signer(seq=1, version=1)
    assert post(client, body).status_code == 200
    assert post(client, body).status_code == 200
    assert rows(engine, "design.release") == 1


def test_same_content_signed_with_new_key_is_ok(client, signer, settings, engine, rows):
    """Đã nhận nhưng control chưa kịp ghi, rồi đổi khóa ký: gửi lại không được thành xung đột."""
    from release_signing import generate_keypair, sign

    body = signer(seq=1, version=1)
    assert post(client, body).status_code == 200
    private, public = generate_keypair()
    settings.release_public_keys = [public]
    r = post(client, sign(body["payload"], private).model_dump())
    assert (r.status_code, r.json()) == (200, {"version": 1})
    assert rows(engine, "design.release") == 1


def test_same_seq_different_content_409(client, signer, engine, rows):
    assert post(client, signer(seq=1, version=1)).status_code == 200
    assert post(client, signer(seq=1, version=2)).status_code == 409
    assert rows(engine, "design.release") == 1


def test_older_seq_rejected(client, signer):
    assert post(client, signer(seq=2, version=2)).status_code == 200
    assert post(client, signer(seq=1, version=1)).status_code == 409


def test_rollback_accepted(client, signer):
    for seq, version in [(1, 1), (2, 2), (3, 1)]:
        assert post(client, signer(seq=seq, version=version)).status_code == 200
    assert health(client)["release_version"] == 1


def test_bad_signature_401(client, other_signer, engine, rows):
    assert post(client, other_signer()).status_code == 401
    assert rows(engine, "design.release") == 0


def test_release_for_other_instance_403(client, signer, engine, rows):  # Điểm soát 5
    assert post(client, signer(instance_id="other")).status_code == 403
    assert rows(engine, "design.release") == 0


def test_unreadable_schema_version_422(client, signer, engine, rows):  # Điểm soát 8
    r = post(client, signer(blueprint={"schema_version": "9.9"}))
    assert r.status_code == 422
    assert r.json()["detail"]["readable_versions"] == blueprint.READABLE_VERSIONS
    assert rows(engine, "design.release") == 0


def test_signed_but_malformed_payload_422(client, keypair, engine, rows):
    from release_signing import sign

    body = sign({"version": 1, "instance_id": "inst-test-1"}, keypair[0]).model_dump()
    assert post(client, body).status_code == 422
    assert rows(engine, "design.release") == 0
