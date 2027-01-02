"""Chạy gói bundle/ bằng Docker Compose trên chính máy này."""
import fcntl
import json
import os
import secrets
import shutil
import subprocess
import tempfile
import time
from collections.abc import Callable
from pathlib import Path

from deploy_driver.base import BackupInfo, DriverError, InstanceSpec, RestoreRefused, Status, compose_for

REASON_CHARS = 500
ONE_SHOT_SERVICES = {"migrate", "temporal-setup"}
INSTANCE_IMAGES = ("api", "web", "backup")
# Mọi biến compose.yaml và compose.local.yaml đọc.
COMPOSE_VARIABLES = {"INSTANCE_ID", "BUSINESS_NAME", "DB_PASSWORD", "RELEASE_PUBLIC_KEYS", "IMAGE_PREFIX",
                     "BUNDLE_VERSION", "WEB_PORT", "BACKUP_INTERVAL_SECONDS", "API_HOST", "DEPLOY_ID", "USD_VND",
                     "AI_MODEL_FAST", "AI_MODEL_DEFAULT", "AI_MODEL_STRONG", "ALLOW_PRIVATE_SOURCES"}


def command_env() -> dict[str, str]:
    """Môi trường cho lệnh docker. Compose ưu tiên biến môi trường hơn .env, mà worker có BUNDLE_VERSION của riêng nó:
    để lọt thì nâng cấp và lùi bản đều không đổi gì mà vẫn báo xong."""
    return {k: v for k, v in os.environ.items() if k not in COMPOSE_VARIABLES and not k.startswith("COMPOSE_")}


def env_quote(value: str) -> str:
    """Giá trị trong file .env của compose: nháy kép, thoát \\ " $, không có xuống dòng."""
    value = value.replace("\r", " ").replace("\n", " ")
    return '"' + value.replace("\\", "\\\\").replace('"', '\\"').replace("$", "\\$") + '"'


def env_unquote(raw: str) -> str:
    if len(raw) >= 2 and raw[0] == raw[-1] == '"':
        out, i, body = [], 0, raw[1:-1]
        while i < len(body):
            if body[i] == "\\" and i + 1 < len(body):
                out.append(body[i + 1])
                i += 2
            else:
                out.append(body[i])
                i += 1
        return "".join(out)
    return raw


def _tail(text: str) -> str:
    return text.strip()[-REASON_CHARS:]


