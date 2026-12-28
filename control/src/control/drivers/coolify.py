"""Chạy gói bundle/ trên một server qua API của Coolify. Hành vi của API đã thử thật, ghi ở docs/van-hanh/coolify.md.

Ba điều quyết định cách viết ở đây:
- Coolify trả lời ngay là "đã xếp hàng" và không báo khi hỏng. Vì vậy chỉ tin điều chính bản chạy trả lời: mỗi lần triển
  khai có một DEPLOY_ID riêng, /api/health trả lại đúng mã đó thì container mới đã lên.
- Token không có quyền read:sensitive, nên không đọc được đầu ra của lệnh chạy trong container. Lệnh chạy qua result.sh,
  kết quả đọc từ trang web của bản chạy bằng một tên ngẫu nhiên.
- DELETE làm mất mật khẩu CSDL, nên gỡ mà giữ dữ liệu chỉ là dừng.
"""
import base64
import re
import secrets
import shlex
import time
from collections.abc import Callable
from pathlib import Path

import httpx
import yaml

from control.drivers.base import BackupInfo, DriverError, InstanceSpec, RestoreRefused, Status
from control.drivers.coolify_compose import HOST_RE, Route, render

SUPPORTED_VERSION = "4.7.13"
POLL_SECONDS = 3
BUSY_SECONDS = 150  # Coolify nhận 200 lời gọi mỗi phút cho mỗi tài khoản; quá thì trả 429 và bảo chờ
DEPLOY_SECONDS = 9 * 60  # activity create_instance có 10 phút
SETTLED_SECONDS = 60  # Coolify không còn khởi động mà bản mới vẫn chưa trả lời lâu chừng này thì coi là hỏng
STOP_SECONDS = 5 * 60
COMMAND_SECONDS = 25 * 60  # activity sao lưu và khôi phục có 30 phút
COMMAND_CHARS = 255  # dài hơn thì Coolify trả 500 mà không nói vì sao
REASON_CHARS = 500
TASK_NAME = "agentic"

Beat = Callable[[], None]


def _no_beat() -> None:
    pass


