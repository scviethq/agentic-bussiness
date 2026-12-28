"""CoolifyDriver với một Coolify giả. Cách trả lời của nó chép từ Coolify 4.7.13 thật, xem docs/van-hanh/coolify.md."""
import base64
import json
import logging
import re
import shlex
from dataclasses import replace
from pathlib import Path

import httpx
import pytest
import yaml

from control.drivers.base import DriverError, InstanceSpec, RestoreRefused
from control.drivers.coolify import CoolifyDriver
from control.drivers.coolify_compose import Route

REPO = Path(__file__).resolve().parents[2]
REAL = json.loads((Path(__file__).parent / "fixtures/coolify/service.json").read_text(encoding="utf-8"))
TOKEN = "3|bi-mat-khong-duoc-lo"
PROJECT = "biz-duc-anh-live"
SPEC = InstanceSpec(project=PROJECT, instance_id="inst-1", business_name='Xưởng #1 "A" $5', port=None,
                    bundle_version="0.2.0", release_public_keys=("k1", "k2"), image_prefix="ghcr.io/example",
                    url="https://duc-anh.chay.example.vn")


class FakeCoolify:
    """Coolify và server đứng sau nó. Thời gian trôi khi driver gọi sleep."""

    def __init__(self):
        self.version = "4.7.13"
        self.services: dict[str, dict] = {}
        self.calls: list[tuple[str, str]] = []
        self.images = {"0.1.0", "0.2.0", "0.3.0"}
        self.now = 0.0
        self.jobs: list[tuple[float, callable]] = []
        self.results: dict[str, str] = {}
        self.shell = lambda argv: (0, "", "")  # chạy lệnh trong container sao lưu
        self.lose_next_create = False
        self.serve_results = True
        self.boot_seconds = 20
        self.busy_until, self.retry_after, self.refused = 0.0, "50", 0

    # ---- thời gian ----

    def sleep(self, seconds: float) -> None:
        self.now += seconds
        due = [j for j in self.jobs if j[0] <= self.now]
        self.jobs = [j for j in self.jobs if j[0] > self.now]
        for _, job in due:
            job()

    def after(self, seconds: float, job) -> None:
        self.jobs.append((self.now + seconds, job))

    # ---- API ----

    def __call__(self, request: httpx.Request) -> httpx.Response:
        url, method = request.url, request.method
        if url.host != "coolify.example.vn":
            return self.instance(url)
        assert request.headers["authorization"] == f"Bearer {TOKEN}"
        path = url.path.removeprefix("/api/v1")
        if self.now < self.busy_until:
            self.refused += 1
            return httpx.Response(429, headers={"Retry-After": self.retry_after}, json={"message": "Too Many Attempts."})
        self.calls.append((method, path))
        body = json.loads(request.content) if request.content else {}
        if path == "/version":
            return httpx.Response(200, text=self.version)
        if path == "/services" and method == "GET":
            return httpx.Response(200, json=[self.view(u) for u in self.services])
        if path == "/services":
            assert re.fullmatch(r"[\w\s\-.]+", body["description"])  # Coolify không nhận dấu ":" ở đây
            uuid = f"svc{len(self.calls)}"
            self.services[uuid] = {"name": body["name"], "description": body["description"], "status": "exited",
                                   "env": {}, "compose": body["docker_compose_raw"], "live": None, "tasks": {}, "body": body}
            if self.lose_next_create:
                self.lose_next_create = False
                raise httpx.ReadTimeout("mất câu trả lời", request=request)
            return httpx.Response(201, json={"uuid": uuid, "domains": []})
        uuid, _, rest = path.removeprefix("/services/").partition("/")
        s = self.services.get(uuid)
        if s is None:
            return httpx.Response(404, json={"message": "Service not found."})
        return self.on_service(uuid, s, method, rest, body, dict(url.params))

    def view(self, uuid: str) -> dict:
        s = self.services[uuid]
        return {**REAL, "uuid": uuid, "name": s["name"], "description": s["description"], "status": s["status"]}

    def on_service(self, uuid, s, method, rest, body, params):
        if rest == "" and method == "GET":
            return httpx.Response(200, json=self.view(uuid))
        if rest == "" and method == "PATCH":
            s["compose"] = body.get("docker_compose_raw", s["compose"])
            s["description"] = body.get("description", s["description"])
            return httpx.Response(200, json={"uuid": uuid, "domains": []})
        if rest == "" and method == "DELETE":
            s["deleted_with"] = params
            del self.services[uuid]
            return httpx.Response(200, json={"message": "Service deletion request queued."})
        if rest == "envs/bulk":
            for e in body["data"]:
                s["env"][e["key"]] = e
            return httpx.Response(201, json=[{"key": e["key"]} for e in body["data"]])
        if rest == "start" and s["status"].startswith("running"):
            return httpx.Response(400, json={"message": "Service is already running."})
        if rest == "restart":
            s["restart_params"] = params
            self.after(2, lambda: self.begin(s))
            return httpx.Response(200, json={"message": "Service restarting request queued."})
        if rest == "stop":
            s["stop_params"] = params
            if s["status"] == "exited":
                return httpx.Response(400, json={"message": "Service is already stopped."})
            self.after(4, lambda: s.update(status="exited", live=None))
            return httpx.Response(200, json={"message": "Service stopping request queued."})
        if rest == "scheduled-tasks":
            assert body["enabled"] is False
            s["tasks"]["t1"] = {**body, "runs": []}
            return httpx.Response(201, json={"uuid": "t1"})
        if rest == "scheduled-tasks/t1/execute":
            self.after(3, lambda: self.execute(s))
            return httpx.Response(200, json={"message": "Scheduled task execution queued."})
        if rest == "scheduled-tasks/t1/executions":
            return httpx.Response(200, json=s["tasks"]["t1"]["runs"])
        if rest == "scheduled-tasks/t1" and method == "DELETE":
            del s["tasks"]["t1"]
            return httpx.Response(200, json={"message": "Scheduled task deleted."})
        raise AssertionError((method, rest))

    def begin(self, s) -> None:
        env = {k: e["value"] for k, e in s["env"].items()}
        if env["BUNDLE_VERSION"] not in self.images:
            return  # kéo image hỏng: không đổi gì, và API không cho biết
        s["status"], s["live"] = "starting:unhealthy", None
        self.after(self.boot_seconds, lambda: s.update(status="running:unknown", live=env))

    def execute(self, s) -> None:
        run = {"status": "skipped", "finished_at": "2026-12-28T05:53:26.000000Z"}
        s["tasks"]["t1"]["runs"].append(run)
        if s["live"] is None:
            return
        script, name, *argv = shlex.split(s["tasks"]["t1"]["command"])
        assert script == "result.sh" and re.fullmatch("[0-9a-f]{64}", name)
        code, out, err = self.shell(argv)
        self.results[name] = "\n".join([str(code), *(base64.b64encode(x.encode()).decode() for x in (out, err)), ""])
        run["status"] = "success" if code == 0 else "failed"

    def instance(self, url: httpx.URL) -> httpx.Response:
        s = next((s for s in self.services.values() if s["description"] == url.host), None)
        if s is None or s["live"] is None:
            return httpx.Response(502, text="Bad Gateway")
        if url.path == "/api/health":
            return httpx.Response(200, json={"status": "ok", "instance_id": s["live"]["INSTANCE_ID"],
                                             "bundle_version": s["live"]["BUNDLE_VERSION"],
                                             "deploy_id": s["live"]["DEPLOY_ID"]})
        name = url.path.removeprefix("/internal/results/")
        if self.serve_results and name in self.results:
            return httpx.Response(200, text=self.results[name])
        return httpx.Response(404)

    @property
    def only(self) -> dict:
        (s,) = self.services.values()
        return s


