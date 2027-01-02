"""Dựng đúng gói deploy/studio trên máy: cùng compose.yaml, chỉ thêm một port nội bộ và hai mạng riêng cho lần test.

Cần image: bundle/build.sh test && deploy/studio/build.sh test
"""
import json
import subprocess
import time
import uuid
from types import SimpleNamespace

import httpx
import pytest

from control import new_env
from login.second_step import code_at

from .harness import REPO, docker, free_port, wait_until

pytestmark = pytest.mark.e2e

PACKAGE = REPO / "deploy/studio"
ADMIN, PASSWORD = "admin@example.vn", "một câu dài dễ nhớ"
TOKEN = "3|token-gia-cua-coolify"
IMAGE = "agentic/control-api:test"

# Coolify giả: đúng phiên bản, không có dịch vụ nào, chỉ nhận đúng token.
COOLIFY = """
import http.server
class H(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        ok = self.headers["Authorization"] == "Bearer %s"
        self.send_response(200 if ok else 401); self.end_headers()
        self.wfile.write(b"4.7.13" if self.path.endswith("/version") else b"[]")
http.server.HTTPServer(("", 8080), H).serve_forever()
""" % TOKEN


@pytest.fixture(scope="module")
def stack(tmp_path_factory):
    tmp = tmp_path_factory.mktemp("studio")
    name, port = f"test-studio-{uuid.uuid4().hex[:8]}", free_port()
    origin = f"http://localhost:{port}"
    with pytest.MonkeyPatch.context() as m:
        m.setenv("BUNDLE_VERSION", "test")
        out = tmp / "out"
        with out.open("w") as f:
            m.setattr("sys.stdout", f)
            assert new_env.main(["--origin", origin, "--default-server", "tino", "--proxy-network", f"{name}-proxy",
                                 "--proxy-entrypoint", "websecure", "--proxy-cert-resolver", "le"]) == 0
    (tmp / ".env").write_text(out.read_text() + f"COOLIFY_NETWORK={name}-coolify\n")
    (tmp / "coolify.env").write_text(f"COOLIFY_TOKEN_TINO={TOKEN}\n")
    (tmp / "compose.yaml").write_text((PACKAGE / "compose.yaml").read_text())
    (tmp / "ports.yaml").write_text(f'services: {{studio-web: {{ports: ["127.0.0.1:{port}:80"]}}}}\n')

    def compose(*args: str, check: bool = True) -> str:
        r = subprocess.run(["docker", "compose", "-p", name, "-f", "compose.yaml", "-f", "ports.yaml", *args], cwd=tmp,
                           capture_output=True, text=True)
        assert r.returncode == 0 or not check, r.stderr[-3000:]
        return r.stdout.strip()

    def link(email: str, *more: str) -> str:
        return compose("exec", "-T", "studio-api", "python", "-m", "control.users", "invite", email, *more).splitlines()[-1]

    def browser() -> httpx.Client:
        return httpx.Client(base_url=origin, headers={"Origin": origin}, timeout=30)

    s = SimpleNamespace(name=name, origin=origin, compose=compose, link=link, browser=browser,
                        sql=lambda q: compose("exec", "-T", "studio-db", "psql", "-U", "control", "-tAc", q))
    for net in ("proxy", "coolify"):
        docker("network", "create", f"{name}-{net}")
    try:
        compose("up", "-d", "--wait")
        s.admin = browser()
        token = link(ADMIN, "--admin").rpartition("/")[2]
        r = s.admin.post("/api/password", json={"token": token, "password": PASSWORD})
        assert r.status_code == 200 and r.json()["next"] == "setup", r.text
        setup = s.admin.post("/api/second-step/setup").json()
        r = s.admin.post("/api/second-step", json={"code": code_at(setup["secret"], int(time.time()) // 30), "held": setup["held"]})
        assert r.status_code == 200, r.text
        yield s
    finally:
        docker("rm", "-fv", f"{name}-coolify-gia", check=False)
        compose("down", "-v", "--remove-orphans", check=False)
        for net in ("proxy", "coolify"):
            docker("network", "rm", f"{name}-{net}", check=False)
    assert name not in docker("ps", "-a", "--format", "{{.Names}}") + docker("volume", "ls", "-q")


def inspect(stack, service: str, what: str):
    return json.loads(docker("inspect", "-f", "{{json %s}}" % what, stack.compose("ps", "-aq", service)))


def test_login_through_the_front_door(stack):
    ba = stack.browser()
    wrong = ba.post("/api/login", json={"email": ADMIN, "password": "sai"})
    assert wrong.status_code == 401 and wrong.json()["detail"] == "Email hoặc mật khẩu không đúng"
    assert ba.post("/api/login", json={"email": ADMIN, "password": PASSWORD}).json()["next"] == "code"
    assert ba.get("/api/catalog").status_code == 401  # bộ cài mới bật sẵn xác thực hai bước
    assert stack.admin.get("/api/me").json()["is_admin"] is True
    assert stack.admin.get("/api/catalog").headers["cache-control"] == "no-store"


def test_pages_and_headers(stack):
    web = stack.browser()
    page = web.get("/")
    asset = page.text.split('src="')[1].split('"')[0]
    assert page.headers["cache-control"] == "no-cache" and "<title>" in page.text
    assert "immutable" in web.get(asset).headers["cache-control"]
    missing = web.get("/assets/khong-co.js")
    assert missing.status_code == 404 and "cache-control" not in missing.headers
    for r in (page, missing, web.get("/api/me")):
        assert r.headers["content-security-policy"].startswith("default-src 'self'; frame-ancestors 'none'")
        assert r.headers["strict-transport-security"] == "max-age=31536000"
        assert r.headers["x-content-type-options"] == "nosniff" and r.headers["referrer-policy"] == "no-referrer"
    assert web.get("/api/docs").status_code == 404


def test_attempts_are_counted_per_real_caller(stack):
    def wrong(ip):
        return stack.browser().post("/api/login", json={"email": "lan@example.vn", "password": "sai"},
                                    headers={"X-Real-IP": ip}).status_code
    assert [wrong("203.0.113.1") for _ in range(6)] == [401] * 5 + [429]
    assert wrong("203.0.113.2") == 401


def test_neighbours_on_the_shared_networks_reach_only_the_front_door(stack):
    probe = """
import socket, sys
for target in sys.argv[1:]:
    host, port = target.split(":")
    try: socket.create_connection((host, int(port)), 3).close(); print(target)
    except OSError: pass
"""
    ips = {s: [n["IPAddress"] for n in inspect(stack, s, ".NetworkSettings.Networks").values()]
           for s in ("studio-db", "studio-api", "studio-temporal")}
    ports = {"studio-db": 5432, "studio-api": 8000, "studio-temporal": 7233}
    inside = [f"{h}:{ports[s]}" for s in ports for h in (s, *ips[s])]
    for net in ("proxy", "coolify"):
        reached = docker("run", "--rm", "--network", f"{stack.name}-{net}", IMAGE, "python", "-c", probe,
                         "studio-web:80", *inside).split()
        assert reached == (["studio-web:80"] if net == "proxy" else [])
    assert set(inspect(stack, "studio-api", ".NetworkSettings.Networks")) == {f"{stack.name}_inner"}
    published = [s for s in stack.compose("config", "--services").split()
                 if inspect(stack, s, ".HostConfig.PortBindings")]
    assert published == ["studio-web"]


def test_each_service_holds_only_its_own_secrets(stack):
    def holds(service):
        env = " ".join(inspect(stack, service, ".Config.Env"))
        return {k for k in ("COOLIFY_TOKEN", "SIGNING_PRIVATE_KEY", "DATABASE_URL") if k in env}

    assert holds("studio-web") == set()
    assert holds("studio-ai") == set()
    assert holds("studio-api") == {"DATABASE_URL"}
    assert holds("studio-worker") == {"DATABASE_URL", "SIGNING_PRIVATE_KEY", "COOLIFY_TOKEN"}
    labels = inspect(stack, "studio-api", ".Config.Labels")
    assert not [k for k in labels if k.startswith("traefik")]


def test_assistant_answers_and_changes_nothing_until_accepted(stack):
    """Cổng AI chưa có khóa thì trả lời bằng model giả, nên không gọi ra ngoài."""
    at = "/api/businesses/thu-ai"
    assert stack.admin.post("/api/businesses", json={"name": "Công ty Thử AI", "slug": "thu-ai", "business_types": ["wholesale"], "modules": ["sales"],
                                                     "server": "local"}).status_code == 201
    assert stack.admin.post(f"{at}/design/example", json={"revision": 1}).status_code == 200
    assert stack.admin.get("/api/assistant").json()["down"] is None
    assert stack.admin.post(f"{at}/assist", json={"question": "Đổi mức chiết khấu tự duyệt thành 6%"}).status_code == 202
    wait_until(lambda: stack.admin.get(f"{at}/assist").json()[-1]["status"] != "running", timeout=20)
    turn = stack.admin.get(f"{at}/assist").json()[-1]

    def allowed():
        return stack.admin.get(f"{at}/design/doc").json()["doc"]["params"]["self_approve_max"]["default"]

    assert turn["fake"] and turn["proposal"]["changes"][0]["details"][0]["after"] == "6" and allowed() == 5
    assert stack.admin.post(f"{at}/assist/{turn['id']}/accept").status_code == 200 and allowed() == 6


def test_only_the_ai_part_can_reach_outside(stack):
    networks = {s: set(inspect(stack, s, ".NetworkSettings.Networks")) for s in ("studio-ai", "studio-api", "studio-db")}
    assert networks["studio-ai"] == {f"{stack.name}_inner", f"{stack.name}_ai-out"}
    assert networks["studio-api"] == networks["studio-db"] == {f"{stack.name}_inner"}
    stack.compose("exec", "-T", "studio-ai", "sh", "-c", "umask 077; echo x > /ai-secrets/thu && rm /ai-secrets/thu")  # người chạy ghi được khóa


def test_image_holds_nothing_extra(stack):
    files = docker("run", "--rm", IMAGE, "sh", "-c", "find /app; find / -xdev -name '.env*' -o -xdev -name .git; id -u")
    *files, uid = files.splitlines()
    assert uid == "10001"
    assert {f.split("/")[2] for f in files if f.count("/") >= 2} == {"control", "bundle"}
    assert not [f for f in files if "test" in f or "/.env" in f or "/.git" in f]


def test_image_carries_the_industry_templates(stack):
    out = docker("run", "--rm", "agentic/control-api:test", "python", "-c",
                 "from control import templates; print(*(f'{t.key}/{t.version}' for t in templates.latest()))")
    assert {"ban-le", "san-xuat-ban-buon"} <= {x.split("/")[0] for x in out.split()}


def test_image_can_check_a_design_and_go_back_to_an_old_version(stack):
    """Mẫu, danh mục phân hệ và compose của bản cũ đều phải nằm trong image, không chỉ ở máy phát triển."""
    code = """
from pathlib import Path
from blueprint import load_example
from core.catalog import load_catalog
from core.checks import check
from deploy_driver.base import compose_for
print([f for f in check(load_example("minh-phat"), load_catalog()) if f.blocking], compose_for(Path("bundle"), "0.3.0").read_text()[:0],
      compose_for(Path("bundle"), "0.3.0"), compose_for(Path("bundle"), "0.10.0"), compose_for(Path("bundle"), "0.19.0"))
"""
    assert docker("run", "--rm", IMAGE, "python", "-c", code) == "[]  bundle/older/0.3.0.yaml bundle/older/0.18.0.yaml bundle/compose.yaml"


def test_backup_can_be_read(stack):
    path = stack.compose("exec", "-T", "studio-backup", "backup.sh", "now", "thu")
    dump = stack.compose("exec", "-T", "studio-backup", "gunzip", "-c", path)
    assert ADMIN in dump and "CREATE TABLE registry.business" in dump


def runs(stack) -> list[tuple[str, str]]:
    raw = stack.compose("run", "--rm", "--no-deps", "-T", "--entrypoint", "temporal", "studio-temporal-namespace",
                        "workflow", "list", "-o", "json")
    return [(w["execution"]["runId"], w["status"]) for w in json.loads(raw) if w["type"]["name"] == "PurgeInstance"]


def test_work_in_progress_survives_a_crash(stack):
    stack.compose("exec", "-T", "studio-api", "python", "-m", "control.servers", "add", "tino", "--name", "Tino", "--driver",
                  "coolify", "--country", "VN", "--base-domain", "example.vn", "--coolify-url", "http://coolify:8080",
                  "--coolify-server-uuid", "s", "--coolify-project-uuid", "p", "--coolify-environment", "production")
    r = stack.admin.post("/api/businesses", json={"name": "Công ty Thử", "slug": "thu-lan", "business_types": ["wholesale"],
                                                  "modules": ["sales"]})
    assert r.status_code == 201, r.text
    stack.sql("UPDATE registry.instance SET status = 'removed', removed_at = now() - interval '40 days'")
    assert stack.admin.post("/api/businesses/thu-lan/purge", json={"confirm_name": "Công ty Thử"}).status_code == 202
    wait_until(lambda: runs(stack), timeout=20)  # worker đang gọi Coolify, mà Coolify chưa mở
    before = runs(stack)
    assert [status for _, status in before] == ["WORKFLOW_EXECUTION_STATUS_RUNNING"]

    stack.compose("kill", "-s", "KILL", "studio-temporal", "studio-worker", "studio-db")
    stack.compose("up", "-d", "--wait")
    assert runs(stack) == before
    docker("run", "-d", "--name", f"{stack.name}-coolify-gia", "--network", f"{stack.name}-coolify", "--network-alias",
           "coolify", IMAGE, "python", "-c", COOLIFY)

    def state() -> dict:
        return stack.admin.get("/api/businesses/thu-lan").json()["instance"]

    wait_until(lambda: state()["operation"] is None, timeout=120)
    assert state()["purged_at"] and state()["status_reason"] is None
    assert runs(stack) == [(before[0][0], "WORKFLOW_EXECUTION_STATUS_COMPLETED")]