class CoolifyDriver:
    def __init__(self, base_url: str, token: str, server_uuid: str, project_uuid: str, environment: str, bundle_dir: Path,
                 route: Route, http: httpx.Client | None = None, sleep: Callable[[float], None] = time.sleep,
                 clock: Callable[[], float] = time.monotonic):
        self.base_url = base_url.rstrip("/")
        self._token = token
        self.server_uuid, self.project_uuid, self.environment = server_uuid, project_uuid, environment
        self.bundle_dir = Path(bundle_dir)
        self.route = route
        self.http = http or httpx.Client(timeout=httpx.Timeout(20, connect=5))
        self.sleep, self.clock = sleep, clock
        self._version_checked = False

    # ---- gọi API ----

    def _clean(self, text: str) -> str:
        return text.replace(self._token, "***").strip()[-REASON_CHARS:]

    def _request(self, method: str, path: str, *, beat: Beat = _no_beat, **kw) -> httpx.Response:
        deadline = self.clock() + BUSY_SECONDS
        while True:
            r = self._send(method, path, **kw)
            told = r.headers.get("Retry-After", "")
            pause = int(told) + 1 if told.isascii() and told.isdigit() else 10
            if r.status_code != 429 or self.clock() + pause > deadline:
                return r
            for _ in range(pause):
                beat()
                self.sleep(1)

    def _send(self, method: str, path: str, **kw) -> httpx.Response:
        try:
            return self.http.request(method, f"{self.base_url}/api/v1{path}",
                                     headers={"Authorization": f"Bearer {self._token}", "Accept": "application/json"}, **kw)
        except httpx.HTTPError as e:
            # Không nối lỗi gốc vào: đối tượng request trong đó mang token.
            raise DriverError(self._clean(f"Không gọi được Coolify ở {self.base_url}: {type(e).__name__} {e}")) from None

    def _checked(self, method: str, path: str, *, ok: tuple[int, ...] = (), **kw) -> httpx.Response:
        r = self._request(method, path, **kw)
        if r.is_success or r.status_code in ok:
            return r
        raise DriverError(self._clean(f"Coolify từ chối {method} {path} ({r.status_code}): {r.text[:300]}"))

    def _call(self, method: str, path: str, **kw) -> httpx.Response:
        if not self._version_checked:
            version = self._checked("GET", "/version", beat=kw.get("beat", _no_beat)).text.strip().strip('"')
            if version != SUPPORTED_VERSION:
                raise DriverError(f"Chỉ dùng được với Coolify {SUPPORTED_VERSION}, server đang chạy {version[:40]}")
            self._version_checked = True
        return self._checked(method, path, **kw)

    def _find(self, project: str, beat: Beat = _no_beat) -> dict | None:
        found = [s for s in self._call("GET", "/services", beat=beat).json() if s["name"] == project]
        if len(found) > 1:
            raise DriverError(f"Coolify có hai dịch vụ cùng tên {project}. Hãy xem lại trên Coolify và xóa bản thừa")
        return found[0] if found else None

    def _panel(self) -> str:
        return f"Xem log của dịch vụ trên Coolify: {self.base_url}"

    def _wait(self, done: Callable[[], bool], seconds: float, beat: Beat) -> bool:
        deadline = self.clock() + seconds
        while True:
            beat()
            if done():
                return True
            if self.clock() >= deadline:
                return False
            self.sleep(POLL_SECONDS)

    def _word(self, uuid: str, beat: Beat) -> str:
        return self._call("GET", f"/services/{uuid}", beat=beat).json().get("status") or ""

    def _settle(self, uuid: str, beat: Beat) -> None:
        """Lần khởi động trước còn dở thì chờ nó xong: hai lệnh compose chạy chồng nhau trên một dự án sẽ phá nhau."""
        if not self._wait(lambda: not self._word(uuid, beat).startswith("starting"), STOP_SECONDS, beat):
            raise DriverError(f"Coolify vẫn đang khởi động bản chạy từ lần trước. {self._panel()}")

    # ---- dựng ----

    def create(self, spec: InstanceSpec, beat: Beat = _no_beat) -> None:
        if not spec.url:
            raise DriverError("Bản chạy trên Coolify cần địa chỉ trước khi tạo")
        host = spec.url.removeprefix("https://")
        compose = yaml.safe_load((self.bundle_dir / "compose.yaml").read_text(encoding="utf-8"))
        raw = base64.b64encode(render(compose, spec.project, host, self.route).encode()).decode()
        beat()
        service = self._find(spec.project, beat)
        # Tên miền nằm ở ô mô tả: sao lưu và khôi phục chỉ biết tên dự án mà vẫn cần địa chỉ của bản chạy.
        if service is None:
            uuid = self._call("POST", "/services", beat=beat, json={
                "name": spec.project, "description": host, "server_uuid": self.server_uuid,
                "project_uuid": self.project_uuid, "environment_name": self.environment, "instant_deploy": False,
                "docker_compose_raw": raw}).json()["uuid"]
        else:
            uuid = service["uuid"]
            self._settle(uuid, beat)
            self._call("PATCH", f"/services/{uuid}", beat=beat, json={"description": host, "docker_compose_raw": raw})
        beat()
        deploy_id = secrets.token_hex(8)
        values = {
            "INSTANCE_ID": spec.instance_id,
            "BUSINESS_NAME": re.sub(r"[\r\n]", " ", spec.business_name),
            "RELEASE_PUBLIC_KEYS": ",".join(spec.release_public_keys),
            "IMAGE_PREFIX": spec.image_prefix,
            "BUNDLE_VERSION": spec.bundle_version,
            "DEPLOY_ID": deploy_id,
            "API_HOST": f"api-{uuid}",
        }
        self._call("PATCH", f"/services/{uuid}/envs/bulk",
                   beat=beat, json={"data": [{"key": k, "value": v, "is_literal": True} for k, v in values.items()]})
        beat()
        # restart?latest=true: kéo image trước rồi mới thay container, kéo hỏng thì bản đang chạy không bị đụng.
        # "start" không dùng được: bản đang chạy thì Coolify từ chối.
        self._call("POST", f"/services/{uuid}/restart", params={"latest": "true"}, beat=beat)
        self._wait_deployed(uuid, spec, deploy_id, beat)

    def _answers(self, spec: InstanceSpec, deploy_id: str) -> bool:
        try:
            r = self.http.get(f"{spec.url}/api/health", timeout=5)
            health = r.json() if r.is_success else {}
        except (httpx.HTTPError, ValueError):
            return False
        return isinstance(health, dict) and health.get("deploy_id") == deploy_id

    def _wait_deployed(self, uuid: str, spec: InstanceSpec, deploy_id: str, beat: Beat) -> None:
        busy_until = self.clock() + SETTLED_SECONDS
        gave_up = False

        def done() -> bool:
            nonlocal busy_until, gave_up
            word = self._word(uuid, beat)
            if word.startswith("starting"):
                busy_until = self.clock() + SETTLED_SECONDS
                return False
            beat()
            if _status(word) == "running" and self._answers(spec, deploy_id):
                return True
            gave_up = self.clock() >= busy_until
            return gave_up

        if not self._wait(done, DEPLOY_SECONDS, beat) or gave_up:
            raise DriverError(f"Coolify không đưa được phiên bản {spec.bundle_version} lên: bản chạy mới không trả lời ở "
                              f"{spec.url}. Có thể image chưa có trên kho, hoặc dịch vụ không khởi động được. {self._panel()}")

    # ---- trạng thái, dừng, gỡ ----

    def status(self, project: str) -> Status:
        service = self._find(project)
        return "missing" if service is None else _status(service.get("status") or "")

    def holds_port(self, project: str, port: int) -> bool:
        return False  # khách vào qua Traefik của server, bản chạy không mở port nào

    def stop(self, project: str, beat: Beat = _no_beat) -> None:
        beat()
        service = self._find(project, beat)
        if service is None:
            return
        uuid = service["uuid"]
        self._settle(uuid, beat)
        # docker_cleanup=false: nếu không, Coolify có thể xóa image không dùng của mọi app khác trên server.
        self._call("POST", f"/services/{uuid}/stop", params={"docker_cleanup": "false"}, ok=(400,), beat=beat)
        if not self._wait(lambda: _status(self._word(uuid, beat)) == "stopped", STOP_SECONDS, beat):
            raise DriverError(f"Coolify chưa dừng được bản chạy. {self._panel()}")

    def destroy(self, project: str, *, remove_data: bool, beat: Beat = _no_beat) -> None:
        if not remove_data:
            return self.stop(project, beat)
        beat()
        service = self._find(project, beat)
        if service is None:
            return
        self._settle(service["uuid"], beat)
        self._call("DELETE", f"/services/{service['uuid']}", params={"delete_volumes": "true", "docker_cleanup": "false"},
                   beat=beat)
        if not self._wait(lambda: self._find(project, beat) is None, STOP_SECONDS, beat):
            raise DriverError(f"Coolify chưa xóa được bản chạy. {self._panel()}")

    # ---- lệnh trong container ----

    def run(self, project: str, argv: list[str], beat: Beat = _no_beat) -> str | None:
        """Chạy lệnh trong container sao lưu, trả stdout. None: lệnh đã xong nhưng không đọc được đầu ra."""
        beat()
        name = secrets.token_hex(32)
        command = shlex.join(["result.sh", name, *argv])
        if len(command) > COMMAND_CHARS:
            raise DriverError(f"Lệnh {argv[0]} dài {len(command)} ký tự, Coolify chỉ nhận {COMMAND_CHARS}")
        service = self._find(project, beat)
        if service is None:
            raise DriverError(f"Chưa có bản chạy {project} trên Coolify")
        tasks = f"/services/{service['uuid']}/scheduled-tasks"
        task = self._call("POST", tasks, beat=beat, json={
            "name": TASK_NAME, "container": "backup", "command": command,
            "frequency": "0 0 1 1 *", "enabled": False, "timeout": COMMAND_SECONDS}).json()["uuid"]
        try:
            self._call("POST", f"{tasks}/{task}/execute", beat=beat)
            runs: list[dict] = []

            def finished() -> bool:
                runs[:] = self._call("GET", f"{tasks}/{task}/executions", beat=beat).json()
                return bool(runs) and runs[0].get("finished_at") is not None

            if not self._wait(finished, COMMAND_SECONDS, beat):
                raise DriverError(f"Lệnh {argv[0]} chạy quá lâu chưa xong. {self._panel()}")
        finally:
            self._forget(f"{tasks}/{task}", beat)
        if runs[0]["status"] == "skipped":
            raise DriverError("Bản chạy đang không chạy nên không làm được")
        result = self._result(service["description"], name, beat)
        if result is None:
            if runs[0]["status"] == "success":
                return None
            raise DriverError(f"Lệnh {argv[0]} hỏng và không đọc được lý do. {self._panel()}")
        code, out, err = result
        if code != 0:
            raise DriverError(err.strip()[-REASON_CHARS:] or f"Lệnh thoát với mã {code}", code)
        return out

    def _forget(self, path: str, beat: Beat) -> None:
        try:
            self._call("DELETE", path, ok=(404,), beat=beat)
        except DriverError:
            pass  # việc chính đã xong; tác vụ sót lại luôn tắt lịch nên không tự chạy

    def _result(self, host: str | None, name: str, beat: Beat) -> tuple[int, str, str] | None:
        if not host or not HOST_RE.fullmatch(host):
            return None
        found: list[tuple[int, str, str]] = []

        def read() -> bool:
            try:
                r = self.http.get(f"https://{host}/internal/results/{name}", timeout=5)
                code, out, err = r.text.split("\n")[:3] if r.status_code == 200 else ("", "", "")
                found.append((int(code), *(base64.b64decode(x, validate=True).decode("utf-8", "replace")
                                           for x in (out, err))))
            except (httpx.HTTPError, ValueError):
                return False
            return True

        return found[0] if self._wait(read, 10, beat) else None

    def _output(self, project: str, argv: list[str], beat: Beat = _no_beat) -> str:
        out = self.run(project, argv, beat)
        if out is None:
            raise DriverError("Lệnh đã chạy xong nhưng không đọc được kết quả từ trang của bản chạy")
        return out

    def backup(self, project: str, label: str, beat: Beat = _no_beat, keep: str | None = None) -> str:
        out = self._output(project, ["backup.sh", "now", label, *([keep] if keep else [])], beat)
        return out.strip().rsplit("/", 1)[-1]

    def list_backups(self, project: str) -> list[BackupInfo]:
        rows = (line.split("\t") for line in self._output(project, ["backup.sh", "list"]).splitlines())
        return [BackupInfo(name, int(size)) for name, size in rows]

    def restore(self, project: str, name: str, beat: Beat = _no_beat) -> None:
        try:
            self.run(project, ["restore.sh", name], beat)
        except DriverError as e:
            if e.code == 2:
                raise RestoreRefused(e.reason, e.code) from e
            raise


def _status(word: str) -> Status:
    """Từ của Coolify: <trạng thái>[:<sức khỏe>]. Dịch vụ sao lưu không có healthcheck nên cả bản chạy là "unknown"."""
    if word.startswith("exited"):
        return "stopped"
    return "running" if word in ("running:healthy", "running:unknown") else "unhealthy"
