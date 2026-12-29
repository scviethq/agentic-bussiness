import pytest
from pydantic import ValidationError

from control.settings import Settings


def make(origin):
    return Settings(database_url="x", studio_origin=origin, signing_private_key="k", signing_public_keys=["p"])


@pytest.mark.parametrize("bad", ["http://studio.example.vn", "https://studio.example.vn/", "https://studio.example.vn/x",
                                 "https://*.example.vn", "studio.example.vn", "null", "", "   ",
                                 "http://localhost.example.vn"])
def test_unsafe_origin_refused(bad):
    """Mọi lệnh được so với giá trị này: sai thì hoặc không ai làm được gì, hoặc cookie đi qua http."""
    with pytest.raises(ValidationError, match="STUDIO_ORIGIN"):
        make(bad)


@pytest.mark.parametrize("good", ["https://studio.example.vn", "https://studio.example.vn:8443", "http://localhost:5173",
                                  "http://127.0.0.1:8080"])
def test_good_origin(good):
    assert make(good).studio_origin == good


def test_api_starts_without_signing_keys_but_worker_does_not(monkeypatch):
    """Chỉ worker ký bản phát hành, nên chỉ worker được giữ khóa."""
    settings = Settings(database_url="x")
    with pytest.raises(ValueError, match="SIGNING_PRIVATE_KEY"):
        settings.require_signing_keys()
    Settings(database_url="x", signing_private_key="k", signing_public_keys=["p"]).require_signing_keys()