class LocalComposeDriver:
    def __init__(self, bundle_dir: Path, runtime_dir: Path):
        self.bundle_dir = Path(bundle_dir).resolve()
        self.runtime_dir = Path(runtime_dir).resolve()

    # ---- đường dẫn và file ----

    def _project_dir(self, project: str) -> Path:
        return self.runtime_dir / project

    def _env_path(self, project: str) -> Path:
        return self._project_dir(project) / ".env"

    def _read_env(self, project: str) -> dict[str, str]:
        path = self._env_path(project)
        if not path.exists():
            return {}
        out = {}
        for line in path.read_text(encoding="utf-8").splitlines():
            key, sep, raw = line.partition("=")
            if sep:
                out[key.strip()] = env_unquote(raw.strip())
        return out

    def _own_values(self, spec: InstanceSpec) -> dict[str, str]:
        if spec.port is None:
            raise DriverError("Bản chạy cục bộ cần port trước khi tạo")
        return {"WEB_PORT": str(spec.port)}

    def _write_env(self, spec: InstanceSpec) -> Path:
        """Ghi .env mới; DB_PASSWORD giữ nguyên nếu đã có. Ghi file tạm rồi đổi tên."""
        password = self._read_env(spec.project).get("DB_PASSWORD") or secrets.token_urlsafe(32)
        values = {
            "INSTANCE_ID": spec.instance_id,
            "BUSINESS_NAME": spec.business_name,
            "DB_PASSWORD": password,
            "RELEASE_PUBLIC_KEYS": ",".join(spec.release_public_keys),
            "IMAGE_PREFIX": spec.image_prefix,
            "BUNDLE_VERSION": spec.bundle_version,
            **self._own_values(spec),
            "DEPLOY_ID": secrets.token_hex(8),
        }
        content = "".join(f"{k}={env_quote(v)}\n" for k, v in values.items())
        pdir = self._project_dir(spec.project)
        fd, tmp = tempfile.mkstemp(dir=pdir, prefix=".env.", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(content)
                f.flush()
                os.fsync(f.fileno())
            os.chmod(tmp, 0o600)
            os.replace(tmp, self._env_path(spec.project))
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
        return self._env_path(spec.project)

    # ---- khóa và chạy lệnh ----

    def _acquire_lock(self, project: str, beat: Callable[[], None]) -> int:
        pdir = self._project_dir(project)
        pdir.mkdir(parents=True, exist_ok=True, mode=0o700)
        fd = os.open(pdir / ".lock", os.O_RDWR | os.O_CREAT, 0o600)
        while True:
            try:
                fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return fd
            except BlockingIOError:
                beat()
                time.sleep(1)

    def _run(self, cmd: list[str], lock_fd: int, beat: Callable[[], None]) -> str:
        """Chạy lệnh, cho nó thừa hưởng khóa, trả stdout; đầu ra ghi vào file tạm để không nghẽn pipe."""
        with (tempfile.TemporaryFile(mode="w+", encoding="utf-8", errors="replace") as out,
              tempfile.TemporaryFile(mode="w+", encoding="utf-8", errors="replace") as err):
            proc = subprocess.Popen(cmd, stdout=out, stderr=err, stdin=subprocess.DEVNULL,
                                    pass_fds=(lock_fd,), cwd=self.bundle_dir, env=command_env(),
                                    start_new_session=True)  # Ctrl-C ở worker không được cắt ngang lệnh
            beat()
            while proc.poll() is None:
                time.sleep(1)
                beat()
            out.seek(0)
            err.seek(0)
            text = out.read()
            if proc.returncode != 0:
                raise DriverError(_tail(err.read()) or _tail(text) or f"Lệnh thoát với mã {proc.returncode}",
                                  proc.returncode)
            return text

    def _locked(self, project: str, args: list[str], beat: Callable[[], None]) -> str:
        """Chạy "docker compose <args>" trên dự án, giữ khóa của dự án."""
        lock_fd = self._acquire_lock(project, beat)
        try:
            env_path = self._env_path(project)
            return self._run([*self._compose(project, env_path if env_path.exists() else None), *args], lock_fd, beat)
        finally:
            os.close(lock_fd)

    def _compose(self, project: str, env_path: Path | None) -> list[str]:
        cmd = ["docker", "compose", "-p", project]
        if env_path is not None:
            compose = compose_for(self.bundle_dir, self._read_env(project).get("BUNDLE_VERSION", ""))
            cmd += ["-f", str(compose), "-f", str(self.bundle_dir / "compose.local.yaml"),
                    "--env-file", str(env_path)]
        return cmd

    def _up_command(self, spec: InstanceSpec, env_path: Path) -> list[str]:
        return [*self._compose(spec.project, env_path), "up", "-d", "--no-build", "--pull", "missing",
                "--remove-orphans", "--wait", "--wait-timeout", "180"]

    def _check_images(self, spec: InstanceSpec) -> None:
        """Phải kiểm trước khi gọi up: thiếu image thì compose báo lỗi nhưng vẫn dừng bản đang chạy."""
        for name in INSTANCE_IMAGES:
            image = f"{spec.image_prefix}/instance-{name}:{spec.bundle_version}"
            r = subprocess.run(["docker", "image", "inspect", image], capture_output=True, text=True)
            if r.returncode != 0:
                if "no such image" in r.stderr.lower():
                    raise DriverError(f"Chưa có image {image}. Chạy: bundle/build.sh {spec.bundle_version}")
                raise DriverError(_tail(r.stderr) or f"Không kiểm được image {image}")

    # ---- DeployDriver ----

    def create(self, spec: InstanceSpec, beat: Callable[[], None] = lambda: None) -> None:
        self._check_images(spec)
        lock_fd = self._acquire_lock(spec.project, beat)
        try:
            env_path = self._write_env(spec)
            self._run(self._up_command(spec, env_path), lock_fd, beat)
        finally:
            os.close(lock_fd)

    def _ps(self, project: str) -> list[dict]:
        r = subprocess.run(["docker", "compose", "-p", project, "ps", "--all", "--format", "json"],
                           capture_output=True, text=True, env=command_env())
        if r.returncode != 0:
            raise DriverError(_tail(r.stderr) or "docker compose ps thất bại")
        text = r.stdout.strip()
        if text.startswith("["):
            return json.loads(text)
        return [json.loads(line) for line in text.splitlines()]

    def holds_port(self, project: str, port: int) -> bool:
        return any(c.get("State") == "running" and p.get("PublishedPort") == port
                   for c in self._ps(project) for p in c.get("Publishers") or [])

    def status(self, project: str) -> Status:
        rows = self._ps(project)
        long_running = [c for c in rows if c.get("Service") not in ONE_SHOT_SERVICES]
        if not long_running:
            return "missing" if not rows else "stopped"
        if all(c.get("State") == "running" and c.get("Health") in ("healthy", "") for c in long_running):
            return "running"
        if any(c.get("State") == "running" for c in long_running):
            return "unhealthy"
        return "stopped"

    def stop(self, project: str, beat: Callable[[], None] = lambda: None) -> None:
        self._locked(project, ["stop"], beat)

    def backup(self, project: str, label: str, beat: Callable[[], None] = lambda: None,
               keep: str | None = None) -> str:
        out = self._locked(project, ["exec", "-T", "backup", "backup.sh", "now", label, *([keep] if keep else [])], beat)
        return out.strip().rsplit("/", 1)[-1]

    def list_backups(self, project: str) -> list[BackupInfo]:
        # Không giữ khóa: chỉ đọc, và phải xem được trong lúc một thao tác khác đang chạy.
        env_path = self._env_path(project)
        r = subprocess.run([*self._compose(project, env_path if env_path.exists() else None),
                            "exec", "-T", "backup", "backup.sh", "list"], capture_output=True, text=True,
                           env=command_env())
        if r.returncode != 0:
            raise DriverError(_tail(r.stderr) or "Không đọc được danh sách sao lưu", r.returncode)
        rows = (line.split("\t") for line in r.stdout.splitlines())
        return [BackupInfo(name, int(size)) for name, size in rows]

    def restore(self, project: str, name: str, beat: Callable[[], None] = lambda: None) -> None:
        try:
            self._locked(project, ["exec", "-T", "backup", "restore.sh", name], beat)
        except DriverError as e:
            if e.code == 2:
                raise RestoreRefused(e.reason, e.code) from e
            raise

    def destroy(self, project: str, *, remove_data: bool, beat: Callable[[], None] = lambda: None) -> None:
        self._locked(project, ["down", "--remove-orphans", *(["-v"] if remove_data else [])], beat)
        if remove_data:
            shutil.rmtree(self._project_dir(project), ignore_errors=True)
