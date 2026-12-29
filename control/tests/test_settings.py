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
