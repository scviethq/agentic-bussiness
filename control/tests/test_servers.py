import uuid

import pytest
import sqlalchemy as sa

from control import servers
from control.db import run_migrations
from deploy_driver.base import DriverError
from control.drivers.coolify import CoolifyDriver
from control.drivers.coolify_compose import Route
from deploy_driver.local_compose import LocalComposeDriver
from control.models import Server


@pytest.fixture
def server_sg(engine):
    with engine.begin() as c:
        c.execute(sa.text("INSERT INTO registry.server (key, name, driver, country, image_prefix) "
                          "VALUES ('sg', 'Singapore', 'local', 'SG', 'agentic')"))
    return "sg"


def test_local_server_is_there(client):
    assert client.get("/api/servers").json() == [
        {"key": "local", "name": "Máy này", "country": "VN", "is_default": True}]


def test_business_goes_to_default_server(client, create_business):
    assert create_business()["instance"]["server"] == "local"


def test_business_on_chosen_server(client, create_business, server_sg):
    assert create_business(server="sg")["instance"]["server"] == "sg"


def test_unknown_server_422(client):
    r = client.post("/api/businesses", json={"name": "Công ty Thử", "slug": "cong-ty-thu", "server": "khong-co",
                                             "business_types": ["retail"], "modules": ["sales"]})
    assert r.status_code == 422 and r.json()["detail"] == "Không có server khong-co"


def test_publish_blocked_outside_vietnam(client, starter, create_business, server_sg, engine):  # K14
    create_business(server="sg")
    r = client.post("/api/businesses/duc-anh/publish")
    assert r.status_code == 422 and "ngoài Việt Nam" in r.json()["detail"]
    with engine.connect() as c:
        assert c.execute(sa.text("SELECT count(*) FROM design.release")).scalar_one() == 0
        assert c.execute(sa.text("SELECT status, operation FROM registry.instance")).one() == ("draft", None)
    assert starter.started == []


def test_publish_uses_current_bundle_version(client, create_business):
    client.app.state.settings = client.app.state.settings.model_copy(update={"bundle_version": "0.1.0"})
    create_business()
    client.app.state.settings = client.app.state.settings.model_copy(update={"bundle_version": "0.2.0"})
    r = client.post("/api/businesses/duc-anh/publish")
    assert r.json()["instance"]["bundle_version"] == r.json()["instance"]["latest_version"] == "0.2.0"


def test_make_driver(settings):
    assert isinstance(servers.make_driver(Server(key="local", driver="local"), settings, None), LocalComposeDriver)


def coolify_server(**kw) -> Server:
    return Server(key="vn-1", driver="coolify", coolify_url="https://coolify.example.vn", coolify_server_uuid="s1",
                  coolify_project_uuid="p1", coolify_environment="production", **kw)


def test_make_coolify_driver(settings, monkeypatch):
    monkeypatch.setenv("COOLIFY_TOKEN_VN_1", " 3|bi-mat\n")
    driver = servers.make_driver(coolify_server(), settings, None)
    assert isinstance(driver, CoolifyDriver) and driver.route == Route()
    own = servers.make_driver(coolify_server(proxy_network="traefik_web", proxy_entrypoint="websecure",
                                             proxy_cert_resolver="le"), settings, None)
    assert own.route == Route("traefik_web", "websecure", "le")


@pytest.mark.parametrize("value", [None, "", "  "])
def test_coolify_driver_needs_token(settings, monkeypatch, value):
    monkeypatch.delenv("COOLIFY_TOKEN_VN_1", raising=False)
    if value is not None:
        monkeypatch.setenv("COOLIFY_TOKEN_VN_1", value)
    with pytest.raises(DriverError, match="COOLIFY_TOKEN_VN_1"):
        servers.make_driver(coolify_server(), settings, None)


@pytest.fixture
def cli(database_url, monkeypatch, capsys):
    monkeypatch.setenv("DATABASE_URL", database_url)

    def run(*args):
        code = servers.main(list(args))
        return code, capsys.readouterr()

    return run


def test_add_and_list_servers(cli, session):
    code, out = cli("add", "vn-1", "--name", "Hà Nội 1", "--driver", "coolify", "--country", "VN",
                    "--base-domain", "chay.example.vn", "--image-prefix", "ghcr.io/example",
                    "--coolify-url", "https://coolify.example.vn", "--coolify-server-uuid", "s1",
                    "--coolify-project-uuid", "p1", "--coolify-environment", "production",
                    "--proxy-network", "traefik_web", "--proxy-entrypoint", "websecure", "--proxy-cert-resolver", "le")
    assert code == 0 and "COOLIFY_TOKEN_VN_1" in out.out
    server = session.get(Server, "vn-1")
    assert (server.driver, server.country, server.base_domain) == ("coolify", "VN", "chay.example.vn")
    assert (server.proxy_network, server.proxy_entrypoint, server.proxy_cert_resolver) == ("traefik_web", "websecure", "le")
    _, out = cli("list")
    assert "vn-1" in out.out and "local" in out.out