@pytest.fixture
def coolify():
    return FakeCoolify()


@pytest.fixture
def driver(coolify):
    return CoolifyDriver("https://coolify.example.vn", TOKEN, "s1", "p1", "production", REPO / "bundle",
                         Route(network="traefik_web"), http=httpx.Client(transport=httpx.MockTransport(coolify)),
                         sleep=coolify.sleep, clock=lambda: coolify.now)


def test_create_deploys_the_bundle(driver, coolify):
    driver.create(SPEC)
    s = coolify.only
    assert s["live"]["BUNDLE_VERSION"] == "0.2.0" and driver.status(PROJECT) == "running"
    assert (s["body"]["server_uuid"], s["body"]["project_uuid"], s["body"]["environment_name"]) == ("s1", "p1", "production")
    assert s["body"]["instant_deploy"] is False
    compose = yaml.safe_load(base64.b64decode(s["compose"]))
    assert "traefik.http.routers.biz-duc-anh-live.rule=Host(`duc-anh.chay.example.vn`)" in compose["services"]["web"]["labels"]
    (uuid,) = coolify.services
    assert s["live"]["API_HOST"] == f"api-{uuid}"  # tên "api" có thể trùng app khác trên cùng mạng của Traefik
    assert s["live"]["IMAGE_PREFIX"] == "ghcr.io/example" and s["live"]["RELEASE_PUBLIC_KEYS"] == "k1,k2"
    assert s["restart_params"] == {"latest": "true"}


