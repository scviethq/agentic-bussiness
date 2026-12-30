import pytest
from release_signing import key_id_of, sign, verify

from login import Box

from control import new_env

ARGS = ["--origin", "https://studio.example.vn", "--default-server", "vn-1", "--proxy-network", "traefik_web",
        "--proxy-entrypoint", "websecure", "--proxy-cert-resolver", "le", "--image-prefix", "ghcr.io/example"]


def make(capsys, *extra) -> dict[str, str]:
    assert new_env.main([*ARGS, *extra]) == 0
    lines = [x for x in capsys.readouterr().out.splitlines() if x and not x.startswith("#")]
    return dict(x.split("=", 1) for x in lines)


def test_everything_compose_needs(capsys, monkeypatch):
    monkeypatch.setenv("BUNDLE_VERSION", "0.3.0")
    env = make(capsys)
    secret = {k: env.pop(k) for k in ("DB_PASSWORD", "STUDIO_SECRET_KEY", "SIGNING_PRIVATE_KEY", "SIGNING_PUBLIC_KEYS")}
    Box(secret["STUDIO_SECRET_KEY"])  # raise nếu sai dạng
    assert env == {"IMAGE_PREFIX": "ghcr.io/example", "STUDIO_VERSION": "0.3.0", "STUDIO_ORIGIN": "https://studio.example.vn",
                   "STUDIO_HOST": "studio.example.vn", "DEFAULT_SERVER": "vn-1", "PROXY_NETWORK": "traefik_web",
                   "PROXY_ENTRYPOINT": "websecure", "PROXY_CERT_RESOLVER": "le"}
    signed = sign({"a": 1}, secret["SIGNING_PRIVATE_KEY"])
    assert signed.key_id == key_id_of(secret["SIGNING_PUBLIC_KEYS"])
    verify(signed, [secret["SIGNING_PUBLIC_KEYS"]])
    assert len(secret["DB_PASSWORD"]) >= 32 and secret["DB_PASSWORD"].isalnum()


def test_secrets_are_new_every_time(capsys):
    a, b = make(capsys), make(capsys)
    assert all(a[k] != b[k] for k in ("DB_PASSWORD", "STUDIO_SECRET_KEY", "SIGNING_PRIVATE_KEY", "SIGNING_PUBLIC_KEYS"))


@pytest.mark.parametrize("bad", ["http://studio.example.vn", "https://studio.example.vn/", "studio.example.vn"])
def test_bad_origin(capsys, bad):
    assert new_env.main([*ARGS, "--origin", bad]) == 1
    out = capsys.readouterr()
    assert out.out == "" and "STUDIO_ORIGIN" in out.err


def test_name_that_would_break_the_file(capsys):
    assert new_env.main([*ARGS, "--default-server", "a\nB=1"]) == 1
