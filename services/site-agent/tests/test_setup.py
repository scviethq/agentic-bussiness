import subprocess
from pathlib import Path

import httpx
import pytest
import yaml
from deploy_driver.base import DriverError

from site_agent import setup
from site_agent.site import Site

INSTALL = Path(__file__).resolve().parents[3] / "control/src/control/install.sh"
KNOWN = {"server": "khach-duc-anh", "token": "khoa-tram", "address": "https://erp.duc-anh.vn:8443", "image_prefix": "ghcr.io/x/y", "release_public_keys": ["k"]}


def install(folder, answer=None, **options):
    handler = lambda r: answer or httpx.Response(200, json=KNOWN)  # noqa: E731
    return setup.install(folder, "https://studio.vn", "ma", agent_image="ghcr.io/x/y/site-agent:1", backup_dir="/mnt/o mang",
                         transport=httpx.MockTransport(handler), **options)


def test_files_written(tmp_path):
    site, key = install(tmp_path)
    assert Site.load(tmp_path) == site and key.startswith("AGE-SECRET-KEY-1")
    compose = yaml.safe_load((tmp_path / "compose.yaml").read_text())
    assert compose["services"]["front"]["ports"] == ["8443:8443"]
    assert "ports" not in compose["services"]["agent"]
    caddy = (tmp_path / "Caddyfile").read_text()
    assert "https://erp.duc-anh.vn:8443 {" in caddy and "tls internal" in caddy and "trusted_proxies" not in caddy
    assert (tmp_path / "site.json").stat().st_mode & 0o777 == 0o600
    assert not any(key in p.read_text() for p in tmp_path.rglob("*") if p.is_file())  # khóa khôi phục không nằm lại trên server


def test_second_install_keeps_the_recovery_key(tmp_path):
    first, _ = install(tmp_path)
    second, key = install(tmp_path)
    assert key is None and second.recovery_recipient == first.recovery_recipient


def test_own_certificate_and_own_proxy(tmp_path):
    (tmp_path / "chung-chi").mkdir()
    for name in ("cert.pem", "key.pem"):
        (tmp_path / "chung-chi" / name).write_text("x")
    install(tmp_path)
    assert "tls /certs/cert.pem /certs/key.pem" in (tmp_path / "Caddyfile").read_text()
    install(tmp_path, proxy_port=8080)
    caddy = (tmp_path / "Caddyfile").read_text()
    assert "http://:8080 {" in caddy and "trusted_proxies" in caddy and "tls " not in caddy


def test_used_code_changes_nothing(tmp_path):
    with pytest.raises(DriverError, match="đã hết hạn"):
        install(tmp_path, httpx.Response(403, json={"detail": "Mã cài đã dùng hoặc đã hết hạn"}))
    assert list(tmp_path.iterdir()) == []


def test_token_never_travels_in_the_clear(tmp_path):
    with pytest.raises(DriverError, match="https"):
        setup.join("http://studio.vn", "x")


@pytest.mark.parametrize("args, said", [([], "Thiếu mã cài"), (["--proxy", "1"], "Thiếu mã cài"), (["ma", "--la"], "Không hiểu"),
                                        (["ma", "--sao-luu", "x"], "ghi đầy đủ")])
def test_install_script_refuses(args, said, tmp_path):
    r = subprocess.run(["sh", str(INSTALL), *args], capture_output=True, text=True, env={"AGENTIC_HOME": str(tmp_path / "x"), "PATH": "/usr/bin:/bin"})
    assert r.returncode == 1 and said in r.stderr and not (tmp_path / "x").exists()