def test_business_name_sent_as_literal(driver, coolify):  # Điểm soát 12
    driver.create(SPEC)
    env = coolify.only["env"]
    assert env["BUSINESS_NAME"]["value"] == 'Xưởng #1 "A" $5' and all(e["is_literal"] is True for e in env.values())


def test_line_breaks_in_business_name_become_spaces(driver, coolify):
    driver.create(replace(SPEC, business_name="A\r\nB"))
    assert coolify.only["env"]["BUSINESS_NAME"]["value"] == "A  B"


def test_create_after_lost_response_reuses_service(driver, coolify):  # Điểm soát 10
    coolify.lose_next_create = True
    with pytest.raises(DriverError):
        driver.create(SPEC)
    driver.create(SPEC)
    assert coolify.only["live"]


def test_two_services_with_one_name_is_an_error(driver, coolify):
    driver.create(SPEC)
    coolify.services["ban-sao"] = dict(coolify.only)
    with pytest.raises(DriverError, match="hai dịch vụ"):
        driver.create(SPEC)


def test_start_ok_but_old_version_still_up_is_an_error(driver, coolify):  # Điểm soát 2 và 11
    driver.create(SPEC)
    begin = coolify.now
    with pytest.raises(DriverError, match="0.9.9") as e:
        driver.create(replace(SPEC, bundle_version="0.9.9"))
    assert "https://coolify.example.vn" in e.value.reason
    assert coolify.now - begin < 120  # biết sớm, không chờ hết giờ
    assert coolify.only["live"]["BUNDLE_VERSION"] == "0.2.0"


def test_same_version_again_waits_for_the_new_containers(driver, coolify):
    """Khôi phục xong gọi create cùng phiên bản để chạy lại migrate: không được nhầm container cũ là đã xong."""
    driver.create(SPEC)
    first = coolify.only["live"]["DEPLOY_ID"]
    driver.create(SPEC)
    assert coolify.only["live"]["DEPLOY_ID"] != first and not coolify.jobs


def test_slow_pull_is_waited_for_and_heartbeats_go_on(driver, coolify):
    coolify.boot_seconds = 400
    beats = []
    driver.create(SPEC, beat=lambda: beats.append(coolify.now))
    assert coolify.only["live"] and max(b - a for a, b in zip(beats, beats[1:])) <= 5


