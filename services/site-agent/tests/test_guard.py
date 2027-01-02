from pathlib import Path

import pytest
import yaml
from deploy_driver.base import InstanceSpec

from site_agent import guard

BUNDLE = Path(__file__).resolve().parents[3] / "bundle"
GOOD = (BUNDLE / "compose.yaml").read_text(encoding="utf-8")
SPEC = InstanceSpec("biz-duc-anh-live", "i", "Đức Anh", None, "0.19.0", ("k",), "ghcr.io/x/y")


@pytest.mark.parametrize("path", [BUNDLE / "compose.yaml", *sorted((BUNDLE / "older").glob("*.yaml"))], ids=lambda p: p.name)
def test_every_bundle_we_ship_is_accepted(path):
    found = guard.check_compose(path.read_text(encoding="utf-8"))
    assert all("$" not in i for i in guard.images(found, SPEC))


def test_images_are_spelled_out():
    assert "ghcr.io/x/y/instance-api:0.19.0" in guard.images(guard.check_compose(GOOD), SPEC)


@pytest.mark.parametrize("service, change, said", [
    ("api", {"privileged": True}, "privileged"),
    ("api", {"ports": ["80:80"]}, "ports"),
    ("api", {"network_mode": "host"}, "network_mode"),
    ("api", {"cap_add": ["SYS_ADMIN"]}, "cap_add"),
    ("api", {"env_file": ["/etc/passwd"]}, "env_file"),
    ("api", {"volumes": ["/:/host"]}, "chỉ được gắn volume"),
    ("api", {"volumes": ["/var/run/docker.sock:/var/run/docker.sock"]}, "chỉ được gắn volume"),
    ("api", {"volumes": ["./x:/x"]}, "chỉ được gắn volume"),
    ("api", {"volumes": [{"type": "bind", "source": "/", "target": "/host"}]}, "chỉ được gắn volume"),
    ("api", {"volumes": ["khac:/x"]}, "chỉ được gắn volume"),
    ("api", {"volumes": ["secrets:/x:rw,z"]}, "chỉ được gắn volume"),
    ("api", {"image": "evil/tool:1"}, "image lạ"),
    ("api", {"image": "${IMAGE_PREFIX:-agentic}/instance-api:latest"}, "image lạ"),
    ("api", {"image": "postgres:17\nx"}, "image lạ"),
    ("backup", {"tmpfs": ["/x:exec"]}, "tmpfs"),
])
def test_what_a_bundle_may_not_ask_for(service, change, said):
    compose = yaml.safe_load(GOOD)
    compose["services"][service].update(change)
    with pytest.raises(guard.Refused, match=said):
        guard.check_compose(yaml.safe_dump(compose))


@pytest.mark.parametrize("change", [
    {"volumes": {"pgdata": {"driver_opts": {"type": "none", "o": "bind", "device": "/"}}}},
    {"networks": {"x": {"external": True}}}, {"include": ["/x.yaml"]}, {"configs": {"x": {"file": "/etc/shadow"}}},
])
def test_top_level_is_closed_too(change):
    with pytest.raises(guard.Refused):
        guard.check_compose(yaml.safe_dump({**yaml.safe_load(GOOD), **change}))


@pytest.mark.parametrize("text", ["", "[]", "services: {}", "a: [", "services: {web: null}"])
def test_rubbish(text):
    with pytest.raises(guard.Refused):
        guard.check_compose(text)


@pytest.mark.parametrize("change", [{"project": "agentic-site"}, {"project": "biz-../x"}, {"image_prefix": "evil"}, {"bundle_version": "1 --x"}])
def test_spec_is_checked(change):
    from dataclasses import replace

    guard.check_spec(SPEC, "ghcr.io/x/y")
    with pytest.raises(guard.Refused):
        guard.check_spec(replace(SPEC, **change), "ghcr.io/x/y")
