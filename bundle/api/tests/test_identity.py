import pytest
from fastapi.testclient import TestClient

from instance_api.identity import IdentityMismatch, ensure_identity
from instance_api.main import create_app
from instance_api.settings import Settings


def test_identity_row_created_once(settings, engine, rows):
    ensure_identity(engine, settings)
    ensure_identity(engine, settings)
    assert rows(engine, "registry.instance_identity") == 1


def test_refuses_db_of_another_instance(settings, engine):  # Điểm soát 5
    ensure_identity(engine, settings)
    with pytest.raises(IdentityMismatch):
        ensure_identity(engine, settings.model_copy(update={"instance_id": "other"}))


def test_app_does_not_start_on_foreign_db(settings, engine):  # Điểm soát 5
    ensure_identity(engine, settings)
    other = settings.model_copy(update={"instance_id": "other"})
    with pytest.raises(IdentityMismatch), TestClient(create_app(other)):
        pass


def test_public_keys_from_env_are_comma_separated(monkeypatch, database_url):
    monkeypatch.setenv("DATABASE_URL", database_url)
    monkeypatch.setenv("INSTANCE_ID", "x")
    monkeypatch.setenv("BUSINESS_NAME", "Công ty Thử")
    monkeypatch.setenv("RELEASE_PUBLIC_KEYS", "k1, k2,,")
    assert Settings().release_public_keys == ["k1", "k2"]