def test_too_many_calls_waits_as_told(driver, coolify):
    """Coolify chỉ nhận 200 lời gọi mỗi phút cho mỗi tài khoản; nâng cả nhóm dễ chạm mức này."""
    driver.create(SPEC)
    coolify.busy_until = coolify.now + 45
    beats = []
    driver.stop(PROJECT, beat=lambda: beats.append(coolify.now))
    assert coolify.refused == 1 and driver.status(PROJECT) == "stopped"
    assert max(b - a for a, b in zip(beats, beats[1:])) <= 5


def test_too_many_calls_for_too_long_is_an_error(driver, coolify):
    coolify.busy_until, coolify.retry_after = 10_000, "unknown"
    with pytest.raises(DriverError, match="429"):
        driver.stop(PROJECT)
    assert coolify.now <= 200


def test_never_ready_ends_in_error(driver, coolify):
    coolify.boot_seconds = 10_000
    with pytest.raises(DriverError):
        driver.create(SPEC)
    assert coolify.now < 600  # activity chỉ có 10 phút


def test_waits_for_running_start_before_a_new_one(driver, coolify):
    driver.create(SPEC)
    coolify.only["status"] = "starting:unhealthy"
    coolify.after(30, lambda: coolify.only.update(status="running:unknown"))
    n = len(coolify.calls)
    driver.create(replace(SPEC, bundle_version="0.3.0"))
    restart = next(i for i, (_, p) in enumerate(coolify.calls[n:]) if p.endswith("/restart"))
    assert restart > 10 and coolify.only["live"]["BUNDLE_VERSION"] == "0.3.0"


def test_remove_keeps_service_and_never_calls_delete(driver, coolify):
    driver.create(SPEC)
    driver.destroy(PROJECT, remove_data=False)
    assert driver.status(PROJECT) == "stopped" and coolify.only["stop_params"] == {"docker_cleanup": "false"}
    assert "DELETE" not in {m for m, p in coolify.calls if "scheduled-tasks" not in p}
    driver.stop(PROJECT)  # dừng lần nữa không phải lỗi


def test_purge_deletes_volumes_but_not_images_of_others(driver, coolify):
    driver.destroy(PROJECT, remove_data=True)  # chưa từng tạo
    driver.create(SPEC)
    s = coolify.only
    driver.destroy(PROJECT, remove_data=True)
    assert s["deleted_with"] == {"delete_volumes": "true", "docker_cleanup": "false"}
    assert driver.status(PROJECT) == "missing"


@pytest.mark.parametrize("coolify_says,ours", [
    ("running:healthy", "running"), ("running:unknown", "running"), ("running:unhealthy", "unhealthy"),
    ("running:starting", "unhealthy"), ("starting:unhealthy", "unhealthy"), ("degraded:unhealthy", "unhealthy"),
    ("exited", "stopped"), ("exited:unhealthy", "stopped"), (None, "unhealthy")])
def test_status_words(driver, coolify, coolify_says, ours):
    driver.create(SPEC)
    coolify.only["status"] = coolify_says
    assert driver.status(PROJECT) == ours


def test_backup_list_and_restore(driver, coolify):
    driver.create(SPEC)
    seen = []

    def shell(argv):
        seen.append(argv)
        return {"now": (0, "/backups/20261228T010203Z-go.sql.gz\n", ""),
                "list": (0, "20261228T010203Z-go.sql.gz\t512\n20261227T010203Z.sql.gz\t9\n", "")}.get(argv[1], (0, "", ""))

    coolify.shell = shell
    assert driver.backup(PROJECT, "go", keep="cu.sql.gz") == "20261228T010203Z-go.sql.gz"
    assert [(b.name, b.size) for b in driver.list_backups(PROJECT)] == [("20261228T010203Z-go.sql.gz", 512),
                                                                      ("20261227T010203Z.sql.gz", 9)]
    driver.restore(PROJECT, "20261227T010203Z.sql.gz; rm -rf /")
    assert seen == [["backup.sh", "now", "go", "cu.sql.gz"], ["backup.sh", "list"],
                    ["restore.sh", "20261227T010203Z.sql.gz; rm -rf /"]]
    assert coolify.only["tasks"] == {}


