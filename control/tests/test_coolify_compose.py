from pathlib import Path

import pytest
import yaml

from control.drivers.coolify_compose import Route, render

BUNDLE = yaml.safe_load((Path(__file__).resolve().parents[2] / "bundle/compose.yaml").read_text(encoding="utf-8"))
WEB = "biz-duc-anh-live"  # tên dịch vụ thành tên miền trên mạng dùng chung, nên không được là "web"
OWN = Route(network="traefik_web", entrypoint="websecure", cert_resolver="le")


def rendered(route=Route(), project="biz-duc-anh-live", host="duc-anh.chay.example.vn") -> tuple[str, dict]:
    text = render(BUNDLE, project, host, route)
    return text, yaml.safe_load(text)


def test_render_has_no_build_ports_or_password_value():
    text, out = rendered()
    assert "name" not in out and not [k for k in out if k.startswith("x-")]
    for service in out["services"].values():
        assert not {"build", "ports"} & service.keys()
    assert "${DB_PASSWORD" not in text
    assert out["services"]["db"]["environment"]["POSTGRES_PASSWORD"] == "${SERVICE_PASSWORD_64_DB}"
    assert "app:${SERVICE_PASSWORD_64_DB}@db" in out["services"]["api"]["environment"]["DATABASE_URL"]


def test_render_matches_bundle_services():
    _, out = rendered()
    assert out["services"].keys() == BUNDLE["services"].keys() - {"web"} | {WEB} and out["volumes"].keys() == BUNDLE["volumes"].keys()
    for name, original in BUNDLE["services"].items():
        copy = out["services"][WEB if name == "web" else name]
        for key in original.keys() - {"environment", "ports"}:
            assert copy[key] == original[key], (name, key)
        assert copy.get("environment", {}).keys() == original.get("environment", {}).keys()


def test_input_is_not_changed():
    before = yaml.safe_dump(BUNDLE)
    rendered(OWN)
    assert yaml.safe_dump(BUNDLE) == before


def test_only_web_is_reachable_from_outside():
    _, out = rendered(OWN)
    assert out["networks"] == {"traefik_web": {"external": True}}
    assert {n for n, s in out["services"].items() if "networks" in s or "labels" in s} == {WEB}
    labels = dict(x.split("=", 1) for x in out["services"][WEB]["labels"])
    r = "traefik.http.routers.biz-duc-anh-live"
    assert labels == {
        "traefik.enable": "true", "traefik.docker.network": "traefik_web",
        f"{r}.rule": "Host(`duc-anh.chay.example.vn`)", f"{r}.entrypoints": "websecure", f"{r}.tls": "true",
        f"{r}.tls.certresolver": "le", "traefik.http.services.biz-duc-anh-live.loadbalancer.server.port": "80"}


def test_defaults_fit_the_proxy_of_coolify_itself():
    _, out = rendered()
    assert "networks" not in out and "networks" not in out["services"][WEB]
    labels = out["services"][WEB]["labels"]
    assert "traefik.http.routers.biz-duc-anh-live.entrypoints=https" in labels
    assert "traefik.http.routers.biz-duc-anh-live.tls.certresolver=letsencrypt" in labels
    assert not [x for x in labels if x.startswith("traefik.docker.network")]


@pytest.mark.parametrize("host", ["a`) || Host(`b.vn", "a b.vn", "", "a.vn/x", "a.vn:443"])
def test_bad_host_refused(host):
    with pytest.raises(ValueError):
        rendered(host=host)