COOLIFY = ("vn-1", "--name", "x", "--driver", "coolify", "--country", "VN", "--coolify-url", "http://127.0.0.1:8000",
           "--coolify-server-uuid", "s1", "--coolify-project-uuid", "p1", "--coolify-environment", "production")


@pytest.mark.parametrize("args,message", [
    (("local", "--name", "x", "--driver", "local", "--country", "VN"), "đã có"),
    (("Vn_1", "--name", "x", "--driver", "local", "--country", "VN"), "Khóa server"),
    (("vn-1", "--name", "x", "--driver", "local", "--country", "Vietnam"), "Mã nước"),
    (("vn-1", "--name", "x", "--driver", "coolify", "--country", "VN"), "--coolify-url"),
    ((*COOLIFY, "--base-domain", "https://chay.example.vn"), "Tên miền"),
    ((*COOLIFY, "--base-domain", "chay.example.vn", "--coolify-url", "http://coolify.example.vn"), "https"),
])
def test_bad_server_refused(cli, args, message):
    code, out = cli("add", *args)
    assert code == 1 and message in out.err


@pytest.mark.parametrize("url", ["http://coolify:8080", "http://coolify-proxy:8080/", "https://coolify.example.vn"])
def test_coolify_reached_over_the_servers_own_network(cli, url):
    assert cli("add", *COOLIFY, "--base-domain", "chay.example.vn", "--coolify-url", url)[0] == 0


@pytest.mark.parametrize("url", ["http://coolify.example.vn", "http://10.0.0.5:8080", "http://user@coolify:8080",
                                 "http://coolify:8080@example.vn", "http://coolify", "http://167772165:8080",
                                 "http://0x0a000005:8080", "http://coolify:8080/x", "http://coolify:8080\n"])
def test_token_never_leaves_over_plain_http(cli, url):
    code, out = cli("add", *COOLIFY, "--base-domain", "chay.example.vn", "--coolify-url", url)
    assert code == 1 and "https" in out.err


def test_remove_server(cli, session):
    try:
        assert cli("remove", "local")[0] == 0
        assert session.get(Server, "local") is None
        code, out = cli("remove", "local")
        assert code == 1 and "Không có server" in out.err
    finally:
        session.rollback()
        session.merge(Server(key="local", name="Máy này", driver="local", country="VN", image_prefix="agentic"))
        session.commit()


def test_server_with_a_business_is_kept(cli, business, session):
    code, out = cli("remove", "local")
    assert code == 1 and "duc-anh" in out.err
    assert session.get(Server, "local") is not None


def test_token_is_not_an_argument(cli):
    with pytest.raises(SystemExit):
        cli("add", "vn-1", "--name", "x", "--driver", "local", "--country", "VN", "--coolify-token", "bi-mat")


def test_migration_0002_keeps_existing_rows(empty_database_url):
    run_migrations(empty_database_url, "0001_init")
    engine = sa.create_engine(empty_database_url)
    ids = {status: uuid.uuid4() for status in ("running", "provisioning")}
    with engine.begin() as c:
        for i, (status, iid) in enumerate(ids.items()):
            c.execute(sa.text("INSERT INTO registry.business (id, slug, name) VALUES (:b, :s, 'Công ty')"),
                      {"b": iid, "s": f"cty-{i}"})
            c.execute(sa.text("INSERT INTO registry.instance (id, business_id, environment, status, driver, port, url, "
                              "bundle_version) VALUES (:b, :b, 'live', :st, 'local', :p, 'http://x', '0.1.0')"),
                      {"b": iid, "st": status, "p": 20000 + i})
    run_migrations(empty_database_url)
    with engine.connect() as c:
        rows = {r.status: r for r in c.execute(sa.text("SELECT * FROM registry.instance"))}
    engine.dispose()
    kept = rows["running"]
    assert (kept.id, kept.port, kept.url, kept.bundle_version) == (ids["running"], 20000, "http://x", "0.1.0")
    assert (kept.server_key, kept.operation, kept.operation_args) == ("local", None, {})
    assert rows["provisioning"].operation == "provision"  # để bộ quét vẫn nhặt được bản đang dựng dở