def test_empty_backup_list(driver, coolify):
    driver.create(SPEC)
    assert driver.list_backups(PROJECT) == []


def test_restore_refused_or_broken(driver, coolify):
    driver.create(SPEC)
    coolify.shell = lambda argv: (2, "", "Không khôi phục: file hỏng\n")
    with pytest.raises(RestoreRefused, match="file hỏng"):
        driver.restore(PROJECT, "x")
    coolify.shell = lambda argv: (1, "", "hỏng giữa chừng\n")
    with pytest.raises(DriverError, match="giữa chừng") as e:
        driver.restore(PROJECT, "x")
    assert not isinstance(e.value, RestoreRefused) and coolify.only["tasks"] == {}


def test_unreadable_result(driver, coolify):
    """web không trả lời: khôi phục đã xong thì vẫn là xong; khôi phục hỏng thì không được đoán là chưa đụng dữ liệu."""
    driver.create(SPEC)
    coolify.serve_results = False
    driver.restore(PROJECT, "x")
    with pytest.raises(DriverError, match="không đọc được"):
        driver.backup(PROJECT, "go")
    coolify.shell = lambda argv: (2, "", "")
    with pytest.raises(DriverError) as e:
        driver.restore(PROJECT, "x")
    assert not isinstance(e.value, RestoreRefused)


def test_command_on_stopped_or_missing_instance(driver, coolify):
    with pytest.raises(DriverError, match="Chưa có"):
        driver.backup(PROJECT, "go")
    driver.create(SPEC)
    driver.stop(PROJECT)
    with pytest.raises(DriverError, match="không chạy"):
        driver.backup(PROJECT, "go")


def test_command_longer_than_coolify_stores_is_refused_before_sending(driver, coolify):
    driver.create(SPEC)
    with pytest.raises(DriverError, match="255"):
        driver.run(PROJECT, ["sh", "-c", "x" * 200])
    assert coolify.only["tasks"] == {}


def test_token_never_in_error_or_log(coolify, driver, caplog):
    caplog.set_level(logging.DEBUG)

    def broken(request):
        if "/version" in request.url.path:
            return httpx.Response(200, text="4.7.13")
        return httpx.Response(500, text=f"lỗi với {request.headers['authorization']}")

    d = CoolifyDriver("https://coolify.example.vn", TOKEN, "s1", "p1", "production", REPO / "bundle", Route(),
                      http=httpx.Client(transport=httpx.MockTransport(broken)))
    with pytest.raises(DriverError) as e:
        d.create(SPEC)
    driver.create(SPEC)
    assert "500" in e.value.reason
    for text in (e.value.reason, repr(e.value), repr(d), str(vars(e.value)), caplog.text):
        assert "bi-mat" not in text
    assert e.value.__cause__ is None or "bi-mat" not in repr(e.value.__cause__)


def test_wrong_coolify_version_refused(driver, coolify):
    coolify.version = "4.8.0"
    with pytest.raises(DriverError, match="4.7.13.*4.8.0"):
        driver.create(SPEC)
    assert {p for _, p in coolify.calls} == {"/version"}


def test_unreachable_coolify(coolify):
    def down(request):
        raise httpx.ConnectError("tắt", request=request)

    d = CoolifyDriver("https://coolify.example.vn", TOKEN, "s1", "p1", "production", REPO / "bundle", Route(),
                      http=httpx.Client(transport=httpx.MockTransport(down)))
    with pytest.raises(DriverError, match="Không gọi được Coolify"):
        d.status(PROJECT)


def test_no_port_is_ever_used(driver):
    assert driver.holds_port(PROJECT, 20000) is False
